"""Разбор исходников той-съёмки на «моменты» (куски 1–4 с) с оценкой.
python3 scripts/shots.py media work
Пишет work/shots.json и листы кадров work/sheets/moments_NN.jpg (у каждого кадра номер момента).
Оценки: motion — сколько движения (танец, руки), sharp — резкость, bright — яркость.
"""
import json
import os
import subprocess
import sys

import cv2
import numpy as np

VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts")
SAMPLE_FPS = 4
MIN_LEN, MAX_LEN = 1.0, 4.0


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate:stream_side_data=rotation:format=duration",
         "-of", "json", path], capture_output=True, text=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    fps = float(num) / float(den or 1)
    w, h = s["width"], s["height"]
    rot = 0
    for sd in s.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    return {"fps": round(fps, 2), "w": w, "h": h, "duration": float(j["format"]["duration"])}


def sample(path, info):
    """Кадры 4 раза в секунду, маленькие, через ffmpeg (учитывает поворот)."""
    sw = 96
    sh = int(round(sw * info["h"] / info["w"] / 2) * 2)
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={SAMPLE_FPS},scale={sw}:{sh}",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (sw * sh * 3)
    return np.frombuffer(raw[: n * sw * sh * 3], np.uint8).reshape(n, sh, sw, 3)


def split_moments(frames):
    n = len(frames)
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in frames]
    if n < 2:
        return [(0, max(n, 1))], gray
    hist = [cv2.calcHist([f], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3) for f in frames]
    hist = [cv2.normalize(h, h).flatten() for h in hist]
    cuts = [0]
    for i in range(1, n):
        d = cv2.compareHist(hist[i - 1], hist[i], cv2.HISTCMP_BHATTACHARYYA)
        if d > 0.45 and (i - cuts[-1]) / SAMPLE_FPS >= MIN_LEN:
            cuts.append(i)
    cuts.append(n)
    out = []
    step = int(MAX_LEN * SAMPLE_FPS)
    for a, b in zip(cuts, cuts[1:]):
        while b - a > step:
            out.append((a, a + step))
            a += step
        if (b - a) / SAMPLE_FPS >= MIN_LEN * 0.75:
            out.append((a, b))
    return out, gray


def _load(media, clip):
    path = os.path.join(media, clip)
    info = probe(path)
    return clip, info, sample(path, info)


def main(media, work):
    os.makedirs(os.path.join(work, "sheets"), exist_ok=True)
    clips = sorted(f for f in os.listdir(media) if f.lower().endswith(VIDEO_EXT))
    moments, thumbs = [], []
    from multiprocessing import Pool
    from functools import partial
    with Pool(4) as pool:
        loaded = pool.map(partial(_load, media), clips)
    for clip, info, frames in loaded:
        if len(frames) == 0:
            continue
        parts, gray = split_moments(frames)
        for a, b in parts:
            g = gray[a:b]
            motion = float(np.mean([np.abs(g[i].astype(int) - g[i - 1]).mean() for i in range(1, len(g))])) if len(g) > 1 else 0.0
            mid = (a + b) // 2
            sharp = float(cv2.Laplacian(gray[mid], cv2.CV_64F).var())
            bright = float(gray[mid].mean())
            m = {
                "id": len(moments) + 1, "clip": clip,
                "start": round(a / SAMPLE_FPS, 2), "end": round(b / SAMPLE_FPS, 2),
                "fps": info["fps"], "w": info["w"], "h": info["h"],
                "motion": round(motion, 2), "sharp": round(sharp, 1), "bright": round(bright, 1),
            }
            moments.append(m)
            thumbs.append(frames[mid])
    # нормируем оценки 0..1
    for key in ("motion", "sharp"):
        vals = np.array([m[key] for m in moments]) if moments else np.array([1.0])
        hi = np.percentile(vals, 95) or 1.0
        for m in moments:
            m[key + "_n"] = round(min(m[key] / hi, 1.0), 2)
    with open(os.path.join(work, "shots.json"), "w") as f:
        json.dump({"clips": clips, "moments": moments}, f, ensure_ascii=False, indent=1)

    # листы: по 40 моментов, 8 в ряд, кадр 9:16 с номером
    tw, th = 120, 213
    per = 40
    for s in range(0, len(thumbs), per):
        chunk = thumbs[s:s + per]
        rows = (len(chunk) + 7) // 8
        sheet = np.zeros((rows * th, 8 * tw, 3), np.uint8)
        for i, img in enumerate(chunk):
            h, w = img.shape[:2]
            # вписать в 9:16 по центру (горизонталь кропаем)
            tgt = w / h
            if tgt > 9 / 16:
                cw = int(h * 9 / 16)
                x0 = (w - cw) // 2
                img = img[:, x0:x0 + cw]
            img = cv2.resize(img, (tw, th))
            r, c = divmod(i, 8)
            sheet[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = img
            mid = moments[s + i]["id"]
            cv2.rectangle(sheet, (c * tw, r * th), (c * tw + 44, r * th + 22), (0, 0, 0), -1)
            cv2.putText(sheet, str(mid), (c * tw + 3, r * th + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        cv2.imwrite(os.path.join(work, "sheets", f"moments_{s // per + 1:02d}.jpg"), sheet)
    print(f"клипов: {len(clips)}, моментов: {len(moments)}, листы: {work}/sheets/")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
