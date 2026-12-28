# -*- coding: utf-8 -*-
"""Deck-JSON (decks/<id>.json) -> animiertes MP4 mit Kokoro-Stimme. Laeuft in GitHub Actions.
  python tools/render_video.py --ids a,b --voice af_heart --out videos
Ablauf je Deck: HTML5-Player bauen -> je Folie Kokoro-WAV -> Playwright-Frames (Animation deterministisch, 15 fps in den
ersten 1,6 s, danach Standbild) -> ffmpeg je Folie -> Zusammenschnitt. Kein Fortschrittsbalken im Bild."""
import argparse, json, os, pathlib, subprocess, sys, wave, shutil
import soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import alex_deck_html as H

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANIM, FPS, PAD = 1.6, 15, 0.9


def sh(*c):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(" ".join(map(str, c))[:120] + "\n" + r.stderr[-600:])


def kokoro(models):
    from kokoro_onnx import Kokoro
    return Kokoro(str(models / "kokoro-v1.0.onnx"), str(models / "voices-v1.0.bin"))


def render(i, k, voice, outdir, speed):
    from playwright.sync_api import sync_playwright
    work = ROOT / "work" / i; shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
    page = H.build(i, work)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1920, "height": 1080}); pg.goto((work / f"{i}.html").as_uri())
        n = pg.evaluate("__count()"); segs = []
        for s in range(n):
            txt = pg.evaluate(f"__narration({s})").strip() or " "
            wav = work / f"a{s:02d}.wav"; samples, sr = k.create(txt, voice=voice, speed=speed, lang="en-us"); sf.write(str(wav), samples, sr)
            dur = len(samples) / sr + PAD
            fr = work / f"f{s:02d}"; fr.mkdir()
            frames = int(ANIM * FPS)
            for f in range(frames + 1):
                pg.evaluate(f"__show({s},{f / FPS})"); pg.screenshot(path=str(fr / f"{f:03d}.png"))
            seg = work / f"s{s:02d}.mp4"
            sh("ffmpeg", "-y", "-framerate", FPS, "-i", fr / "%03d.png", "-i", wav, "-filter_complex",
               f"[0:v]tpad=stop_mode=clone:stop_duration={dur:.2f},fps=30,format=yuv420p[v];[1:a]apad,aresample=44100[a]",
               "-map", "[v]", "-map", "[a]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", seg)
            segs.append(seg); shutil.rmtree(fr)
        b.close()
    lst = work / "list.txt"; lst.write_text("\n".join(f"file '{s.name}'" for s in segs), encoding="utf-8")
    outdir.mkdir(parents=True, exist_ok=True)
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", outdir / f"{i}.mp4")
    shutil.rmtree(work)
    print("ok", i, n, "Folien", flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ids", default=""); ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--out", default="videos"); ap.add_argument("--models", default="models"); ap.add_argument("--speed", type=float, default=0.97)
    a = ap.parse_args(); os.environ["DECK_DIR"] = str(ROOT / "decks")
    ids = [x for x in a.ids.split(",") if x] or sorted(p.stem for p in (ROOT / "decks").glob("*.json"))
    k = kokoro(ROOT / a.models)
    for i in ids:
        try: render(i, k, a.voice, ROOT / a.out, a.speed)
        except Exception as e: print("FEHLER", i, str(e)[:500], flush=True)


if __name__ == "__main__":
    main()
