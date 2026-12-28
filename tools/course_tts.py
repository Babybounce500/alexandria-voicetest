# -*- coding: utf-8 -*-
"""Kursmodule: Sprechertext (course/vo/<n>.txt, Abschnitte "[Folie N]") -> Kokoro-WAV je Folie + Whisper-Wortzeiten.
Ausgabe je Modul: out/<n>/Folie_NNN.wav (24 kHz mono) und out/<n>/woerter.json ({"1": [[wort, start, ende], ...]}).
Laeuft in GitHub Actions (workflow course-tts). Danach lokal/Actions: animieren."""
import argparse, json, pathlib, re, sys
import numpy as np, soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import render_video as RV
ROOT = pathlib.Path(__file__).resolve().parent.parent
def sentences(t):
    s = [x.strip() for x in re.split(r"(?<=[.!?])\s+", t) if x.strip()]
    out, cur = [], ""
    for x in s:
        if cur and len(cur) + len(x) > 260: out.append(cur); cur = x
        else: cur = (cur + " " + x).strip()
    return out + ([cur] if cur else [])
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--modules", required=True); ap.add_argument("--voice", default="af_heart,am_michael"); ap.add_argument("--speed", type=float, default=1.0); ap.add_argument("--out", default="out")
    a = ap.parse_args(); voices = a.voice.split(",")
    k = RV.kokoro(ROOT / "models")
    from faster_whisper import WhisperModel
    wm = WhisperModel("base.en", device="cpu", compute_type="int8")
    for n in [x.strip() for x in a.modules.split(",") if x.strip()]:
        txt = (ROOT / "course/vo" / f"{n}.txt").read_text(encoding="utf-8")
        slides = {int(m[1]): m[2].strip() for m in re.finditer(r"\[Folie (\d+)\]\s*\n(.*?)(?=\n\[Folie \d+\]|\Z)", txt, re.S)}
        od = ROOT / a.out / n; od.mkdir(parents=True, exist_ok=True); words = {}
        for i in sorted(slides):
            voice = voices[0] if i == 1 or len(voices) == 1 else voices[i % len(voices)]
            parts = []; sr = 24000
            for s in sentences(slides[i]):
                smp, sr = k.create(s, voice=voice, speed=a.speed, lang="en-us"); parts += [smp, np.zeros(int(sr * 0.22), dtype=smp.dtype)]
            smp = np.concatenate(parts); wav = od / f"Folie_{i:03d}.wav"; sf.write(str(wav), smp, sr)
            ww = RV.whisper_words(wm, wav)
            words[str(i)] = [[w, round(s0, 3), round(e, 3)] for w, s0, e in ww]
            wav.with_name(wav.name + ".16k.wav").unlink(missing_ok=True)
            print(f"module {n} slide {i} voice={voice} {len(smp)/sr:.1f}s words={len(ww)}", flush=True)
        (od / "woerter.json").write_text(json.dumps(words), encoding="utf-8")
if __name__ == "__main__": main()
