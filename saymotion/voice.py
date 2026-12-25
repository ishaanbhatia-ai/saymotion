"""Push-to-talk recording and spoken replies. Optional: `pip install saymotion[voice]`."""

from __future__ import annotations

import io
import wave


def record(samplerate: int = 16000) -> bytes:
    """Records from the default microphone between two Enter presses; returns WAV bytes."""
    import numpy as np
    import sounddevice as sd
    chunks = []

    def cb(indata, frames, t, status):
        chunks.append(indata.copy())

    input("  ● Press Enter and speak… ")
    with sd.InputStream(samplerate=samplerate, channels=1, dtype="int16", callback=cb):
        input("  ■ Listening. Press Enter when you're done. ")
    audio = np.concatenate(chunks) if chunks else np.zeros((0, 1), dtype="int16")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(samplerate)
        w.writeframes(audio.tobytes())
    return buf.getvalue()


class Speaker:
    """Offline text-to-speech (Windows SAPI, macOS, espeak on Linux). Silent if unavailable."""

    def __init__(self):
        try:
            import pyttsx3
            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", 185)
        except Exception:
            self.engine = None

    def say(self, text: str):
        if self.engine:
            self.engine.say(text)
            self.engine.runAndWait()
