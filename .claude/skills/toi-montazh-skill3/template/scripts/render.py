"""Рендер «Той монтаж скилл 3» по плану.
python3 scripts/render.py work/plan.json media output/<имя>.mp4

Кадр плана: clip, src, dur, speed (0.5 — замедление), x (0..1 — сдвиг кропа), zoom [от, до] — медленный наезд/отъезд.
Эффекты кадра:
  leak_in   (сек) — тёплая вспышка света (light leak: оранжево-красные пятна + засвет) в начале кадра
  white_out (сек) — кадр уходит в белое в конце;  white_in (сек) — выходит из белого
  bw, ghost (true) — ч/б и шлейф движения (для флеш-нарезки)
  bars [от, до]   — кино-полосы сверху/снизу закрываются (доли от 0 до 1)
Текст (plan["text"]): шапка «THE WEDDING MOMENT», имена рукописным шрифтом (пишутся слева направо),
нижняя подпись «Имя | Имя».
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "fonts")
SCRIPT_FONT = os.path.join(FONTS, "GreatVibes-Regular.ttf")
SERIF_FONT = os.path.join(FONTS, "CormorantGaramond.ttf")

GRADES = {
    # «плёнка»: мягкие чуть приподнятые тени, тёплые света, чуть приглушённый цвет — как в образце
    "film": ("curves=all='0/0.035 0.25/0.245 0.5/0.5 0.75/0.765 1/0.97',"
             "eq=saturation=0.9,colorbalance=rs=0.015:bs=-0.01:rh=0.03:gh=0.01:bh=-0.035"),
    "soft": "eq=saturation=0.96",
    "none": "",
}
WHITE = "0xFFF8EE"


def run(cmd, inp=None):
    r = subprocess.run(cmd, capture_output=True, input=inp)
    if r.returncode != 0:
        sys.stderr.write(r.stderr.decode(errors="ignore")[-2000:])
        raise SystemExit("ffmpeg ошибка")


# ---------- light leak ----------
def make_leak(path, d, W, H, fps, seed):
    """Тёплая вспышка света: пятна оранжевого/красного/жёлтого плывут по кадру, в пике — мягкий засвет."""
    rng = np.random.default_rng(seed)
    lw, lh = (160, 90) if W >= H else (90, 160)
    n = max(2, int(round(d * fps)))
    yy, xx = np.mgrid[0:lh, 0:lw].astype(np.float32)
    xx /= lw
    yy /= lh
    blobs = []
    for _ in range(3):
        side = rng.choice([-1, 1])  # пятна заходят с края кадра, а не заливают всё
        blobs.append(dict(x0=0.5 + side * rng.uniform(0.45, 0.75), vx=-side * rng.uniform(0.25, 0.55),
                          y=rng.uniform(0.15, 0.85), r=rng.uniform(0.18, 0.35),
                          col=np.array([1.0, rng.uniform(0.3, 0.65), rng.uniform(0.02, 0.2)])))
    frames = np.zeros((n, lh, lw, 3), np.float32)
    for i in range(n):
        p = i / (n - 1)
        env = np.sin(np.pi * p) ** 1.5
        img = np.zeros((lh, lw, 3), np.float32)
        for b in blobs:
            cx = b["x0"] + b["vx"] * p
            g = np.exp(-(((xx - cx) * (lw / lh if W >= H else 1)) ** 2 + (yy - b["y"]) ** 2) / (b["r"] ** 2))
            img += g[..., None] * b["col"]
        img += (env ** 4) * 0.22  # лёгкий тёплый засвет в пике
        frames[i] = np.clip(img * env * 0.8, 0, 1)
    frames[-1] = 0
    raw = (frames * 255).astype(np.uint8).tobytes()
    run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{lw}x{lh}", "-r", str(fps),
         "-i", "-", "-vf", f"scale={W}:{H}:flags=bicubic,gblur=sigma=6", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "18", "-pix_fmt", "yuv444p", path], inp=raw)


# ---------- текст ----------
def text_layer(W, H):
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def shadow(img, r=8, k=0.6):
    a = img.split()[3]
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(a.filter(ImageFilter.GaussianBlur(r)).point(lambda v: int(v * k)))
    return Image.alpha_composite(sh, img)


def spaced(d, x_center, y, text, font, sp, fill):
    ws = [d.textlength(c, font=font) for c in text]
    x = x_center - (sum(ws) + sp * (len(text) - 1)) / 2
    for c, w in zip(text, ws):
        d.text((x, y), c, font=font, fill=fill)
        x += w + sp


def make_texts(T, W, H, tmp):
    u = W / 1920 if W >= H else W / 1080 * 0.82  # масштаб шрифтов
    land = W >= H
    out = {}
    # шапка: THE  WEDDING  MOMENT (крайние слова тоньше и прозрачнее, среднее — жирнее)
    hdr = text_layer(W, H)
    d = ImageDraw.Draw(hdr)
    words = T.get("header", "").split()
    fs = int(32 * u * (1 if land else 1.5))
    yh = int(H * (0.17 if land else 0.33))
    thin = ImageFont.truetype(SERIF_FONT, fs)
    thin.set_variation_by_axes([400])
    bold = ImageFont.truetype(SERIF_FONT, int(fs * 1.15))
    bold.set_variation_by_axes([700])
    if len(words) == 3:
        span = W * (0.44 if land else 0.66)
        spaced(d, W / 2 - span / 2, yh, words[0], thin, fs * 0.35, (255, 255, 255, 170))
        spaced(d, W / 2, yh - fs * 0.07, words[1], bold, fs * 0.45, (255, 255, 255, 240))
        spaced(d, W / 2 + span / 2, yh, words[2], thin, fs * 0.35, (255, 255, 255, 170))
    elif words:
        spaced(d, W / 2, yh, " ".join(words), bold, fs * 0.45, (255, 255, 255, 235))
    p = os.path.join(tmp, "header.png")
    shadow(hdr, int(7 * u), 0.75).save(p)
    out["header"] = p
    # имена: «Имя & Имя» — & крупнее и ниже, как в образце
    nm = text_layer(W, H)
    d = ImageDraw.Draw(nm)
    names = T.get("names", "")
    parts = [s.strip() for s in names.split("&")]
    fsn = int(125 * u * (1 if land else 1.9))
    f1 = ImageFont.truetype(SCRIPT_FONT, fsn)
    f2 = ImageFont.truetype(SCRIPT_FONT, int(fsn * 1.35))
    yn = yh + fs * 2.0
    if len(parts) == 2:
        w1, wa, w2 = d.textlength(parts[0], font=f1), d.textlength("&", font=f2), d.textlength(parts[1], font=f1)
        gap = fsn * 0.12
        if land:
            x = W / 2 - (w1 + wa + w2 + gap * 2) / 2
            d.text((x, yn), parts[0], font=f1, fill="white")
            d.text((x + w1 + gap, yn + fsn * 0.25), "&", font=f2, fill="white")
            d.text((x + w1 + gap + wa + gap, yn + fsn * 0.45), parts[1], font=f1, fill="white")
        else:  # вертикаль: три строки лесенкой
            d.text((W / 2 - w1 / 2 - fsn * 0.4, yn), parts[0], font=f1, fill="white")
            d.text((W / 2 - wa / 2, yn + fsn * 0.85), "&", font=f2, fill="white")
            d.text((W / 2 - w2 / 2 + fsn * 0.5, yn + fsn * 1.95), parts[1], font=f1, fill="white")
    else:
        w = d.textlength(names, font=f1)
        d.text((W / 2 - w / 2, yn), names, font=f1, fill="white")
    nm = shadow(nm, int(12 * u), 0.65)
    p = os.path.join(tmp, "names.png")
    nm.save(p)
    out["names"] = p
    # нижняя подпись: Имя | Имя
    lo = text_layer(W, H)
    d = ImageDraw.Draw(lo)
    fl = ImageFont.truetype(SERIF_FONT, int(28 * u * (1 if land else 1.9)))
    fl.set_variation_by_axes([500])
    yl = int(H * (0.88 if land else 0.86))
    if len(parts) == 2:
        sp = fl.size * 0.3
        wl = sum(d.textlength(c, font=fl) + sp for c in parts[0])
        gap = fl.size * 0.9
        spaced(d, W / 2 - gap - wl / 2, yl, parts[0], fl, sp, (255, 255, 255, 225))
        spaced(d, W / 2 + gap + sum(d.textlength(c, font=fl) + sp for c in parts[1]) / 2, yl, parts[1], fl, sp,
               (255, 255, 255, 225))
        d.line([(W / 2, yl - fl.size * 0.15), (W / 2, yl + fl.size * 1.15)], fill=(255, 255, 255, 225),
               width=max(2, int(2 * u * 1.5)))
    else:
        spaced(d, W / 2, yl, names, fl, fl.size * 0.3, (255, 255, 255, 225))
    p = os.path.join(tmp, "lower.png")
    shadow(lo, int(6 * u), 0.8).save(p)
    out["lower"] = p
    return out


def main(plan_path, media, out):
    P = json.load(open(plan_path))
    fps, W, H = P["fps"], P["w"], P["h"]
    grade = GRADES.get(P.get("grade", "film"), "")
    tmp = tempfile.mkdtemp(prefix="toi3_")
    seg_list = []
    acc = 0.0
    for i, s in enumerate(P["shots"]):
        f0 = round(acc * fps)
        acc += s["dur"]
        nframes = round(acc * fps) - f0
        if nframes <= 0:
            continue
        d = nframes / fps
        speed = s.get("speed", 1.0)
        x = s.get("x", 0.5)
        z0, z1 = s.get("zoom", [1.0, 1.0])
        vf = [f"setpts=(PTS-STARTPTS)/{speed}", f"fps={fps}"]
        if s.get("ghost"):
            vf.append("tmix=frames=4:weights='1 1 1 1'")
        vf += [f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
               f"crop={W}:{H}:(iw-{W})*{x}:(ih-{H})/2"]
        if s.get("bw"):
            vf.append("hue=s=0,eq=contrast=1.25:brightness=0.04")
        elif grade:
            vf.append(grade)
        # наезд — после покраски: размер кадра меняется покадрово, curves этого не любит
        if abs(z0 - 1) > 1e-3 or abs(z1 - 1) > 1e-3:
            vf.append(f"scale=w='trunc({W}*max(1,{z0}+({z1}-{z0})*min(t/{d:.3f},1))/2)*2':h=-2:eval=frame:flags=bicubic,"
                      f"crop={W}:{H},scale={W}:{H},setsar=1")  # свежие буферы фиксированного размера
        if s.get("white_in"):
            vf.append(f"fade=in:st=0:d={s['white_in']}:color={WHITE}")
        if s.get("white_out") and d > 0.3:
            wo = s["white_out"]
            vf.append(f"fade=out:st={d - wo:.3f}:d={wo}:color={WHITE}")
        need = d * speed + 0.3
        seg = os.path.join(tmp, f"s{i:04d}.mp4")
        inputs = ["-ss", f"{s['src']:.3f}", "-t", f"{need:.3f}", "-i", os.path.join(media, s["clip"])]
        chain = ",".join(vf)
        fc = f"[0:v]{chain}[v0]"
        last = "v0"
        k = 1
        if s.get("leak_in"):
            lp = os.path.join(tmp, f"leak{i:04d}.mp4")
            make_leak(lp, min(s["leak_in"] * 2, d), W, H, fps, seed=i)
            inputs += ["-i", lp]
            fc += (f";[{last}]format=gbrp[b{k}];[{k}:v]format=gbrp,setpts=PTS-STARTPTS[l{k}];"
                   f"[b{k}][l{k}]blend=all_mode=screen:eof_action=pass,format=yuv420p[v{k}]")
            last = f"v{k}"
            k += 1
        if s.get("bars"):
            b0, b1 = s["bars"]
            bh = int(H * (0.39 if W >= H else 0.3))
            prog = f"({b0}+({b1}-{b0})*min(t/{d:.3f},1))"
            fc += (f";color=black:s={W}x{bh}:r={fps}[bt];color=black:s={W}x{bh}:r={fps}[bb];"
                   f"[{last}][bt]overlay=x=0:y='-{bh}+{bh}*{prog}':shortest=1[o1];"
                   f"[o1][bb]overlay=x=0:y='{H}-{bh}*{prog}':shortest=1[v{k}]")
            last = f"v{k}"
            k += 1
        run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, "-map", f"[{last}]", "-an",
             "-frames:v", str(nframes), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
             "-pix_fmt", "yuv420p", seg])
        got = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                              "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", seg],
                             capture_output=True, text=True).stdout.strip()
        if got.isdigit() and int(got) < nframes:  # исходника не хватило — тянем последний кадр
            fixed = seg.replace(".mp4", "_f.mp4")
            run(["ffmpeg", "-v", "error", "-y", "-i", seg, "-vf",
                 f"tpad=stop_mode=clone:stop={nframes - int(got)}", "-frames:v", str(nframes),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", fixed])
            seg = fixed
        seg_list.append(seg)
        fx = " ".join(k for k in ("leak_in", "white_out", "white_in", "bw", "bars") if s.get(k))
        print(f"  {i + 1}/{len(P['shots'])} {s['section']:<7} {s['clip']} @{s['src']:.1f}s {nframes} кадр. {fx}",
              flush=True)

    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for seg in seg_list:
            f.write(f"file '{seg}'\n")
    total = round(acc * fps) / fps
    fo = P.get("fade_out", 2.0)
    T = P.get("text") or {}
    tx = make_texts(T, W, H, tmp) if T else {}
    ins, fc = [], ["[0:v]vignette=angle=PI/7[v0]"]
    last, k = "v0", 2

    def layer(png, t_in, t_out, fade_in=0.8, fade_out=0.6, wipe=False):
        nonlocal last, k
        dur = t_out - t_in
        if dur <= 0.3:
            return
        ins.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", png])
        f = f"[{k}:v]format=rgba,setpts=PTS-STARTPTS+{t_in:.3f}/TB"
        if wipe:  # имена «пишутся» слева направо: мягкая шторка по альфе
            f += (f",geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                  f"a='alpha(X,Y)*clip((({W}*1.25)*min((T-{t_in:.3f})/1.8,1)-X)/({W}*0.18),0,1)'")
        f += (f",fade=in:st={t_in:.3f}:d={fade_in}:alpha=1"
              f",fade=out:st={t_out - fade_out:.3f}:d={fade_out}:alpha=1[t{k}]")
        fc.append(f)
        fc.append(f"[{last}][t{k}]overlay=0:0:eof_action=pass[v{k}]")
        last = f"v{k}"
        k += 1

    if tx:
        layer(tx["header"], T["header_in"], T["header_out"], 1.0, 0.4)
        layer(tx["names"], T["names_in"], T["names_out"], 0.3, 0.4, wipe=True)
        layer(tx["lower"], T["lower_in"], T["lower_out"], 0.8, 0.8)
    fc.append(f"[{last}]fade=out:st={total - fo:.3f}:d={fo}[v]")
    fc.append(f"[1:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,afade=in:d=0.05,"
              f"afade=out:st={total - fo:.3f}:d={fo}[a]")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-ss", str(P.get("music_start", 0)), "-i", P["music"], *ins,
         "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    print(f"готово: {out} ({total:.1f} с)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
