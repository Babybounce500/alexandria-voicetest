#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alexandria voice listening test: Piper + Kokoro samples -> work\\voicetest\\index.html.

Run with the system Python (not the venv):
  py tools\\alex_voicetest.py build [--max-en 40] [--force]
  py tools\\alex_voicetest.py kokoro [--force]     (needs work\\voicetest\\kokoro-venv)
  py tools\\alex_voicetest.py html                 (rebuild voices.json + index.html only)

Steps: catalogue -> selection -> download (throttled, resumable) -> Piper generation
-> license read from MODEL_CARD -> voices.json -> index.html.
Everything large lives under work\\voicetest (never on C:). Results are cached in
work\\voicetest\\results.json, so an interrupted run continues where it stopped.
"""
import argparse, json, os, re, shutil, subprocess, sys, time, wave
import urllib.error, urllib.parse, urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("VOICETEST_WORK", str(ROOT / "work")))
PIPER_PY = Path(os.environ.get("VOICETEST_PY", sys.executable))
KOKORO_PY = Path(os.environ.get("VOICETEST_PY", sys.executable))
SYS_PY = sys.executable
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/raw/main/voices.json"
HF_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
HF_TREE = "https://huggingface.co/rhasspy/piper-voices/tree/main/"
KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_CARD = "https://huggingface.co/hexgrad/Kokoro-82M/raw/main/README.md"
KOKORO_PAGE = "https://huggingface.co/hexgrad/Kokoro-82M"
UA = "alexandria-voicetest/1.0"
PAUSE_S = 0

ORIGINAL = ("The Large Hadron Collider, completed in 2008, accelerates protons to 99.9999991 percent of the speed of light. "
            "CRISPR-Cas9, introduced in 2012, lets scientists edit DNA with great precision. "
            "Dr. Jennifer Doudna and Emmanuelle Charpentier received the 2020 Nobel Prize in Chemistry.")
PREPARED = ("The Large Hadron Collider, completed in two thousand eight, accelerates protons to ninety-nine point nine nine nine nine nine nine one percent of the speed of light. "
            "CRISPR Cas nine, introduced in twenty twelve, lets scientists edit D N A with great precision. "
            "Doctor Jennifer Doudna and Emmanuelle Charpentier received the twenty twenty Nobel Prize in Chemistry.")
NEUTRAL_EN = "Zagreb is the capital of Croatia and has about 770,000 inhabitants."
MT = "machine translation, may contain errors"
FALLBACK = "English neutral sentence, not a test of this language"

# Translations of one neutral sentence (number + year style) per language family.
TEXTS = {
    "af": "Zagreb is die hoofstad van Kroasië en het ongeveer 770 000 inwoners.",
    "ar": "زغرب هي عاصمة كرواتيا ويبلغ عدد سكانها نحو 770 ألف نسمة.",
    "bg": "Загреб е столицата на Хърватия и има около 770 000 жители.",
    "bn": "জাগরেব ক্রোয়েশিয়ার রাজধানী এবং এখানে প্রায় ৭,৭০,০০০ জন মানুষ বাস করে।",
    "ca": "Zagreb és la capital de Croàcia i té uns 770.000 habitants.",
    "cs": "Záhřeb je hlavní město Chorvatska a má přibližně 770 000 obyvatel.",
    "da": "Zagreb er hovedstaden i Kroatien og har cirka 770.000 indbyggere.",
    "de": "Zagreb ist die Hauptstadt Kroatiens und hat etwa 770.000 Einwohner.",
    "el": "Το Ζάγκρεμπ είναι η πρωτεύουσα της Κροατίας και έχει περίπου 770.000 κατοίκους.",
    "es": "Zagreb es la capital de Croacia y tiene unos 770.000 habitantes.",
    "et": "Zagreb on Horvaatia pealinn ja seal elab umbes 770 000 inimest.",
    "eu": "Zagreb Kroaziako hiriburua da, eta 770.000 biztanle inguru ditu.",
    "fa": "زاگرب پایتخت کرواسی است و حدود ۷۷۰ هزار نفر جمعیت دارد.",
    "fi": "Zagreb on Kroatian pääkaupunki ja siellä asuu noin 770 000 ihmistä.",
    "fr": "Zagreb est la capitale de la Croatie et compte environ 770 000 habitants.",
    "gu": "ઝાગ્રેબ ક્રોએશિયાની રાજધાની છે અને અહીં લગભગ 7,70,000 લોકો રહે છે.",
    "he": "זאגרב היא בירת קרואטיה ויש בה כ-770,000 תושבים.",
    "hi": "ज़ाग्रेब क्रोएशिया की राजधानी है और यहाँ लगभग 7,70,000 लोग रहते हैं।",
    "hu": "Zágráb Horvátország fővárosa, és körülbelül 770 000 lakosa van.",
    "hy": "Զագրեբը Խորվաթիայի մայրաքաղաքն է և ունի մոտ 770 հազար բնակիչ։",
    "id": "Zagreb adalah ibu kota Kroasia dan memiliki sekitar 770.000 penduduk.",
    "is": "Zagreb er höfuðborg Króatíu og þar búa um 770.000 manns.",
    "it": "Zagabria è la capitale della Croazia e ha circa 770.000 abitanti.",
    "ja": "ザグレブはクロアチアの首都で、人口は約77万人です。",
    "ka": "ზაგრები ხორვატიის დედაქალაქია და აქ დაახლოებით 770 000 ადამიანი ცხოვრობს.",
    "kk": "Загреб — Хорватияның астанасы, онда шамамен 770 000 адам тұрады.",
    "kn": "ಜಾಗ್ರೆಬ್ ಕ್ರೊಯೇಷಿಯಾದ ರಾಜಧಾನಿಯಾಗಿದ್ದು ಸುಮಾರು 770,000 ಜನರು ಇಲ್ಲಿ ವಾಸಿಸುತ್ತಾರೆ.",
    "ko": "자그레브는 크로아티아의 수도이며 인구는 약 77만 명입니다.",
    "ku": "Zagreb paytexta Kroatyayê ye û nêzîkî 770 hezar kes tê de dijîn.",
    "lb": "Zagreb ass d'Haaptstad vu Kroatien an huet ongeféier 770.000 Awunner.",
    "lt": "Zagrebas yra Kroatijos sostinė ir jame gyvena apie 770 000 gyventojų.",
    "lv": "Zagreba ir Horvātijas galvaspilsēta, un tajā dzīvo aptuveni 770 000 iedzīvotāju.",
    "ml": "സാഗ്രെബ് ക്രൊയേഷ്യയുടെ തലസ്ഥാനമാണ്; ഇവിടെ ഏകദേശം 7,70,000 ജനങ്ങൾ താമസിക്കുന്നു.",
    "mr": "झाग्रेब हे क्रोएशियाची राजधानी आहे आणि तिथे सुमारे 7,70,000 लोक राहतात.",
    "ne": "जाग्रेब क्रोएसियाको राजधानी हो र यहाँ करिब ७,७०,००० मानिस बस्छन्।",
    "nl": "Zagreb is de hoofdstad van Kroatië en heeft ongeveer 770.000 inwoners.",
    "no": "Zagreb er hovedstaden i Kroatia og har omtrent 770 000 innbyggere.",
    "pl": "Zagrzeb jest stolicą Chorwacji i ma około 770 000 mieszkańców.",
    "pt": "Zagreb é a capital da Croácia e tem cerca de 770 000 habitantes.",
    "ro": "Zagreb este capitala Croației și are aproximativ 770 000 de locuitori.",
    "ru": "Загреб — столица Хорватии, в нём живёт около 770 000 человек.",
    "si": "සාග්‍රෙබ් යනු ක්‍රොඒෂියාවේ අගනුවර වන අතර එහි මිනිසුන් 770,000ක් පමණ වාසය කරයි.",
    "sk": "Záhreb je hlavné mesto Chorvátska a má približne 770 000 obyvateľov.",
    "sl": "Zagreb je glavno mesto Hrvaške in ima okoli 770.000 prebivalcev.",
    "sq": "Zagrebi është kryeqyteti i Kroacisë dhe ka rreth 770 mijë banorë.",
    "sr": "Загреб је главни град Хрватске и има око 770.000 становника.",
    "sv": "Zagreb är Kroatiens huvudstad och har cirka 770 000 invånare.",
    "sw": "Zagreb ni mji mkuu wa Kroatia na una wakazi wapatao 770,000.",
    "ta": "ஸாக்ரெப் குரோவேஷியாவின் தலைநகரம்; இங்கு சுமார் 7,70,000 மக்கள் வசிக்கிறார்கள்.",
    "te": "జాగ్రెబ్ క్రొయేషియా రాజధాని, ఇక్కడ సుమారు 7,70,000 మంది నివసిస్తున్నారు.",
    "th": "ซาเกร็บเป็นเมืองหลวงของโครเอเชีย และมีประชากรราว 770,000 คน",
    "tr": "Zagreb, Hırvatistan'ın başkentidir ve yaklaşık 770.000 nüfusa sahiptir.",
    "uk": "Загреб — столиця Хорватії, і в ньому живе близько 770 000 людей.",
    "ur": "زغرب کروشیا کا دارالحکومت ہے اور اس کی آبادی تقریباً 770,000 ہے۔",
    "vi": "Zagreb là thủ đô của Croatia và có khoảng 770.000 dân.",
    "zh": "萨格勒布是克罗地亚的首都，人口约为七十七万。",
}
HR_TEXT = "Zagreb je glavni grad Hrvatske i ima oko 770.000 stanovnika."
# Languages without a reliable translation here (st, tn, tt, xh, cy): the English neutral sentence is used and flagged.

TUNED = {"length_scale": 1.08, "noise_scale": 0.6, "noise_w_scale": 0.7, "sentence_silence": 0.35}
POLISH_AF = "highpass=f=70,acompressor=threshold=-18dB:ratio=3:attack=20:release=250,loudnorm=I=-16:TP=-1.5:LRA=11"
PREFER_EN = ["lessac", "ryan", "amy", "alba", "jenny_dioco", "cori", "northern_english_male", "hfc_female",
             "hfc_male", "joe", "kusal", "sam", "norman", "danny", "bryce", "john", "kathleen", "alan", "arctic"]
KOKORO_LANG = {"af": "en-us", "am": "en-us", "bf": "en-gb", "bm": "en-gb", "ef": "es", "em": "es",
               "ff": "fr-fr", "hf": "hi", "hm": "hi", "if": "it", "im": "it", "jf": "ja", "jm": "ja",
               "pf": "pt-br", "pm": "pt-br", "zf": "cmn", "zm": "cmn"}
KOKORO_NONEN = ["ff_siwis", "ef_dora", "if_sara", "pf_dora", "hf_alpha", "jf_alpha", "zf_xiaobei"]
KOKORO_ORDER = {"af": 0, "bf": 1, "am": 2, "bm": 3}
KOKORO_GRADES = {"af_heart": "A", "af_alloy": "C", "af_aoede": "C+", "af_bella": "A-", "af_jessica": "D", "af_kore": "C+", "af_nicole": "B-", "af_nova": "C", "af_river": "D", "af_sarah": "C+", "af_sky": "C-", "am_adam": "F+", "am_echo": "D", "am_eric": "D", "am_fenrir": "C+", "am_liam": "D", "am_michael": "C+", "am_onyx": "D", "am_puck": "C+", "am_santa": "D-", "bf_alice": "D", "bf_emma": "B-", "bf_isabella": "C", "bf_lily": "D", "bm_daniel": "D", "bm_fable": "C", "bm_george": "C", "bm_lewis": "D+", "jf_alpha": "C+", "jf_gongitsune": "C", "jf_nezumi": "C-", "jf_tebukuro": "C", "jm_kumo": "C-", "zf_xiaobei": "D", "zf_xiaoni": "D", "zf_xiaoxiao": "D", "zf_xiaoyi": "D", "zm_yunjian": "D", "zm_yunxi": "D", "zm_yunxia": "D", "zm_yunyang": "D", "ef_dora": "?", "em_alex": "?", "em_santa": "?", "ff_siwis": "B-", "hf_alpha": "C", "hf_beta": "C", "hm_omega": "C", "hm_psi": "C", "if_sara": "C", "im_nicola": "C", "pf_dora": "?", "pm_alex": "?", "pm_santa": "?"}   # overall grades from hexgrad/Kokoro-82M VOICES.md ("?" = no grade listed)
KOKORO_EXCLUDE = {"af_nicole"}   # excluded on request
GRADE_RANK = {c: i for i, c in enumerate(["A","A-","B+","B","B-","C+","C","C-","D+","D","D-","F+","F","?"])}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def env():
    e = os.environ.copy()
    e["TEMP"] = e["TMP"] = str(WORK / "tmp")
    e["PIP_CACHE_DIR"] = str(WORK / "pipcache")
    return e


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg") or "ffmpeg"


def http_get(url, dest=None, retries=4):
    """Fetch url. Writes to dest (via .part) or returns bytes. HTTP 429 -> wait 30 s."""
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                if dest is None:
                    return r.read()
                tmp = Path(str(dest) + ".part")
                with open(tmp, "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
                tmp.replace(dest)
                return True
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                log("HTTP 429, waiting 30 s")
                time.sleep(30)
                continue
            raise
    return None


def load_results():
    p = WORK / "results.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save_results(res):
    p = WORK / "results.json"
    tmp = p.with_suffix(".json.part")
    tmp.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def classify(text):
    if not text or text == "not found":
        return "check"
    t = text.lower()
    if re.search(r"non-?commercial|\bnc\b|research only|for research|non commercial", t):
        return "restricted"
    if re.search(r"public domain|\bcc0\b|cc by|creative commons attribution|\bmit\b|apache", t):
        return "ok"
    return "check"


def read_license(model_dir, card_name):
    p = model_dir / "MODEL_CARD"
    if not p.exists():
        return "not found"
    txt = p.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"License:\s*(.+)", txt)
    return m.group(1).strip() if m else "not found"


def select(cat, max_en):
    """Returns a list of selection items (voice dict, speaker_id or None, language family, approx flag)."""
    items = []
    en = [v for v in cat.values()
          if v["language"]["code"] in ("en_US", "en_GB") and v["quality"] in ("medium", "high")]

    def rank(v):
        pref = PREFER_EN.index(v["name"]) if v["name"] in PREFER_EN else 99
        return (0 if v["quality"] == "high" else 1, pref, v["key"])

    en.sort(key=rank)
    for v in en:
        if len([i for i in items if i["lang"] == "en"]) >= max_en:
            break
        if v.get("num_speakers", 1) > 1:
            spk = sorted(v["speaker_id_map"].items(), key=lambda kv: kv[1])[:3]
            for name, sid in spk:
                if len([i for i in items if i["lang"] == "en"]) < max_en:
                    items.append({"v": v, "speaker": sid, "lang": "en"})
        else:
            items.append({"v": v, "speaker": None, "lang": "en"})

    # one voice per non-English language family (best quality first, then name)
    fams = {}
    for v in cat.values():
        code = v["language"]["code"]
        fam = v["language"]["family"]
        if fam == "en":
            continue
        fams.setdefault(fam, []).append(v)
    for fam in sorted(fams):
        cands = sorted(fams[fam], key=lambda v: (0 if v["quality"] == "high" else 1 if v["quality"] == "medium" else 2, v["key"]))
        v = cands[0]
        items.append({"v": v, "speaker": None, "lang": fam})
    # Croatian: no hr voice in the catalogue -> approximations with close Slavic voices
    for fam in ("sr", "sl", "sk", "cs"):
        for it in items:
            if it["lang"] == fam and it["speaker"] is None:
                items.append({"v": it["v"], "speaker": None, "lang": "hr", "approx": True})
                break
    return items


def piper_id(item):
    v = item["v"]
    base = f"piper-{v['key']}"
    if item["speaker"] is not None:
        base += f"-s{item['speaker']}"
    if item.get("approx"):
        base += "-hr-approx"
    return base


def build_entries(items, cat):
    entries = []
    for it in items:
        v = it["v"]
        onnx_key = next(k for k in v["files"] if k.endswith(".onnx"))
        cfg_key = onnx_key + ".json"
        card_key = "/".join(onnx_key.split("/")[:-1]) + "/MODEL_CARD"
        size = v["files"][onnx_key].get("size_bytes", 0)
        entry = {
            "id": piper_id(it), "engine": "piper", "voice": v["key"], "voice_name": v["name"],
            "speaker": it["speaker"], "language_code": v["language"]["code"],
            "language": v["language"].get("name_english", v["language"]["code"]),
            "lang": it["lang"], "quality": v["quality"], "num_speakers": v.get("num_speakers", 1),
            "onnx_key": onnx_key, "cfg_key": cfg_key, "card_key": card_key,
            "source_url": HF_TREE + "/".join(onnx_key.split("/")[:-1]),
            "size_mb": round(size / 1e6, 1), "approx": bool(it.get("approx")),
        }
        if it["lang"] == "en":
            entry["variants"] = ["plain", "tuned", "polished"]
        else:
            entry["variants"] = ["plain", "polished"]
        entries.append(entry)
    return entries


def download_voice(entry):
    d = WORK / "piper" / entry["voice"]
    d.mkdir(parents=True, exist_ok=True)
    ok = True
    for key in (entry["onnx_key"], entry["cfg_key"], entry["card_key"]):
        dest = d / key.split("/")[-1]
        if dest.exists() and dest.stat().st_size > 0:
            continue
        try:
            http_get(HF_BASE + urllib.parse.quote(key), dest)
            time.sleep(PAUSE_S)
        except urllib.error.HTTPError as e:
            if key == entry["card_key"] and e.code == 404:
                continue
            log(f"download failed {key}: HTTP {e.code}")
            ok = False
            break
        except Exception as ex:
            log(f"download failed {key}: {ex}")
            ok = False
            break
    return ok


def piper_settings(s):
    out = []
    for k, v in s.items():
        out += ["--" + k.replace("_", "-"), str(v)]
    return out


def to_mp3(src, dst, polish):
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(src)]
    if polish:
        cmd += ["-af", POLISH_AF]
    cmd += ["-ac", "1", "-codec:a", "libmp3lame", "-q:a", "4", str(dst)]
    r = subprocess.run(cmd, capture_output=True, env=env())
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr.decode("utf-8", "replace")[-500:])


def wav_seconds(p):
    with wave.open(str(p), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def variant_spec(entry, variant):
    lang = entry["lang"]
    if lang == "en":
        if variant == "plain":
            return ORIGINAL, {}, False
        if variant == "tuned":
            return PREPARED, TUNED, False
        return PREPARED, TUNED, True
    text, flag = text_for(lang)
    if variant == "plain":
        return text, {}, False
    return text, TUNED, True


def text_for(lang):
    if lang == "hr":
        return HR_TEXT, MT
    if lang in TEXTS:
        return TEXTS[lang], MT
    return NEUTRAL_EN, FALLBACK


def piper_generate(entry, out_dir, force):
    d = WORK / "piper" / entry["voice"]
    onnx = d / entry["onnx_key"].split("/")[-1]
    cfg = d / entry["cfg_key"].split("/")[-1]
    files, gen, audio = {}, 0.0, 0.0
    for variant in entry["variants"]:
        text, settings, polish = variant_spec(entry, variant)
        mp3 = out_dir / f"{entry['id']}-{variant}.mp3"
        if mp3.exists() and not force and entry.get("done_variants", {}).get(variant):
            files[variant] = entry["done_variants"][variant]
            gen += files[variant]["gen_s"]
            audio += files[variant]["audio_s"]
            continue
        txt = WORK / "tmp" / f"{entry['id']}.txt"
        txt.write_text(text + "\n", encoding="utf-8")
        wav = WORK / "tmp" / f"{entry['id']}-{variant}.wav"
        cmd = [str(PIPER_PY), "-m", "piper", "-m", str(onnx), "-c", str(cfg), "-i", str(txt), "-f", str(wav),
               "--data-dir", str(d)]
        if entry["speaker"] is not None:
            cmd += ["-s", str(entry["speaker"])]
        cmd += piper_settings(settings)
        t0 = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True, env=env(), timeout=900)
        if r.returncode != 0:
            raise RuntimeError("piper: " + r.stderr.decode("utf-8", "replace")[-800:])
        to_mp3(wav, mp3, polish)
        dt = time.perf_counter() - t0
        dur = wav_seconds(wav)
        wav.unlink()
        files[variant] = {"file": f"piper/{mp3.name}", "gen_s": round(dt, 2), "audio_s": round(dur, 2)}
        gen += dt
        audio += dur
    return files, gen, audio


def finish_entry(entry, files, gen, audio, status="ok", error=None):
    entry["files"] = {k: v["file"] for k, v in files.items()}
    entry["done_variants"] = files
    entry["gen_s"] = round(gen, 2)
    entry["audio_s"] = round(audio, 2)
    entry["rtf"] = round(gen / audio, 3) if audio > 0 else None
    entry["status"] = status
    if error:
        entry["error"] = error
    return entry


def cmd_build(args):
    WORK.mkdir(parents=True, exist_ok=True)
    for sub in ("tmp", "pipcache", "out/piper", "out/kokoro", "piper", "kokoro"):
        (WORK / sub).mkdir(parents=True, exist_ok=True)
    raw = WORK / "voices.raw.json"
    if not raw.exists():
        http_get(VOICES_URL, raw)
    cat = json.loads(raw.read_text(encoding="utf-8"))
    items = select(cat, args.max_en)
    entries = build_entries(items, cat)
    log(f"selected {len(entries)} Piper entries ({sum(1 for e in entries if e['lang']=='en')} English)")
    results = load_results()
    for e in entries:
        prev = results.get(e["id"])
        if prev and prev.get("status") == "ok" and not args.force:
            continue
        try:
            if not download_voice(e):
                raise RuntimeError("download failed")
            files, gen, audio = piper_generate(e, WORK / "out" / "piper", args.force)
            e = finish_entry(e, files, gen, audio)
            log(f"ok {e['id']} rtf={e['rtf']}")
        except Exception as ex:
            e = finish_entry(e, {}, 0.0, 0.0, status="failed", error=str(ex)[:600])
            log(f"FAILED {e['id']}: {str(ex)[:200]}")
        results[e["id"]] = e
        save_results(results)
    cmd_html(args)


def cmd_kokoro(args):
    if not KOKORO_PY.exists():
        log("kokoro-venv missing; create it with: " + SYS_PY + " -m venv " + str(WORK / "kokoro-venv"))
        return
    models = WORK / "kokoro"
    models.mkdir(parents=True, exist_ok=True)
    for name in ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin"):
        dest = models / name
        if not dest.exists():
            log("download", name)
            http_get(KOKORO_BASE + name, dest)
            time.sleep(PAUSE_S)
    card = http_get(KOKORO_CARD).decode("utf-8", "replace")
    m = re.search(r"^license:\s*(.+)$", card, re.M)
    license_text = ("license: " + m.group(1).strip() + " (hexgrad/Kokoro-82M README front matter)") if m else "not found"
    helper = WORK / "tmp" / "kokoro_gen.py"
    helper.write_text(KOKORO_HELPER, encoding="utf-8")

    def run_helper(jobs):
        jf = WORK / "tmp" / "kokoro_jobs.json"
        jf.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        cmd = [str(KOKORO_PY), str(helper), str(jf), str(models / "kokoro-v1.0.int8.onnx"), str(models / "voices-v1.0.bin")]
        r = subprocess.run(cmd, capture_output=True, env=env(), timeout=1800)
        lines = [json.loads(l) for l in r.stdout.decode("utf-8", "replace").splitlines() if l.startswith("{")]
        if r.returncode != 0 and not lines:
            raise RuntimeError("kokoro: " + r.stderr.decode("utf-8", "replace")[-800:])
        return lines

    head = run_helper([])[0]
    voices = head["voices"]
    en = sorted([v for v in voices if v[:2] in ("af", "am", "bf", "bm") and v not in KOKORO_EXCLUDE],
                key=lambda v: (GRADE_RANK.get(KOKORO_GRADES.get(v, "?"), 99), v))   # all English voices, best grade first
    nonen = sorted([v for v in voices if v[:2] not in ("af", "am", "bf", "bm") and v not in KOKORO_EXCLUDE],
                   key=lambda v: (v[:2][0] if False else KOKORO_FAM.get(v[:2], v[:2]), GRADE_RANK.get(KOKORO_GRADES.get(v, "?"), 99), v))
    chosen = en + nonen
    log(f"kokoro: {len(voices)} voices in model, selecting {len(chosen)}")
    results = load_results()
    jobs_by_voice = {}
    for voice in chosen:
        eng = voice[:2] in ("af", "am", "bf", "bm")
        entry = {"id": f"kokoro-{voice}", "engine": "kokoro", "voice": voice, "voice_name": voice,
                 "speaker": None, "language_code": KOKORO_LANG.get(voice[:2], "en-us"),
                 "language": {"en-us": "English (US)", "en-gb": "English (GB)", "es": "Spanish", "fr-fr": "French",
                              "hi": "Hindi", "it": "Italian", "ja": "Japanese", "pt-br": "Portuguese (BR)",
                              "cmn": "Chinese (Mandarin)"}.get(KOKORO_LANG.get(voice[:2], "en-us"), ""),
                 "lang": "en" if eng else KOKORO_FAM.get(voice[:2], "xx"), "quality": "v1.0 (82M), Kokoro grade " + KOKORO_GRADES.get(voice, "?"),
                 "num_speakers": 1, "source_url": KOKORO_PAGE, "size_mb": 88.0, "approx": False,
                 "license": license_text, "license_status": classify(license_text),
                 "variants": ["plain", "tuned", "polished"] if eng else ["plain", "polished"]}
        entry["lang_code_kokoro"] = KOKORO_LANG.get(voice[:2], "en-us")
        if prev_ok(results, entry["id"]) and not args.force:
            continue
        jobs = []
        for variant in entry["variants"]:
            if variant == "plain":
                speed, text = 1.0, (ORIGINAL if eng else text_for(entry["lang"])[0])
            else:
                speed, text = 0.95, (PREPARED if eng else text_for(entry["lang"])[0])
            jobs.append({"id": f"{entry['id']}-{variant}", "voice": voice, "lang": entry["lang_code_kokoro"],
                         "text": text, "speed": speed, "wav": str(WORK / "tmp" / f"{entry['id']}-{variant}.wav"),
                         "variant": variant, "polish": variant == "polished", "entry": entry["id"]})
        jobs_by_voice[entry["id"]] = (entry, jobs)
    # generate sequentially, one helper process for all jobs (model loaded once)
    all_jobs = [j for _e, js in jobs_by_voice.values() for j in js]
    out = run_helper(all_jobs) if all_jobs else []
    by_id = {o.get("id"): o for o in out}
    for eid, (entry, jobs) in jobs_by_voice.items():
        files, gen, audio = {}, 0.0, 0.0
        err = None
        for j in jobs:
            o = by_id.get(j["id"], {})
            if not o.get("ok"):
                err = o.get("error", "no result")
                break
            mp3 = WORK / "out" / "kokoro" / f"{entry['id']}-{j['variant']}.mp3"
            t0 = time.perf_counter()
            to_mp3(Path(j["wav"]), mp3, j["polish"])
            dt = time.perf_counter() - t0 + o["gen_s"]
            files[j["variant"]] = {"file": f"kokoro/{mp3.name}", "gen_s": round(dt, 2), "audio_s": round(o["audio_s"], 2)}
            gen += dt
            audio += o["audio_s"]
            Path(j["wav"]).unlink(missing_ok=True)
        entry = finish_entry(entry, files, gen, audio, status="ok" if not err else "failed", error=err)
        results[eid] = entry
        log(f"kokoro {eid}: {entry['status']} rtf={entry.get('rtf')}")
    save_results(results)
    cmd_html(args)


def prev_ok(results, eid):
    p = results.get(eid)
    return bool(p and p.get("status") == "ok")


KOKORO_FAM = {"ff": "fr", "ef": "es", "em": "es", "if": "it", "im": "it", "pf": "pt", "pm": "pt", "hf": "hi", "hm": "hi", "jf": "ja", "jm": "ja", "zf": "zh", "zm": "zh"}

KOKORO_HELPER = r'''
import json, sys, time
import soundfile as sf
from kokoro_onnx import Kokoro
jobs = json.load(open(sys.argv[1], encoding="utf-8"))
t0 = time.perf_counter()
k = Kokoro(sys.argv[2], sys.argv[3])
print(json.dumps({"load_s": time.perf_counter() - t0, "voices": sorted(k.get_voices())}), flush=True)
for j in jobs:
    t = time.perf_counter()
    try:
        samples, sr = k.create(j["text"], voice=j["voice"], speed=j["speed"], lang=j["lang"])
        sf.write(j["wav"], samples, sr)
        print(json.dumps({"id": j["id"], "ok": True, "gen_s": time.perf_counter() - t,
                          "audio_s": len(samples) / sr}), flush=True)
    except Exception as ex:
        print(json.dumps({"id": j["id"], "ok": False, "error": str(ex)[:300]}), flush=True)
'''


def cmd_html(args):
    results = load_results()
    voices = sorted(results.values(), key=lambda e: (e["engine"], e["language_code"], e["voice"], e.get("speaker") or 0))
    for e in voices:
        if e["engine"] == "piper":
            lic = read_license(WORK / "piper" / e["voice"], "MODEL_CARD")
            e["license"] = lic
            e["license_status"] = classify(lic)
        if e["lang"] == "en":
            e["text"] = {"text": ORIGINAL, "note": "original text; tuned and polished use the prepared text"}
        elif e["lang"] == "hr" or e.get("approx"):
            e["text"] = {"text": HR_TEXT, "note": "approximation, not Croatian; " + MT}
        else:
            t, note = text_for(e["lang"])
            e["text"] = {"text": t, "note": note}
    (WORK / "voices.json").write_text(json.dumps({
        "generated": date.today().isoformat(),
        "original_text": ORIGINAL, "prepared_text": PREPARED,
        "voices": voices}, ensure_ascii=False, indent=1), encoding="utf-8")
    data = {"generated": date.today().isoformat(), "original": ORIGINAL, "prepared": PREPARED,
            "notices": NOTICES, "voices": voices}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    (WORK / "index.html").write_text(HTML.replace("/*__DATA__*/null", blob), encoding="utf-8")
    log(f"wrote voices.json and index.html ({len(voices)} entries)")


NOTICES = [
    {"level": "warn", "title": "Croatian (hr): no Piper voice exists",
     "text": ("The Piper catalogue (rhasspy/piper-voices, voices.json, 193 entries) has no hr_HR voice. "
              "The entries marked 'approximation, not Croatian' are Serbian, Slovenian, Slovak and Czech voices "
              "reading a Croatian sentence. They show how close the sound is, not what a Croatian voice sounds like. "
              "eSpeak-NG 'hr' and Meta MMS-TTS are not part of this build (see report). "
              "Meta MMS-TTS (facebook/mms-tts-hrv) is CC BY-NC 4.0 (non-commercial): mentioned only, not installed.")},
    {"level": "info", "title": "Kokoro languages",
     "text": ("Kokoro-82M v1.0 supports English (US/GB), Spanish, French, Hindi, Italian, Japanese, Portuguese (BR) and "
              "Mandarin Chinese. Croatian is not among them. One voice per supported language is included.")},
    {"level": "info", "title": "Text",
     "text": ("Non-English texts are machine translations and may contain errors. Where no reliable translation was "
              "available, the English neutral sentence is used and marked 'English neutral sentence'.")},
]

HTML = r'''<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Alexandria voice test</title>
<style>
:root { --bg:#0b1320; --card:#111c2e; --line:#2a3d5c; --text:#dfeaff; --muted:#a3bbd9; --accent:#4fe3d0;
  --warn:#ffd83d; --err:#ff6b86; --ok:#4fe3d0; }
:root[data-theme="light"] { --bg:#f3f6fb; --card:#ffffff; --line:#c5d3e6; --text:#0b1320; --muted:#44597a;
  --accent:#00796b; --warn:#7a5c00; --err:#b3263f; --ok:#00796b; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --bg:#0b1320; --card:#111c2e; --line:#2a3d5c; --text:#dfeaff; --muted:#a3bbd9; --accent:#4fe3d0; --warn:#ffd83d; --err:#ff6b86; --ok:#4fe3d0; } }
body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 system-ui, sans-serif; }
h1, h2, h3 { font-family: 'Orbitron', system-ui, sans-serif; letter-spacing:.02em; }
h1 { font-size: 1.5rem; margin:0 0 .25rem; color:var(--accent); }
h2 { font-size: 1.05rem; margin:1.25rem 0 .5rem; }
h3 { font-size: .95rem; margin:0 0 .35rem; }
.wrap { max-width: 1200px; margin: 0 auto; padding: 16px; }
.head { display:flex; flex-wrap:wrap; gap:12px; align-items:flex-start; justify-content:space-between; }
.muted { color:var(--muted); font-size:.9rem; }
.panel { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; margin:12px 0; }
.texts p { margin:.3rem 0; }
.controls { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.controls label { font-size:.85rem; color:var(--muted); display:flex; gap:4px; align-items:center; }
input, select, button, textarea { font:inherit; color:var(--text); background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:6px 8px; }
input[type=search] { min-width: 180px; }
button { cursor:pointer; }
button:focus-visible, input:focus-visible, select:focus-visible, audio:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap:12px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px; display:flex; flex-direction:column; gap:6px; }
.card.failed { border-color: var(--err); }
.row { display:flex; justify-content:space-between; align-items:center; gap:8px; }
.badge { display:inline-block; font-size:.72rem; padding:1px 7px; border-radius:999px; border:1px solid var(--line); color:var(--muted); margin-right:4px; }
.lic-ok { color:var(--ok); border-color:var(--ok); }
.lic-check { color:var(--warn); border-color:var(--warn); }
.lic-restricted { color:var(--err); border-color:var(--err); }
.star { background:none; border:none; font-size:1.2rem; padding:0 4px; color:var(--muted); }
.star[aria-pressed="true"] { color:var(--warn); }
.sample { font-size:.82rem; color:var(--muted); }
.sample b { color:var(--text); font-weight:600; }
audio { width:100%; height:34px; }
.notice { border-left:4px solid var(--line); padding:8px 12px; margin:8px 0; background:var(--card); border-radius:6px; }
.notice.warn { border-left-color: var(--warn); }
.notice h3 { color:var(--warn); }
.notice.info h3 { color:var(--accent); }
.notice p { margin:.2rem 0; }
.count { font-size:.9rem; color:var(--muted); }
@media (max-width: 480px) { .wrap { padding: 16px; } .grid { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div>
      <h1>Alexandria voice test</h1>
      <div class="muted">AI voices – licence status is read from the model cards and is not legal advice.</div>
      <div class="muted" id="gen"></div>
    </div>
    <div class="controls">
      <button id="theme" type="button">Light / dark</button>
      <button id="stopall" type="button">Stop all</button>
    </div>
  </div>

  <div class="panel texts" id="texts">
    <h2>Test text</h2>
    <p><b>Original:</b> <span id="t-orig"></span></p>
    <p><b>Prepared (numbers and abbreviations spelled out):</b> <span id="t-prep"></span></p>
    <p class="muted">English voices: plain = original, tuned/polished = prepared. Other languages: a short neutral sentence in that language, marked 'machine translation, may contain errors'.</p>
  </div>

  <div id="notices"></div>

  <div class="panel">
    <div class="controls">
      <input type="search" id="q" placeholder="Search name or language" aria-label="Search">
      <label>Engine <select id="f-engine"></select></label>
      <label>Language <select id="f-lang"></select></label>
      <label>Licence <select id="f-lic"></select></label>
      <label>Sort <select id="f-sort">
        <option value="name">Name</option><option value="quality">Quality</option><option value="rtf">RTF (fastest first)</option>
      </select></label>
      <span class="count" id="count"></span>
    </div>
  </div>

  <div class="grid" id="cards"></div>

  <div class="panel" id="favs-panel">
    <h2>My favourites</h2>
    <p class="muted">Kept only in this page's memory. Copy the list below before you reload.</p>
    <textarea id="favs" rows="5" style="width:100%" readonly aria-label="Favourites list"></textarea>
    <div class="controls"><button id="favs-select" type="button">Select list</button></div>
  </div>
</div>

<script>
var DATA = /*__DATA__*/null;
var LIC_LABEL = { ok: "licence ok", check: "check", restricted: "restricted" };
var QUAL_ORDER = { high: 0, medium: 1, low: 2 };
var favs = new Set();
var state = { engine: "all", lang: "all", lic: "all", q: "", sort: "name" };

function el(tag, cls, text) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  return n;
}
function opt(sel, value, label) {
  var o = document.createElement("option");
  o.value = value; o.textContent = label; sel.appendChild(o);
}
function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }

function langLabel(v) {
  return (v.language || v.language_code || "") + " (" + (v.language_code || "") + ")";
}

function fillFilters() {
  var eng = document.getElementById("f-engine");
  opt(eng, "all", "All engines"); opt(eng, "piper", "Piper"); opt(eng, "kokoro", "Kokoro");
  var langs = {};
  DATA.voices.forEach(function (v) { langs[v.lang + "|" + langLabel(v)] = true; });
  var ls = document.getElementById("f-lang");
  opt(ls, "all", "All languages");
  Object.keys(langs).sort().forEach(function (k) {
    var parts = k.split("|");
    opt(ls, parts[0], parts[1]);
  });
  var lic = document.getElementById("f-lic");
  opt(lic, "all", "All"); opt(lic, "ok", "licence ok"); opt(lic, "check", "check"); opt(lic, "restricted", "restricted");
}

function matches(v) {
  if (state.engine !== "all" && v.engine !== state.engine) return false;
  if (state.lang !== "all" && v.lang !== state.lang) return false;
  if (state.lic !== "all" && v.license_status !== state.lic) return false;
  if (state.q) {
    var hay = (v.voice + " " + (v.voice_name || "") + " " + (v.language || "") + " " + (v.language_code || "") + " " + v.engine).toLowerCase();
    if (hay.indexOf(state.q.toLowerCase()) < 0) return false;
  }
  return true;
}

function sortFn(a, b) {
  if (state.sort === "quality") {
    var qa = QUAL_ORDER[a.quality] !== undefined ? QUAL_ORDER[a.quality] : 9;
    var qb = QUAL_ORDER[b.quality] !== undefined ? QUAL_ORDER[b.quality] : 9;
    return qa - qb || a.id.localeCompare(b.id);
  }
  if (state.sort === "rtf") {
    var ra = a.rtf == null ? 99 : a.rtf, rb = b.rtf == null ? 99 : b.rtf;
    return ra - rb || a.id.localeCompare(b.id);
  }
  return a.id.localeCompare(b.id);
}

function makeCard(v) {
  var card = el("article", "card" + (v.status === "failed" ? " failed" : ""));
  var head = el("div", "row");
  var title = el("h3", null, v.engine + " · " + v.voice_name + (v.speaker != null ? " (speaker " + v.speaker + ")" : ""));
  var star = el("button", "star", favs.has(v.id) ? "\u2605" : "\u2606");
  star.type = "button";
  star.setAttribute("aria-pressed", favs.has(v.id) ? "true" : "false");
  star.setAttribute("aria-label", "Favourite " + v.id);
  star.addEventListener("click", function () {
    if (favs.has(v.id)) favs.delete(v.id); else favs.add(v.id);
    render(); renderFavs();
  });
  head.appendChild(title); head.appendChild(star);
  card.appendChild(head);

  var badges = el("div");
  badges.appendChild(el("span", "badge", v.engine));
  badges.appendChild(el("span", "badge", langLabel(v)));
  badges.appendChild(el("span", "badge", v.quality || ""));
  if (v.approx) badges.appendChild(el("span", "badge lic-check", "approximation, not Croatian"));
  if (v.status === "failed") badges.appendChild(el("span", "badge lic-restricted", "failed"));
  var lb = el("span", "badge lic-" + v.license_status, LIC_LABEL[v.license_status] || v.license_status);
  badges.appendChild(lb);
  card.appendChild(badges);

  var meta = el("div", "muted");
  var rtfTxt = v.rtf == null ? "n/a" : v.rtf.toFixed(2);
  meta.textContent = "RTF " + rtfTxt + " · " + (v.size_mb != null ? v.size_mb + " MB model" : "");
  card.appendChild(meta);

  var lic = el("div", "sample");
  lic.appendChild(el("b", null, "License: "));
  lic.appendChild(document.createTextNode(v.license || "not found"));
  card.appendChild(lic);

  if (v.text) {
    var t = el("div", "sample");
    t.appendChild(el("b", null, "Test text: "));
    t.appendChild(document.createTextNode(v.text.text || ""));
    if (v.text.note) t.appendChild(el("div", "muted", "[" + v.text.note + "]"));
    card.appendChild(t);
  }

  if (v.status === "failed") {
    card.appendChild(el("div", "sample", "Error: " + (v.error || "unknown")));
  }
  var labels = { plain: "plain (standard settings)", tuned: "tuned (prepared text, adjusted settings)", polished: "polished (tuned + ffmpeg clean-up)" };
  Object.keys(v.files || {}).forEach(function (variant) {
    var row = el("div");
    row.appendChild(el("div", "sample", labels[variant] || variant));
    var a = document.createElement("audio");
    a.controls = true; a.preload = "none";
    a.src = "out/" + v.files[variant];
    a.setAttribute("aria-label", v.id + " " + variant);
    row.appendChild(a);
    card.appendChild(row);
  });
  return card;
}

function render() {
  var box = document.getElementById("cards");
  clear(box);
  var list = DATA.voices.filter(matches).sort(sortFn);
  list.forEach(function (v) { box.appendChild(makeCard(v)); });
  document.getElementById("count").textContent = list.length + " of " + DATA.voices.length + " voices";
}

function renderFavs() {
  var ta = document.getElementById("favs");
  ta.value = Array.from(favs).sort().join("\n");
}

function renderNotices() {
  var box = document.getElementById("notices");
  clear(box);
  DATA.notices.forEach(function (n) {
    var d = el("div", "notice " + (n.level || "info"));
    d.appendChild(el("h3", null, n.title));
    d.appendChild(el("p", null, n.text));
    box.appendChild(d);
  });
}

function bind() {
  var map = { "f-engine": "engine", "f-lang": "lang", "f-lic": "lic", "f-sort": "sort" };
  Object.keys(map).forEach(function (id) {
    document.getElementById(id).addEventListener("change", function (e) { state[map[id]] = e.target.value; render(); });
  });
  document.getElementById("q").addEventListener("input", function (e) { state.q = e.target.value; render(); });
  document.getElementById("stopall").addEventListener("click", stopAll);
  document.getElementById("theme").addEventListener("click", function () {
    var root = document.documentElement;
    root.setAttribute("data-theme", root.getAttribute("data-theme") === "light" ? "dark" : "light");
  });
  document.getElementById("favs-select").addEventListener("click", function () {
    var ta = document.getElementById("favs"); ta.focus(); ta.select();
  });
  document.addEventListener("play", function (e) {
    document.querySelectorAll("audio").forEach(function (a) { if (a !== e.target) a.pause(); });
  }, true);
}

function stopAll() {
  document.querySelectorAll("audio").forEach(function (a) { a.pause(); });
}

function init() {
  document.getElementById("gen").textContent = "Generated " + DATA.generated + " · " + DATA.voices.length + " entries";
  document.getElementById("t-orig").textContent = DATA.original;
  document.getElementById("t-prep").textContent = DATA.prepared;
  renderNotices();
  fillFilters();
  bind();
  render();
  renderFavs();
}
init();
</script>
</body>
</html>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "kokoro", "html"])
    ap.add_argument("--max-en", type=int, default=40)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.command == "build":
        cmd_build(args)
    elif args.command == "kokoro":
        cmd_kokoro(args)
    else:
        cmd_html(args)


if __name__ == "__main__":
    main()
