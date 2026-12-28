"""Text to a voice, on this PC: the WAV the pendant plays (worker/pendant.py).

Windows' own voices do it (tools/speak.ps1), so nothing the family's tasks say leaves the house. Hebrew needs
Windows' Hebrew voice, which may have to be added once (firmware/README.md). Other systems use espeak-ng if
it's there.

Which voices this PC has, and a test sentence into data/voice-test.wav:   python -m worker.speech
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from pathlib import Path

RATE = 16000                 # what the pendant plays: 16 kHz, 16 bit, mono
MAX_S = 115                  # longer is cut: it has to fit in the pendant's memory
SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "speak.ps1"


class SpeechError(Exception):
    """No voice, or it failed; the message says what to do."""


def speak(text: str, language: str = "he", voice: str = "") -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "text.txt", Path(tmp) / "voice.wav"
        src.write_text(text, encoding="utf-8")
        if sys.platform == "win32":
            _run([*_powershell(), "-Language", language, "-Voice", voice, "-TextFile", str(src), "-Out", str(out)])
        elif shutil.which("espeak-ng"):
            _run(["espeak-ng", "-v", voice or language, "-f", str(src), "-w", str(out)])
        else:
            raise SpeechError("this PC has no voice to read with (Windows' own, or espeak-ng elsewhere)")
        try:
            return to_pendant(out.read_bytes())
        except (OSError, wave.Error, EOFError) as e:
            raise SpeechError(f"the voice made no sound file ({e})") from e


def voices() -> list[str]:
    """The Windows voices here, as "he-IL  Microsoft Asaf"."""
    return [ln.strip() for ln in _run([*_powershell(), "-List"]).splitlines() if ln.strip()]


def to_pendant(wav: bytes) -> bytes:
    """Any 16-bit WAV as 16 kHz mono."""
    with wave.open(io.BytesIO(wav)) as f:
        channels, width, rate = f.getnchannels(), f.getsampwidth(), f.getframerate()
        if width != 2:
            raise wave.Error(f"{width * 8}-bit sound")
        pcm = array("h", f.readframes(min(f.getnframes(), rate * MAX_S)))
    if sys.byteorder == "big":
        pcm.byteswap()
    pcm = pcm[::channels]
    if rate != RATE and pcm:
        step, last = rate / RATE, len(pcm) - 1
        out = array("h")
        for i in range(int(len(pcm) / step)):
            x = i * step
            k = int(x)
            a = pcm[k]
            out.append(a + int((pcm[min(k + 1, last)] - a) * (x - k)))
        pcm = out
    if sys.byteorder == "big":
        pcm.byteswap()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(pcm.tobytes())
    return buf.getvalue()


def _powershell() -> list[str]:
    # Windows PowerShell, not pwsh: only 5.1 can call Windows' speech directly.
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT)]


def _run(cmd: list[str]) -> str:
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=40, **flags)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SpeechError(f"the voice didn't answer ({type(e).__name__})") from e
    if r.returncode != 0:
        why = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise SpeechError(why[0][:300] if why else f"the voice failed ({r.returncode})")
    return r.stdout.decode("utf-8", "replace")


def main() -> None:
    from .config import load
    from .pendant import TEXT, PendantConfig
    cfg = load()
    p = PendantConfig.from_raw(cfg.pendant)
    try:
        if sys.platform == "win32":
            print("Voices on this PC:", *(voices() or ["none"]), sep="\n  ")
        wav = speak(TEXT[p.language]["none"], p.language, p.voice)
    except SpeechError as e:
        raise SystemExit(f"Can't read aloud: {e}") from None
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    (cfg.data_dir / "voice-test.wav").write_bytes(wav)
    print(f"It works. Listen to {cfg.data_dir / 'voice-test.wav'}")


if __name__ == "__main__":
    main()
