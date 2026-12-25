"""Driver for FiF sequential speaking levels (words / phrases / sentences).

Each item is recorded separately.  The next item is taken from the order shown
by the app and must be visible in the recording state before its audio is
played.
"""

from __future__ import annotations

import json
import time
import winsound
from pathlib import Path

import adb_client as adb
import fif_runner
import fif_ui as ui


def run_sequential(
    out_dir: str | Path,
    *,
    items: list[str],
    audio_paths: list[str | Path],
    definitions: list[str] | None = None,
) -> dict:
    if len(items) != len(audio_paths):
        raise ValueError("items/audio_paths length mismatch")
    if definitions is not None and len(definitions) != len(items):
        raise ValueError("items/definitions length mismatch")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "items.json").write_text(
        json.dumps(
            {
                "items": items,
                "definitions": definitions,
                "audio": [str(p) for p in audio_paths],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    xml = ui.get_xml()
    ui.save_xml(xml, str(out / "practice.xml"))
    if "请听原音" not in xml:
        raise RuntimeError("Not on a listening/read-after practice page")
    print("ACTIVITY", fif_runner.current_activity(), flush=True)

    t0 = time.monotonic()
    ui.tap_text(xml, "挑战")
    print(f"TAPPED_CHALLENGE t={time.monotonic() - t0:.2f}", flush=True)
    done: set[int] = set()
    role_exchanged = False
    report = None
    state_note = ""
    deadline = t0 + 600.0

    while time.monotonic() < deadline:
        try:
            xml = ui.get_xml()
        except Exception as exc:
            print("ui retry", exc, flush=True)
            if "not found" in str(exc) or "no devices" in str(exc):
                break
            time.sleep(0.3)
            continue
        elapsed = time.monotonic() - t0

        # 交换角色 后 App 会重新显示一遍相同的句子（含刚做过的 index）。
        # 不重置 done 就会卡在 WAIT_AFTER_STOP 直到超时 —— 表现为“没声音”。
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

        # 录音文字比 av_anim 早出现一瞬；这时 tap_wave_finish 会抛异常。
        if "点击波纹结束录音" in xml and not ui.is_wave_ready(xml):
            note = f"WAIT_WAVE_READY t={elapsed:.2f}"
            if note != state_note:
                print(note, flush=True)
                state_note = note
            time.sleep(0.3)
            continue

        if "点击波纹结束录音" in xml:
            # 只用真正在屏幕内的 tv_content：长对话题会把上一句残留在
            # XML 顶部（高度只剩十几像素），那会让 contents[0] 认错题。
            contents = ui.visible_content_texts(xml)
            if definitions is not None:
                # On Huawei's 情景词汇 challenge the English word is hidden
                # and the first visible line is the Chinese definition of the
                # active word (a second grey definition is just a preview of
                # the next item).  Use only the topmost definition so we do
                # not play the next word while the old screen is still shown.
                current_def = contents[0] if contents else None
                pick = definitions.index(current_def) if current_def in definitions else None
                matched = pick is not None
            else:
                # The challenge displays the active English phrase first and
                # greys the next one as a preview.  Match only the topmost
                # text, never every visible preview.
                current = contents[0] if contents else None
                pick = items.index(current) if current in items else None
                matched = pick is not None
            if matched and len(done) < len(items):
                if pick in done:
                    note = f"WAIT_AFTER_STOP t={elapsed:.2f} done={sorted(done)} contents={contents}"
                    if note != state_note:
                        print(note, flush=True)
                        state_note = note
                    time.sleep(0.5)
                    continue
                if definitions is not None:
                    print(
                        f"RECORDING_ITEM {len(done) + 1}/{len(items)} t={elapsed:.2f} "
                        f"meaning={current_def!r} -> text={items[pick]!r} contents={contents}",
                        flush=True,
                    )
                else:
                    print(
                        f"RECORDING_ITEM {len(done) + 1}/{len(items)} t={elapsed:.2f} "
                        f"text={items[pick]!r} contents={contents}",
                        flush=True,
                    )
                ui.save_xml(xml, str(out / f"item_{len(done) + 1:02d}_before.xml"))
                adb.screenshot(adb.DEFAULT_SERIAL, out / f"item_{len(done) + 1:02d}_before.png")
                winsound.PlaySound(str(audio_paths[pick]), winsound.SND_FILENAME)
                time.sleep(0.55)
                print(f"PLAY_DONE t={time.monotonic() - t0:.2f}, TAP_STOP", flush=True)
                ui.tap_wave_finish(xml)
                done.add(pick)
                time.sleep(0.45)
                after = ui.get_xml()
                ui.save_xml(after, str(out / f"item_{len(done):02d}_after.xml"))
                print(
                    f"AFTER_STOP t={time.monotonic() - t0:.2f} "
                    f"recording={'点击波纹结束录音' in after} "
                    f"text={' | '.join(t for _, t in ui.visible_texts(after))[:500]}",
                    flush=True,
                )
                state_note = ""
                continue
            else:
                note = (
                    f"WAIT_RECORDING_TARGET t={elapsed:.2f} done={sorted(done)} "
                    f"contents={contents}"
                )
                if note != state_note:
                    print(note, flush=True)
                    state_note = note
                time.sleep(0.5)
                continue

        note = " | ".join(t for _, t in ui.visible_texts(xml))[:240]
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
        report = {"ok": False, "error": "sequential run did not reach report", "done_indices": sorted(done)}
    report.update({"done_indices": sorted(done), "planned_items": len(items)})
    (out / "result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report
