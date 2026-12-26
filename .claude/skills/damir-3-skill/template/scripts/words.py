# python3 scripts/words.py media/voice.mp3 [--text текст.txt] [--lang kk|ru] [--model small] > media/words.json
# Голос -> [["слово", начало, конец], ...]. С --text слова берутся из текста, а из распознавания только время
# (по-казахски распознавание путает буквы, но время даёт верное).
import argparse, difflib, json, re, subprocess
import numpy as np
from faster_whisper import WhisperModel

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("--text"); ap.add_argument("--lang", default="kk"); ap.add_argument("--model", default="small")
o = ap.parse_args()
pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", o.src, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                     capture_output=True, check=True).stdout
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
segs, _ = WhisperModel(o.model, compute_type="int8").transcribe(audio, language=o.lang, word_timestamps=True)
heard = [[w.word.strip(), float(w.start), float(w.end)] for s in segs for w in s.words]
out = heard
if o.text:
    clean = lambda s: re.sub(r"[^\w]", "", s.lower())
    true = [w for w in open(o.text, encoding="utf-8").read().split() if clean(w)]
    hc, ht = "", []
    for w, a, b in heard:
        c = clean(w)
        hc += c; ht += [a + (b - a) * i / len(c) for i in range(len(c))]
    tc, starts = "", []
    for w in true:
        starts.append(len(tc)); tc += clean(w)
    px, py = [], []
    for i, j, n in difflib.SequenceMatcher(None, tc, hc, autojunk=False).get_matching_blocks():
        for k in range(n):
            px.append(i + k); py.append(ht[j + k])
    if not px:
        raise SystemExit("Текст совсем не похож на голос — проверь файл текста")
    px.append(len(tc)); py.append(max(heard[-1][2], py[-1]))
    at = lambda i: float(np.interp(i, px, py))
    out = [[w, at(s), at(s + len(clean(w)))] for w, s in zip(true, starts)]
print("[\n" + ",\n".join(json.dumps([w, round(a, 2), round(b, 2)], ensure_ascii=False) for w, a, b in out) + "\n]")
