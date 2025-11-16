import os, queue, sys
import pyttsx3

# ---------- TTS ----------
_tts = None
def speak(text: str, rate=185):
    global _tts
    if _tts is None:
        _tts = pyttsx3.init()
        _tts.setProperty('rate', rate)
    _tts.say(text)
    _tts.runAndWait()

# ---------- STT (optional) ----------
# Requires: pip install vosk sounddevice; download model to models/vosk-en
def listen_once(model_dir="models/vosk-en", seconds=5):
    try:
        from vosk import Model, KaldiRecognizer
        import sounddevice as sd
    except Exception:
        return "[voice error] install vosk & sounddevice"

    if not os.path.isdir(model_dir):
        return "[voice error] vosk model not found"

    model = Model(model_dir)
    rec = KaldiRecognizer(model, 16000)
    rec.SetWords(False)

    q = queue.Queue()

    def cb(indata, frames, time, status):
        q.put(bytes(indata))

    with sd.RawInputStream(samplerate=16000, blocksize = 8000, dtype='int16',
                           channels=1, callback=cb):
        import time as _t
        start = _t.time()
        while _t.time() - start < seconds:
            data = q.get()
            if rec.AcceptWaveform(data):
                pass
        res = rec.FinalResult()
    try:
        import json
        return json.loads(res).get("text","").strip() or "(no speech)"
    except Exception:
        return res
