# -*- coding: utf-8 -*-
"""Deck-JSON (decks/<id>.json) -> animiertes MP4 mit Kokoro-Stimmen und wortgenauer Animation. Laeuft in GitHub Actions.
  python tools/render_video.py --ids a,b --voice af_heart,am_michael --out videos
Ablauf je Deck: HTML5-Player bauen -> je Folie Kokoro-WAV (Stimmen wechseln) -> faster-whisper erfasst die Wortzeiten ->
Abgleich mit dem Sprechertext -> Playwright-Frames, Elemente erscheinen, wenn das passende Wort gesprochen wird -> ffmpeg je Folie -> Zusammenschnitt.
Die Wortzeiten werden als <id>.words.json neben dem Video abgelegt. Kein Fortschrittsbalken im Bild."""
import argparse, difflib, json, os, pathlib, re, subprocess, sys, shutil
import soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import alex_deck_html as H

ROOT = pathlib.Path(__file__).resolve().parent.parent
FPS, PAD, TAIL = 20, 0.9, 0.6


def sh(*c):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(" ".join(map(str, c))[:120] + "\n" + r.stderr[-600:])


def kokoro(models):
    from kokoro_onnx import Kokoro
    return Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin"))


def norm(w):
    return re.sub(r"[^a-z0-9]+", "", w.lower())


def whisper_words(model, wav):
    w16 = pathlib.Path(str(wav) + ".16k.wav")   # eigene Umwandlung: umgeht av.open() von faster-whisper
    sh("ffmpeg", "-y", "-i", wav, "-ar", 16000, "-ac", 1, w16)
    audio, _sr = sf.read(str(w16), dtype="float32")
    segs, _ = model.transcribe(audio, language="en", word_timestamps=True, beam_size=1, vad_filter=False, condition_on_previous_text=False)
    return [(norm(w.word), float(w.start), float(w.end)) for s in segs for w in (s.words or []) if norm(w.word)]


def align(text, ww, dur):
    """Sprechertext-Woerter -> Startzeit (Sekunden). Gleiche Woerter werden direkt zugeordnet, Luecken (z. B. Zahlen) interpoliert."""
    toks = text.split()
    nt = [norm(t) for t in toks]
    wn = [w[0] for w in ww]
    t = [None] * len(toks)
    sm = difflib.SequenceMatcher(None, nt, wn, autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            if nt[a + k]: t[a + k] = ww[b + k][1]
    known = [i for i, v in enumerate(t) if v is not None]
    if not known:  # Notfall: gleichmaessig verteilen
        return [{"w": w, "t": round(dur * i / max(1, len(toks)), 3)} for i, w in enumerate(toks)]
    first, last = known[0], known[-1]
    for i in range(first):
        t[i] = t[first] * i / max(1, first)
    for i in range(last + 1, len(toks)):
        t[i] = t[last] + (dur - t[last]) * (i - last) / max(1, len(toks) - last)
    for x, y in zip(known, known[1:]):
        for i in range(x + 1, y):
            t[i] = t[x] + (t[y] - t[x]) * (i - x) / (y - x)
    for i in range(1, len(t)):
        if t[i] < t[i - 1]: t[i] = t[i - 1]
    return [{"w": w, "t": round(v, 3)} for w, v in zip(toks, t)]


def pick_voice(voices, typ, content_idx):
    if len(voices) == 1 or typ in ("title", "summary"): return voices[0]
    return voices[(content_idx + 1) % len(voices)]


def render(i, k, wm, voices, outdir, speed):
    from playwright.sync_api import sync_playwright
    work = ROOT / "work" / i; shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
    H.build(i, work)
    words_out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1920, "height": 1080}); pg.goto((work / f"{i}.html").as_uri())
        pg.evaluate("document.fonts.ready.then(()=>1)")
        n = pg.evaluate("__count()"); segs = []; ci = 0
        for s in range(n):
            typ = pg.evaluate(f"__type({s})")
            txt = pg.evaluate(f"__narration({s})").strip() or " "
            voice = pick_voice(voices, typ, ci)
            if typ not in ("title", "summary"): ci += 1
            wav = work / f"a{s:02d}.wav"; samples, sr = k.create(txt, voice=voice, speed=speed, lang="en-us"); sf.write(str(wav), samples, sr)
            adur = len(samples) / sr; dur = adur + PAD
            ww = whisper_words(wm, wav); words = align(txt, ww, adur)
            words_out[s] = {"voice": voice, "type": typ, "text": txt, "duration": round(adur, 2), "whisper": [{"w": a, "s": round(b_, 3), "e": round(c, 3)} for a, b_, c in ww]}
            pg.evaluate("(a)=>__load(a[0],a[1])", [s, words])
            end = pg.evaluate("__end()")
            anim = min(dur - 0.2, max(1.0, end + TAIL))
            frames = int(anim * FPS)
            fr = work / f"f{s:02d}"; fr.mkdir()
            for f in range(frames + 1):
                pg.evaluate(f"__at({f / FPS})"); pg.screenshot(path=str(fr / f"{f:04d}.png"))
            seg = work / f"s{s:02d}.mp4"
            sh("ffmpeg", "-y", "-framerate", FPS, "-i", fr / "%04d.png", "-i", wav, "-filter_complex",
               f"[0:v]tpad=stop_mode=clone:stop_duration={dur:.2f},fps=30,format=yuv420p[v];[1:a]apad,aresample=44100[a]",
               "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", seg)
            segs.append(seg); shutil.rmtree(fr)
            print(f"  slide {s} {typ} voice={voice} audio={adur:.1f}s anim={anim:.1f}s frames={frames}", flush=True)
        b.close()
    lst = work / "list.txt"; lst.write_text("\n".join(f"file '{s.name}'" for s in segs), encoding="utf-8")
    outdir.mkdir(parents=True, exist_ok=True)
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", outdir / f"{i}.mp4")
    (outdir / f"{i}.words.json").write_text(json.dumps(words_out, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(work)
    print("ok", i, n, "Folien", flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ids", default=""); ap.add_argument("--voice", default="af_heart,am_michael")
    ap.add_argument("--out", default="videos"); ap.add_argument("--models", default="models"); ap.add_argument("--speed", type=float, default=0.97)
    ap.add_argument("--whisper", default="base.en")
    a = ap.parse_args(); os.environ["DECK_DIR"] = str(ROOT / "decks")
    voices = [v.strip() for v in a.voice.split(",") if v.strip()]
    ids = [x for x in a.ids.split(",") if x] or sorted(p.stem for p in (ROOT / "decks").glob("*.json"))
    k = kokoro(ROOT / a.models)
    from faster_whisper import WhisperModel
    wm = WhisperModel(a.whisper, device="cpu", compute_type="int8")
    failed = 0
    for i in ids:
        try: render(i, k, wm, voices, ROOT / a.out, a.speed)
        except Exception as e:
            failed += 1; print("FEHLER", i, str(e)[:500], flush=True)
    if failed: sys.exit(1)


if __name__ == "__main__":
    main()
