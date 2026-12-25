"""Driver for FiF's dialogue/role-play challenges.

The challenge records every turn separately.  It may show plain sentences or
"情景实战" cloze bubbles with ____ blanks and Chinese hints in parentheses.
The driver reads the topmost *visible* tv_content of the live recording
screen, matches it to the sentence list by content (not by a hard-coded role
order), plays only that turn's clip, taps the recording waveform, and waits
for the next turn.  It never taps 点击跳过.

After "交换角色" the app can re-show lines that were already answered in the
first pass (e.g. "Hello?" belongs to both role sets), so `done` is cleared
once when "交换角色" is seen.  Matching is content-based; this also covers
levels whose role order differs from the 开学见面 example.
"""

from __future__ import annotations

import json
import re
import time
import wave
import winsound
from pathlib import Path

import adb_client as adb
import fif_runner
import fif_ui as ui


def _silence(seconds: float, rate: int = 32000) -> bytes:
    return b"\x00\x00" * int(rate * seconds)


def make_turn_audio(sentence_dir: Path, indices_0_based: list[int], out_dir: Path) -> list[Path]:
    """Pad each chosen sentence clip and return the per-turn WAV paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result = []
    for turn_no, source_idx in enumerate(indices_0_based, 1):
        source = sentence_dir / f"sentence_{source_idx + 1:02d}.wav"
        target = out_dir / f"turn_{turn_no:02d}.wav"
        with wave.open(str(source), "rb") as audio:
            rate = audio.getframerate()
            assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
            frames = audio.readframes(audio.getnframes())
        with wave.open(str(target), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(rate)
            audio.writeframes(_silence(0.25, rate) + frames + _silence(0.35, rate))
        result.append(target)
    return result


def _words(text: str) -> list[str]:
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    return re.findall(r"[a-z0-9']+", text.lower())


def _bubble_skeleton(text: str) -> list[str]:
    """English words left after removing cloze blanks and Chinese hints."""
    t = re.sub(r"[（(][^（）()]*[）)]", " ", text)
    t = re.sub(r"[_＿]+", " ", t)
    return _words(t)


def bubble_match_score(sentence: str, bubble: str) -> int | None:
    """How well a cloze bubble fits a sentence; None means it does not.

    The visible English skeleton must be an in-order subsequence of the
    sentence.  Ties (e.g. "Go ____ ____!" also fits a longer sentence that
    contains "go") are broken by comparing the number of blanks to the
    sentence length.
    """
    sw = _words(sentence)
    bw = _bubble_skeleton(bubble)
    if not sw or not bw:
        return None
    it = iter(sw)
    for w in bw:
        for x in it:
            if x == w:
                break
        else:
            return None
    blanks = len(re.findall(r"[_＿]+", bubble))
    return abs(len(sw) - (len(bw) + blanks))


def _bubble_candidates(bubble: str, sentences: list[str]) -> list[int]:
    """Candidate sentence indices for one bubble, best first."""
    scored = []
    for i, sentence in enumerate(sentences):
        score = bubble_match_score(sentence, bubble)
        if score is not None:
            scored.append((score, i))
    scored.sort()
    return [i for _, i in scored]


def _cn_key(text: str) -> str:
    return re.sub(r"[\W_]+", "", text or "", flags=re.UNICODE).lower()


def _hint_texts(bubble: str) -> str:
    return " ".join(re.findall(r"[（(]([^（）()]*)[）)]", bubble))


def translation_match(bubble: str, translations: list[str] | None, done: set[int]) -> int | None:
    """Fallback for a fully blanked bubble like "____?(喂？)".

    Only usable when the caller supplies the parallel Chinese translation
    list from the practice page (tv_trans).  Returns a unique untouched
    candidate, otherwise None.
    """
    if not translations:
        return None
    hint = _cn_key(_hint_texts(bubble))
    if not hint:
        return None
    hits = []
    for i, trans in enumerate(translations):
        key = _cn_key(trans)
        if i in done or not key:
            continue
        if hint == key or hint in key or key in hint:
            hits.append(i)
    if len(hits) == 1:
        return hits[0]
    if hits:
        print(f"AMBIGUOUS_HINT bubble={bubble!r} hits={hits}", flush=True)
    return None


def _recording(xml: str) -> bool:
    # The text appears a moment before the clickable av_anim is laid out.
    return ui.is_recording(xml)


def _all_bubble_texts(xml: str) -> list[str]:
    return [
        ui.label(n)
        for n in ui.root(xml).iter("node")
        if n.attrib.get("resource-id") == "com.fifedu.tsdx:id/tv_content" and ui.label(n)
    ]


def run_dialogue_all(
    out_dir: str | Path,
    *,
    sentence_dir: str | Path,
    all_sentences: list[str],
    order_0_based: list[int] | None = None,
    translations: list[str] | None = None,
) -> dict:
    """Record one clip per dialogue turn, following the live active bubble.

    `order_0_based` is kept for compatibility with earlier callers (it is
    recorded in dialogue_plan.json) but is no longer used to choose the turn:
    the topmost visible bubble is matched against all_sentences, which also
    handles cloze bubbles (____ + Chinese hint) and levels with a different
    order.  `translations` is optional and only needed for a bubble whose
    English is completely blanked, e.g. "____?(喂？)" for "Hello?".
    Never tap 点击跳过: waiting lets the prompt audio end and the microphone
    state appear without racing the transition.
    """
    if translations is not None and len(translations) != len(all_sentences):
        raise ValueError("translations must have the same length as all_sentences")
    order = list(order_0_based) if order_0_based is not None else list(range(len(all_sentences)))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    audio = make_turn_audio(Path(sentence_dir), list(range(len(all_sentences))), out / "turns_all")
    (out / "dialogue_plan.json").write_text(
        json.dumps(
            {"all_sentences": all_sentences, "order_0_based": order, "audio": [str(p) for p in audio]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    xml = ui.get_xml()
    ui.save_xml(xml, str(out / "practice.xml"))
    if "请听" not in xml and "跟读" not in xml:
        raise RuntimeError("Not on a dialogue 练习 page (missing 请听/跟读 instruction)")
    print("ACTIVITY", fif_runner.current_activity(), flush=True)

    t0 = time.monotonic()
    ui.tap_text(xml, "挑战")
    print(f"TAPPED_CHALLENGE t={time.monotonic() - t0:.2f}", flush=True)
    done: set[int] = set()
    role_exchanged = False
    report = None
    state_note = ""
    deadline = t0 + 600.0
    guard = 0

    while time.monotonic() < deadline and guard < 3000:
        guard += 1
        try:
            xml = ui.get_xml()
        except Exception as exc:
            print("ui retry", exc, flush=True)
            if "not found" in str(exc) or "no devices" in str(exc):
                print("ADB_DEVICE_LOST; aborting cleanly", flush=True)
                break
            time.sleep(0.3)
            continue
        elapsed = time.monotonic() - t0

        # 交换角色 后 App 会重新显示属于另一角色的句子，其中可能包含
        # 第一轮已经做过的 index（如 "Hello?"）。重置 done 才能继续录音。
        if "交换角色" in xml and not role_exchanged:
            role_exchanged = True
            done = set()
            print(f"ROLE_EXCHANGE t={elapsed:.2f}; reset done for second pass", flush=True)

        if "AI评分" in xml or "tv_aiScore" in xml:
            report = fif_runner.parse_report(xml)
            ui.save_xml(xml, str(out / "result.xml"))
            adb.screenshot(adb.DEFAULT_SERIAL, out / "result.png")
            print("REPORT", json.dumps(report, ensure_ascii=False), flush=True)
            break

        if "点击波纹结束录音" in xml and not ui.is_wave_ready(xml):
            note = f"WAIT_WAVE_READY t={elapsed:.2f}"
            if note != state_note:
                print(note, flush=True)
                state_note = note
            time.sleep(0.35)
            continue

        if _recording(xml):
            # 只用真正可见的 tv_content: 长对话题上一句可能残留在 XML 顶部
            # 只剩十几像素高; 用 ui.content_texts 会认错当前句。
            bubbles = ui.visible_content_texts(xml)
            candidates = _bubble_candidates(bubbles[0], all_sentences) if bubbles else []
            pick = next((i for i in candidates if i not in done), None)
            if pick is None and bubbles:
                pick = translation_match(bubbles[0], translations, done)
            if pick is None:
                note = (
                    f"WAIT_RECORDING_TARGET t={elapsed:.2f} done={sorted(done)} "
                    f"bubbles={bubbles} candidates={candidates[:6]}"
                )
                if note != state_note:
                    print(note[:800], flush=True)
                    state_note = note
                time.sleep(0.5)
                continue
            print(
                f"RECORDING_TURN idx={pick + 1}/{len(all_sentences)} t={elapsed:.2f} "
                f"done={sorted(done)} bubbles={bubbles} PLAY={all_sentences[pick][:150]}",
                flush=True,
            )
            ui.save_xml(xml, str(out / f"turn_{len(done) + 1:02d}_before_idx{pick + 1}.xml"))
            adb.screenshot(adb.DEFAULT_SERIAL, out / f"turn_{len(done) + 1:02d}_before_idx{pick + 1}.png")
            winsound.PlaySound(str(audio[pick]), winsound.SND_FILENAME)
            time.sleep(0.55)
            print(
                f"PLAY_DONE t={time.monotonic() - t0:.2f}, TAP_STOP",
                flush=True,
            )
            ui.tap_wave_finish(xml)
            done.add(pick)
            time.sleep(0.45)
            after = ui.get_xml()
            ui.save_xml(after, str(out / f"turn_{len(done):02d}_after_idx{pick + 1}.xml"))
            print(
                f"AFTER_STOP t={time.monotonic() - t0:.2f} recording={_recording(after)} "
                f"text={' | '.join(t for _, t in ui.visible_texts(after))[:600]}",
                flush=True,
            )
            state_note = ""
            continue

        if "点击跳过" in xml:
            # Never race the "skip prompt audio" control.  If the tap lands a
            # moment late it hits the waveform that just replaced it and ends
            # that turn before any TTS plays.  Let the short prompt audio end
            # naturally; the recording state starts on its own shortly after.
            note = (
                f"WAIT_PROMPT t={elapsed:.2f} "
                f"bubbles={ui.visible_content_texts(xml)}"
            )
            if note != state_note:
                state_note = note
                print(note, flush=True)
            time.sleep(0.5)
            continue

        note = " | ".join(t for _, t in ui.visible_texts(xml))[:220]
        if note != state_note:
            print(f"WAIT t={elapsed:.2f} {note}", flush=True)
            state_note = note
        time.sleep(0.45)

    if report is None:
        try:
            xml = ui.get_xml()
            ui.save_xml(xml, str(out / "final_unfinished.xml"))
            adb.screenshot(adb.DEFAULT_SERIAL, out / "final_unfinished.png")
        except Exception:
            pass
        report = {
            "ok": False,
            "error": "dialogue run did not reach report",
            "done_indices": sorted(done),
            "activity": fif_runner.current_activity(),
        }
    report.update({"done_indices": sorted(done), "planned_turns": len(all_sentences)})
    (out / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print("Import this module from a launcher that supplies dialogue_plan.json.")
