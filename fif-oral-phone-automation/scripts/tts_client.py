"""Small client for the locally running GPT-SoVITS api_v2 server.

Start the server from the GPT-SoVITS project root (the ``custom:`` section
of GPT_SoVITS/configs/tts_infer.yaml selects the voice/weights):

    .\\runtime\\python.exe -I api_v2.py -a 127.0.0.1 -p 9880

Set these environment variables *before importing this module* -- they are
read at import time:

    FIF_TTS_URL         API endpoint (default http://127.0.0.1:9880/tts)
    FIF_TTS_ROOT        GPT-SoVITS project root (only used for the default ref path)
    FIF_TTS_REF_AUDIO   a 3-10 s reference clip from logs/<voice>/5-wav32k/
    FIF_TTS_REF_TEXT    the text spoken in that reference clip

Example:
    import tts_client
    tts_client.synthesize("Sorry I am late.", "out.wav", speed_factor=0.92)

For a whole content JSON use the batch CLI ``gpt_sovits_tts.py``.
The module-level values above may also be overridden directly after import
(tts_client.REF_AUDIO = Path(...), tts_client.REF_TEXT = "...",
tts_client.API_URL = "...").
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
import wave
from pathlib import Path


# All paths are user-supplied: no machine-specific locations are baked in.
TTS_ROOT = Path(os.environ.get("FIF_TTS_ROOT", str(Path.home() / "GPT-SoVITS")))
REF_AUDIO = Path(
    os.environ.get("FIF_TTS_REF_AUDIO", str(TTS_ROOT / "reference.wav"))
)
REF_TEXT = os.environ.get("FIF_TTS_REF_TEXT", "")
API_URL = os.environ.get("FIF_TTS_URL", "http://127.0.0.1:9880/tts")


def synthesize(
    text: str,
    destination: str | Path,
    *,
    speed_factor: float = 1.0,
    text_split_method: str = "cut0",
    text_lang: str = "en",
    prompt_lang: str = "zh",
    seed: int = -1,
    timeout: float = 300.0,
) -> Path:
    payload = {
        "text": text,
        "text_lang": text_lang,
        "ref_audio_path": str(REF_AUDIO),
        "prompt_text": REF_TEXT,
        "prompt_lang": prompt_lang,
        "top_k": 15,
        "top_p": 1.0,
        "temperature": 1.0,
        "text_split_method": text_split_method,
        "batch_size": 1,
        "split_bucket": True,
        "speed_factor": speed_factor,
        "fragment_interval": 0.3,
        "seed": seed,
        "media_type": "wav",
        "streaming_mode": False,
        "parallel_infer": True,
        "repetition_penalty": 1.35,
        "sample_steps": 32,
        "super_sampling": False,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"TTS HTTP {exc.code}: {detail}") from exc
    if not content_type.startswith("audio/"):
        raise RuntimeError(f"TTS did not return audio ({content_type}): {data[:1000]!r}")
    if not data.startswith(b"RIFF"):
        raise RuntimeError(f"TTS response is not a RIFF/WAV: {data[:80]!r}")
    destination.write_bytes(data)
    return destination


def wav_info(path: str | Path) -> dict:
    with wave.open(str(path), "rb") as audio:
        return {
            "channels": audio.getnchannels(),
            "rate": audio.getframerate(),
            "frames": audio.getnframes(),
            "duration": audio.getnframes() / audio.getframerate(),
            "bytes": Path(path).stat().st_size,
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("text")
    parser.add_argument("output")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--split", default="cut0")
    args = parser.parse_args()
    output = synthesize(args.text, args.output, speed_factor=args.speed, text_split_method=args.split)
    print(json.dumps({"path": str(output), **wav_info(output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
