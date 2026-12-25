"""Read-only FiF UI helpers plus a few targeted tap helpers."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET

import adb_client as adb


SERIAL = adb.DEFAULT_SERIAL
UI_TMP = "/sdcard/fif_agent_ui.xml"


def get_xml(retries: int = 4, timeout: float = 10.0) -> str:
    last_error = None
    for _ in range(retries):
        try:
            adb.shell_text(
                SERIAL,
                f"rm -f {UI_TMP}; uiautomator dump --compressed {UI_TMP} >/dev/null 2>&1",
                timeout=timeout,
            )
            text = adb.shell_text(SERIAL, f"cat {UI_TMP}", timeout=timeout)
            if text.lstrip().startswith("<?xml") and "<hierarchy" in text:
                return text
            last_error = text[:200]
        except Exception as exc:  # transient uiautomator dump failure
            last_error = str(exc)
        time.sleep(0.25)
    raise RuntimeError(f"Could not obtain FiF UI XML: {last_error}")


def root(xml: str) -> ET.Element:
    return ET.fromstring(xml)


def label(node: ET.Element) -> str:
    return " ".join((node.attrib.get("text") or node.attrib.get("content-desc") or "").split())


def nodes_with_text(xml: str, needle: str, visible_only: bool = True) -> list[ET.Element]:
    out = []
    for n in root(xml).iter("node"):
        if needle.lower() in label(n).lower():
            b = parse_bounds(n.attrib.get("bounds", ""))
            if visible_only and (b is None or b[2] <= b[0] or b[3] <= b[1]):
                continue
            out.append(n)
    return out


def parse_bounds(value: str) -> tuple[int, int, int, int] | None:
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", value or "")
    if not m:
        return None
    return tuple(int(v) for v in m.groups())  # type: ignore[return-value]


def center(node: ET.Element) -> tuple[int, int]:
    bounds = parse_bounds(node.attrib.get("bounds", ""))
    if bounds is None:
        raise ValueError(f"No bounds for node: {label(node)!r}")
    x1, y1, x2, y2 = bounds
    return (x1 + x2) // 2, (y1 + y2) // 2


def clickable_ancestor(node: ET.Element, parent_map: dict[ET.Element, ET.Element]) -> ET.Element:
    current = node
    while current is not None:
        if current.attrib.get("clickable") == "true":
            return current
        current = parent_map.get(current)
    return node


def clickable_nodes(xml: str) -> list[tuple[ET.Element, str]]:
    r = root(xml)
    parent_map = {child: parent for parent in r.iter() for child in parent}
    result = []
    for n in r.iter("node"):
        if n.attrib.get("clickable") == "true":
            texts = [label(x) for x in n.iter("node")]
            result.append((n, " | ".join(t for t in texts if t)))
    del parent_map
    return result


def tap_text(xml: str, needle: str, *, occurrence: int = 0, exact: bool = False) -> tuple[int, int]:
    r = root(xml)
    parent_map = {child: parent for parent in r.iter() for child in parent}
    candidates = []
    for n in r.iter("node"):
        text = label(n)
        if (text == needle) if exact else (needle.lower() in text.lower()):
            b = parse_bounds(n.attrib.get("bounds", ""))
            if b and b[2] > b[0] and b[3] > b[1]:
                candidates.append(n)
    if len(candidates) <= occurrence:
        raise LookupError(f"No text {needle!r} occurrence {occurrence}")
    target = clickable_ancestor(candidates[occurrence], parent_map)
    x, y = center(target)
    adb.tap(SERIAL, x, y)
    return x, y


def tap_label_center(xml: str, needle: str) -> tuple[int, int]:
    """Tap the center of the first visible node whose label contains needle.

    Used for controls such as the full-width waveform where a clickable
    ancestor is not always exposed to accessibility at the text node itself.
    Coordinates come from the live UI so a different phone resolution works.
    """
    matches = nodes_with_text(xml, needle)
    if not matches:
        raise LookupError(f"No visible label {needle!r}")
    x, y = center(matches[0])
    adb.tap(SERIAL, x, y)
    return x, y


def tap_resource_suffix(xml: str, suffix: str) -> tuple[int, int]:
    """Tap the center of the first node whose resource-id ends with suffix."""
    for n in root(xml).iter("node"):
        if n.attrib.get("resource-id", "").endswith(suffix):
            bounds = parse_bounds(n.attrib.get("bounds", ""))
            if bounds and bounds[2] > bounds[0] and bounds[3] > bounds[1]:
                x, y = center(n)
                adb.tap(SERIAL, x, y)
                return x, y
    raise LookupError(f"No resource-id ending in {suffix!r}")


def tap_wave_finish(xml: str) -> tuple[int, int]:
    """Tap the actual clickable waveform (not its label) to finish recording.

    On the Huawei layout the waveform is an ImageView `av_anim` at
    [0,1590][1080,1830], while the label below it is not clickable.
    """
    return tap_resource_suffix(xml, ":id/av_anim")


def wait_for(needle: str, timeout: float = 15.0, interval: float = 0.35) -> str | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        xml = get_xml()
        if needle.lower() in xml.lower():
            return xml
        time.sleep(interval)
    return None


def wait_until_gone(needle: str, timeout: float = 15.0, interval: float = 0.35) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        xml = get_xml()
        if needle.lower() not in xml.lower():
            return True
        time.sleep(interval)
    return False


def visible_texts(xml: str, limit: int = 500) -> list[tuple[str, str]]:
    out = []
    for n in root(xml).iter("node"):
        text = label(n)
        if text:
            out.append((n.attrib.get("bounds", ""), text[:limit]))
    return out


def content_texts(xml: str) -> list[str]:
    """All tv_content in the hierarchy (includes off-screen/clipped nodes).

    For a driving decision use visible_content_texts() instead: long dialogues
    keep the previous bubble in the tree clipped to a sliver at the top edge.
    """
    result = []
    for n in root(xml).iter("node"):
        if n.attrib.get("resource-id") == "com.fifedu.tsdx:id/tv_content":
            text = label(n)
            if text and text not in result:
                result.append(text)
    return result


def visible_content_texts(xml: str, min_height: int = 30) -> list[str]:
    """tv_content nodes that are really on screen, in hierarchy order.

    uiautomator keeps a long-gone bubble clipped to a few pixels at the top
    (e.g. [192,240][1032,256]) and content_texts() would still return it.
    A driver that reads contents[0] then plays the wrong clip, or waits for a
    done item forever — from the user's side that looks like "换题就没声音".
    """
    nodes = list(root(xml).iter("node"))
    if not nodes:
        return []
    bottoms = [b[3] for n in nodes if (b := parse_bounds(n.attrib.get("bounds", "")))]
    screen_h = max(bottoms) if bottoms else 1920
    out: list[str] = []
    for n in nodes:
        if n.attrib.get("resource-id") != "com.fifedu.tsdx:id/tv_content":
            continue
        b = parse_bounds(n.attrib.get("bounds", ""))
        if not b or b[1] < 0 or b[3] > screen_h or (b[3] - b[1]) < min_height:
            continue
        text = label(n)
        if text and text not in out:
            out.append(text)
    return out


def is_wave_ready(xml: str) -> bool:
    """True when the clickable av_anim waveform has actually been laid out."""
    for n in root(xml).iter("node"):
        if n.attrib.get("resource-id", "").endswith(":id/av_anim"):
            b = parse_bounds(n.attrib.get("bounds", ""))
            if n.attrib.get("clickable") == "true" and b and b[2] > b[0] and b[3] > b[1]:
                return True
    return False


def is_recording(xml: str) -> bool:
    """The real recording state: the text AND the clickable waveform exist.

    '点击波纹结束录音' can appear a moment before av_anim is laid out.
    Calling tap_wave_finish() in that window raises LookupError("No
    resource-id ending in ':id/av_anim'") and kills a run mid-way, which
    also shows up as "换题之后没声音了".
    """
    return "点击波纹结束录音" in xml and is_wave_ready(xml)


def save_xml(xml: str, path: str) -> None:
    from pathlib import Path

    Path(path).write_text(xml, encoding="utf-8")
