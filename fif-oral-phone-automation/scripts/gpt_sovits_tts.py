"""Batch GPT-SoVITS synthesis for FiF content JSON.

The GPT-SoVITS API server must already be running, normally:
    .\\runtime\\python.exe -I api_v2.py -a 127.0.0.1 -p 9880
(from the GPT-SoVITS project root, with the wanted voice in the
``custom:`` section of GPT_SoVITS/configs/tts_infer.yaml).

Set the reference clip/text with environment variables *before* starting
this process (they are read when ``tts_client`` is imported):
    FIF_TTS_URL, FIF_TTS_ROOT, FIF_TTS_REF_AUDIO, FIF_TTS_REF_TEXT
or pass --url / --ref-audio / --ref-text on the command line.

Usage (from the scripts directory):
    python gpt_sovits_tts.py _<tag>_content.json <out_dir> --prefix sent --speed 0.92

The content JSON is a plain string array, e.g. the file produced by a
``collect_practice`` step.  Output files are ``<out_dir>/<prefix>_01.wav`` ...
and can be passed directly as ``audio_paths`` to fif_sequential /
fif_roleplay / fif_runner.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import wave
from pathlib import Path


def _wav_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as audio:
            return audio.getnframes() / float(audio.getframerate())
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch GPT-SoVITS TTS for FiF content JSON")
    parser.add_argument("content", help="JSON string array, e.g. _<tag>_content.json")
    parser.add_argument("out_dir", help="directory for the generated wav files")
    parser.add_argument("--prefix", default="sent", help="file prefix (default: sent)")
    parser.add_argument("--speed", type=float, default=0.92, help="speed_factor (default: 0.92)")
    parser.add_argument("--split", default="cut0", help="text_split_method (default: cut0)")
    parser.add_argument("--lang", default="en", help="text language code (default: en)")
    parser.add_argument("--prompt-lang", default="zh", help="reference prompt language (default: zh)")
    parser.add_argument("--ref-audio", default=None, help="override FIF_TTS_REF_AUDIO")
    parser.add_argument("--ref-text", default=None, help="override FIF_TTS_REF_TEXT")
    parser.add_argument("--url", default=None, help="override FIF_TTS_URL")
    parser.add_argument("--redo", action="store_true", help="re-synthesize even if the wav exists")
    args = parser.parse_args()

    if args.url:
        os.environ["FIF_TTS_URL"] = args.url
    if args.ref_audio:
        os.environ["FIF_TTS_REF_AUDIO"] = args.ref_audio
    if args.ref_text is not None:
        os.environ["FIF_TTS_REF_TEXT"] = args.ref_text

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import tts_client  # reads the FIF_TTS_* environment at import time

    if args.ref_audio:
        tts_client.REF_AUDIO = Path(args.ref_audio)
    if args.ref_text is not None:
        tts_client.REF_TEXT = args.ref_text

    if not Path(tts_client.REF_AUDIO).is_file():
        raise SystemExit(
            "FIF_TTS_REF_AUDIO does not point to a file: "
            f"{tts_client.REF_AUDIO!s}\n"
            "Set FIF_TTS_REF_AUDIO (or --ref-audio) to a 3-10 s clip from "
            "<GPT-SoVITS root>/logs/<voice>/5-wav32k/."
        )
    if not tts_client.REF_TEXT:
        print("WARNING: FIF_TTS_REF_TEXT is empty; GPT-SoVITS usually needs the "
              "reference text to match the reference clip.", flush=True)

    content = Path(args.content)
    texts = json.loads(content.read_text(encoding="utf-8-sig"))
    if not isinstance(texts, list) or not all(isinstance(t, str) and t.strip() for t in texts):
        raise SystemExit(f"{content}: expected a JSON array of non-empty strings")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"content={len(texts)} sentences; out={out_dir}; api={tts_client.API_URL}", flush=True)
    print(f"ref_audio={tts_client.REF_AUDIO}; ref_text={tts_client.REF_TEXT[:60]!r}", flush=True)

    failures = 0
    for i, text in enumerate(texts, 1):
        target = out_dir / f"{args.prefix}_{i:02d}.wav"
        if target.exists() and not args.redo:
            dur = _wav_duration(target)
            if dur is not None and dur > 0.2:
                print(f"reuse {target.name} ({dur:.2f}s)", flush=True)
                continue
        started = time.time()
        try:
            tts_client.synthesize(
                text,
                target,
                speed_factor=args.speed,
                text_split_method=args.split,
                text_lang=args.lang,
                prompt_lang=args.prompt_lang,
            )
        except Exception as exc:  # keep going: one bad sentence should not kill the batch
            failures += 1
            print(f"FAIL {i:02d}: {exc!r}", flush=True)
            continue
        dur = _wav_duration(target)
        print(f"OK {i:02d} {dur:.2f}s in {time.time() - started:.1f}s: {text[:90]}", flush=True)

    print(f"DONE: {len(texts) - failures}/{len(texts)} -> {out_dir} (failures={failures})", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
