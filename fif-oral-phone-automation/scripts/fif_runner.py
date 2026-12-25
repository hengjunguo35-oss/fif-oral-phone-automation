"""End-to-end driver for FiF's whole-passage read-aloud challenges.

Workflow:
  * read the required English from the current LessonStudyActivity
  * synthesize each sentence with the local GPT-SoVITS voice
  * join sentences with natural pauses
  * start Challenge, play the WAV through the PC speakers, stop the phone
    recording, then read the AI score from FiF's report activity.

This works for the passage exercises ("请听原音，跟读段落/句子") where FiF
records the whole passage as one take.  It intentionally does not handle the
different themed role-play flow.
"""

from __future__ import annotations

import json
import re
import time
import wave
import winsound
from pathlib import Path

import adb_client as adb
import fif_ui as ui
from tts_client import synthesize, wav_info


WAV_RATE = 32000


def current_activity() -> str:
    return adb.shell_text(
        adb.DEFAULT_SERIAL, "dumpsys window | grep -m1 mCurrentFocus"
    ).strip()


def split_sentences(text: str) -> list[str]:
    """Sentence split for the short FiF passages; keeps terminal punctuation."""
    normalized = " ".join(text.split())
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z'\"]|$)", normalized)
    sentences = [p.strip() for p in pieces if p.strip()]
    return sentences or ([normalized] if normalized else [])


def collect_current_content() -> tuple[list[str], str]:
    xml = ui.get_xml()
    texts = ui.content_texts(xml)
    if not texts:
        raise RuntimeError(
            "No tv_content found on current screen. Open a 练习 page first; "
            f"focus={current_activity()}"
        )
    return texts, xml


def synthesize_passage(sentences: list[str], out_dir: Path, speed: float = 1.0) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, sentence in enumerate(sentences, 1):
        target = out_dir / f"sentence_{i:02d}.wav"
        if target.exists():
            info = wav_info(target)
            if info["rate"] == WAV_RATE and info["frames"] > WAV_RATE // 4:
                print(f"reuse {target.name} ({info['duration']:.2f}s)")
                continue
        started = time.monotonic()
        synthesize(sentence, target, speed_factor=speed)
        info = wav_info(target)
        print(
            f"tts {i:02d}/{len(sentences)} {info['duration']:.2f}s "
            f"in {time.monotonic() - started:.1f}s: {sentence[:100]}",
            flush=True,
        )

    def silence(seconds: float) -> bytes:
        return b"\x00\x00" * int(WAV_RATE * seconds)

    chunks = [silence(0.35)]
    for i in range(1, len(sentences) + 1):
        with wave.open(str(out_dir / f"sentence_{i:02d}.wav"), "rb") as audio:
            if (
                audio.getnchannels() != 1
                or audio.getsampwidth() != 2
                or audio.getframerate() != WAV_RATE
            ):
                raise RuntimeError(f"Unexpected WAV format: {audio.getparams()}")
            chunks.append(audio.readframes(audio.getnframes()))
        if i < len(sentences):
            chunks.append(silence(0.60))
    chunks.append(silence(0.60))
    full = out_dir / "full.wav"
    with wave.open(str(full), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(WAV_RATE)
        audio.writeframes(b"".join(chunks))
    return full


def wait_for_result(out_dir: Path, timeout: float = 90.0) -> dict:
    started = time.monotonic()
    last_signature = None
    while time.monotonic() - started < timeout:
        activity = current_activity()
        try:
            xml = ui.get_xml()
        except Exception as exc:
            print("result poll retry:", exc)
            time.sleep(0.7)
            continue
        texts = [text for _, text in ui.visible_texts(xml)]
        signature = tuple(texts[:25])
        if signature != last_signature:
            print("state:", " | ".join(texts[:20])[:900], flush=True)
            last_signature = signature
        if "CommonReportActivity" in activity or (
            "AI评分" in texts and "tv_aiScore" in xml
        ):
            ui.save_xml(xml, str(out_dir / "result.xml"))
            adb.screenshot(adb.DEFAULT_SERIAL, out_dir / "result.png")
            return parse_report(xml)
        time.sleep(0.8)
    ui.save_xml(xml, str(out_dir / "result_timeout.xml"))
    adb.screenshot(adb.DEFAULT_SERIAL, out_dir / "result_timeout.png")
    return {"ok": False, "error": "timeout waiting for FiF report"}


def _id_text(xml: str, resource_id: str) -> str | None:
    for n in ui.root(xml).iter("node"):
        if n.attrib.get("resource-id") == "com.fifedu.tsdx:id/" + resource_id:
            text = ui.label(n)
            if text:
                return text
    return None


def parse_report(xml: str) -> dict:
    status = _id_text(xml, "tv_report_status")
    score_text = _id_text(xml, "tv_aiScore")
    result = {
        "ok": False,
        "score": score_text,
        "pronunciation": _id_text(xml, "tv_fy"),
        "fluency": _id_text(xml, "tv_lld"),
        "completeness": _id_text(xml, "tv_wzd"),
        "status": status,
        "headline": _id_text(xml, "tv_info"),
        "activity": current_activity(),
        "elapsed_duration": _id_text(xml, "tv_duration"),
        "lesson": _id_text(xml, "tv_head_title"),
    }
    for key in ("score", "pronunciation", "fluency", "completeness"):
        if result[key] is not None:
            result[key] = int(result[key])
    # FiF can show a local AI score while its upload has failed.  A grade only
    # counts when the report status confirms a successful upload AND the score
    # reaches the caller's pass mark (default 60).  Without a status field the
    # upload state is unknown, so do not claim the result is banked.
    saved = bool(status and "成功" in status) and not bool(status and "上传失败" in status)
    result["uploaded"] = saved
    result["passed"] = bool(result["score"] is not None and result["score"] >= 60)
    result["ok"] = saved and result["passed"]
    return result


def run_read_challenge(
    out_dir: str | Path,
    *,
    speed: float = 1.0,
    capture_only: bool = False,
    sentences: list[str] | None = None,
) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    xml = ui.get_xml()
    ui.save_xml(xml, str(out / "practice.xml"))
    contents = ui.content_texts(xml)
    if sentences is None:
        if not contents:
            raise RuntimeError("No visible tv_content on current practice screen")
        sentences = []
        for block in contents:
            for sentence in split_sentences(block):
                if sentence not in sentences:
                    sentences.append(sentence)
    else:
        sentences = [s.strip() for s in sentences if s.strip()]
        if not sentences:
            raise RuntimeError("No sentences supplied")
    # Some exercises may show the same phrase in a title and body; tv_content
    # is body-only, so the dedupe above only removes genuinely repeated copy.
    meta = {
        "activity_before": current_activity(),
        "content_blocks": contents,
        "sentences": sentences,
        "speed": speed,
    }
    (out / "content.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"COLLECTED {len(contents)} blocks / {len(sentences)} sentences", flush=True)
    if capture_only:
        return {"ok": True, "capture_only": True, **meta}

    full = synthesize_passage(sentences, out, speed=speed)
    print("AUDIO", json.dumps(wav_info(full), ensure_ascii=False), flush=True)
    if "挑战" not in xml:
        raise RuntimeError("No 挑战 control on current practice screen")
    t0 = time.monotonic()
    ui.tap_text(xml, "挑战")
    print(f"TAPPED_CHALLENGE t={time.monotonic() - t0:.2f}", flush=True)

    # Wait until FiF exposes its recording timer; this is the signal that the
    # phone microphone is actually capturing.
    recording = False
    skipped_preview = False
    while time.monotonic() - t0 < 60:
        try:
            xml = ui.get_xml()
        except Exception as exc:
            print("startup UI retry:", exc)
            time.sleep(0.2)
            continue
        if "点击跳过" in xml and "录音倒计时" not in xml:
            # Do NOT tap it: on a talk-back/role-play screen it races the
            # transition into recording.  Let the prompt audio finish and
            # wait for the recording state to appear on its own.
            time.sleep(0.5)
            continue
        # Require the clickable av_anim node too: the text can appear a moment
        # before the waveform is laid out (tap_wave_finish would then raise).
        if ui.is_recording(xml):
            recording = True
            break
        time.sleep(0.25)
    if not recording:
        ui.save_xml(xml, str(out / "no_recording_timer.xml"))
        adb.screenshot(adb.DEFAULT_SERIAL, out / "no_recording_timer.png")
        raise RuntimeError("Did not reach recording state after tapping challenge")

    ui.save_xml(xml, str(out / "recording_start.xml"))
    adb.screenshot(adb.DEFAULT_SERIAL, out / "recording_start.png")
    print(f"RECORDING_ACTIVE t={time.monotonic() - t0:.2f}", flush=True)
    time.sleep(0.15)
    play_start = time.monotonic()
    winsound.PlaySound(str(full), winsound.SND_FILENAME)
    play_end = time.monotonic()
    print(f"PLAYBACK_DONE t={time.monotonic() - t0:.2f}", flush=True)
    time.sleep(0.8)
    xml_after = ui.get_xml()
    # Wait for the clickable waveform to finish rendering before tapping.
    ready_deadline = time.monotonic() + 5.0
    while not ui.is_wave_ready(xml_after) and time.monotonic() < ready_deadline:
        time.sleep(0.3)
        xml_after = ui.get_xml()
    ui.save_xml(xml_after, str(out / "after_playback.xml"))
    adb.screenshot(adb.DEFAULT_SERIAL, out / "after_playback.png")
    print(
        "AFTER_PLAYBACK:",
        " | ".join(
            text
            for _, text in ui.visible_texts(xml_after)
            if "倒计时" in text or text.isdigit() or "点击波纹" in text
        ),
        flush=True,
    )
    print(f"TAP_STOP t={time.monotonic() - t0:.2f}", flush=True)
    if not ui.is_wave_ready(xml_after):
        raise RuntimeError("Recording state has no clickable av_anim yet; not tapping blindly")
    ui.tap_wave_finish(xml_after)
    result = wait_for_result(out)
    result["timeline"] = {
        "challenge_to_recording": round(play_start - t0, 2),
        "playback_seconds": round(play_end - play_start, 2),
        "skipped_preview": skipped_preview,
    }
    (out / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("RESULT", json.dumps(result, ensure_ascii=False), flush=True)
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--capture-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run_read_challenge(args.out_dir, speed=args.speed, capture_only=args.capture_only), ensure_ascii=False, indent=2))
