"""Рендер «Той монтаж скилл 2» по плану.
python3 scripts/render.py work/plan.json media output/toi.mp4

Кадр плана: clip, src (секунда исходника), dur (длина на выходе), speed (0.5 = замедление),
x (0..1 — сдвиг кропа горизонтали в 9:16), zoom (1.06 — лёгкий наезд), section.
Эффекты кадра (true/false):
  flash     — тёплая белая вспышка-засвет в начале (0.15 с)
  strobe    — строб: кадр мигает в темноту каждые 0.1 с (как в флеше и на громком танцполе)
  white_out — кадр уходит в белое в конце (0.2 с), как проход камеры сквозь дым
  bw        — чёрно-белый кадр
Конец ролика: последние ending_bw секунд цвет уходит в ч/б, потом fade_out в чёрное.
"""
import json
import os
import subprocess
import sys
import tempfile

GRADES = {
    # «панч»: плотный контраст, сочный неон (розовый/бирюзовый свет зала), резкость, чистые чёрные
    "punch": ("curves=all='0/0 0.25/0.21 0.5/0.5 0.75/0.79 1/1',"
              "eq=contrast=1.05:saturation=1.22,"
              "unsharp=5:5:0.7:5:5:0"),
    "neutral": "eq=saturation=1.08,unsharp=5:5:0.4:5:5:0",
    "none": "",
}
FLASH = "0xFFF2DC"  # тёплый белый засвет


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-2000:])
        raise SystemExit("ffmpeg ошибка")


def main(plan_path, media, out):
    P = json.load(open(plan_path))
    fps, W, H = P["fps"], P["w"], P["h"]
    grade = GRADES.get(P.get("grade", "punch"), "")
    tmp = tempfile.mkdtemp(prefix="toi2_")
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
        vf = [
            f"setpts=(PTS-STARTPTS)/{speed}",
            f"fps={fps}",
            f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
            f"crop={W}:{H}:(iw-{W})*{x}:(ih-{H})/2",
        ]
        if s.get("zoom"):
            z = float(s["zoom"])
            vf.append(f"scale=iw*{z}:ih*{z},crop={W}:{H}")
        if grade:
            vf.append(grade)
        if s.get("bw"):
            vf.append("hue=s=0,eq=contrast=1.1")
        if s.get("strobe"):
            vf.append("eq=brightness='if(lt(mod(t+0.1,0.2),0.1),-0.45,0)':contrast=1.0:eval=frame")
        if s.get("flash"):
            vf.append(f"fade=in:st=0:d={min(0.15, d * 0.6):.3f}:color={FLASH}")
        if s.get("white_out") and d > 0.3:
            vf.append(f"fade=out:st={d - 0.2:.3f}:d=0.2:color={FLASH}")
        if i == 0:
            vf.append("fade=in:st=0:d=0.12")
        seg = os.path.join(tmp, f"s{i:04d}.mp4")
        need = d * speed + 0.3
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s['src']:.3f}", "-t", f"{need:.3f}",
             "-i", os.path.join(media, s["clip"]), "-an", "-vf", ",".join(vf),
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
        fx = " ".join(k for k in ("flash", "strobe", "white_out", "bw") if s.get(k))
        print(f"  {i + 1}/{len(P['shots'])} {s['section']:<10} {s['clip']} @{s['src']:.1f}s {nframes} кадр. {fx}", flush=True)

    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for seg in seg_list:
            f.write(f"file '{seg}'\n")
    total = round(acc * fps) / fps
    fo = P.get("fade_out", 1.5)
    bw = P.get("ending_bw", 4.0)
    post = []
    if bw:
        t0 = total - fo - bw
        post.append(f"hue=s='if(lt(t,{t0:.3f}),1,max(0,1-(t-{t0:.3f})/{bw}))'")
    post.append("vignette=angle=PI/6")
    post.append(f"fade=out:st={total - fo:.3f}:d={fo}")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-ss", str(P.get("music_start", 0)), "-i", P["music"],
         "-filter_complex",
         f"[0:v]{','.join(post)}[v];[1:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,"
         f"afade=in:d=0.05,afade=out:st={total - fo:.3f}:d={fo}[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "21",
         "-maxrate", "5M", "-bufsize", "10M",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    print(f"готово: {out} ({total:.1f} с)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
