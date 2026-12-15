"""Рендер той-монтажа по плану.
python3 scripts/render.py work/plan.json media out/toi.mp4

Каждый кадр плана: clip, src (секунда исходника), dur (длина на выходе), speed (0.5 = замедление),
x (0..1 — куда сдвинуть кадр при кропе горизонтали в 9:16), section.
"""
import json
import os
import subprocess
import sys
import tempfile

GRADES = {
    # тёплый «кино»: приподнятые чёрные, мягкий контраст, тёплые света, чуть плотнее цвет
    "warm": ("curves=r='0/0.03 0.5/0.52 1/0.98':g='0/0.03 0.5/0.5 1/0.96':b='0/0.05 0.5/0.47 1/0.92',"
             "eq=contrast=0.97:saturation=1.10:gamma=1.0,"
             "colorbalance=rs=0.02:bs=-0.03:rh=0.03:bh=-0.04"),
    "neutral": "curves=all='0/0.02 1/0.98',eq=saturation=1.05",
    "none": "",
}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-2000:])
        raise SystemExit("ffmpeg ошибка")


def main(plan_path, media, out):
    P = json.load(open(plan_path))
    fps, W, H = P["fps"], P["w"], P["h"]
    grade = GRADES.get(P.get("grade", "warm"), "")
    tmp = tempfile.mkdtemp(prefix="toi_")
    seg_list = []
    acc = 0.0
    prev_section = None
    for i, s in enumerate(P["shots"]):
        f0 = round(acc * fps)
        acc += s["dur"]
        nframes = round(acc * fps) - f0
        if nframes <= 0:
            continue
        speed = s.get("speed", 1.0)
        x = s.get("x", 0.5)
        vf = [
            f"setpts=(PTS-STARTPTS)/{speed}",
            f"fps={fps}",
            f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos",
            f"crop={W}:{H}:(iw-{W})*{x}:(ih-{H})/2",
        ]
        if s.get("zoom"):  # лёгкий наезд, например 1.06
            z = float(s["zoom"])
            vf.append(f"scale=iw*{z}:ih*{z},crop={W}:{H}")
        if grade:
            vf.append(grade)
        if P.get("flash_on_sections") and prev_section and s["section"] != prev_section and s["section"] != "ending":
            vf.append("fade=in:st=0:d=0.12:color=white")
        if i == 0:
            vf.append("fade=in:st=0:d=0.15")
        prev_section = s["section"]
        seg = os.path.join(tmp, f"s{i:04d}.mp4")
        need = nframes / fps * speed + 0.3
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s['src']:.3f}", "-t", f"{need:.3f}",
             "-i", os.path.join(media, s["clip"]), "-an", "-vf", ",".join(vf),
             "-frames:v", str(nframes), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
             "-pix_fmt", "yuv420p", seg])
        # если исходника не хватило — дотягиваем последним кадром
        got = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                              "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", seg],
                             capture_output=True, text=True).stdout.strip()
        if got.isdigit() and int(got) < nframes:
            fixed = seg.replace(".mp4", "_f.mp4")
            run(["ffmpeg", "-v", "error", "-y", "-i", seg, "-vf",
                 f"tpad=stop_mode=clone:stop={nframes - int(got)}", "-frames:v", str(nframes),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", fixed])
            seg = fixed
        seg_list.append(seg)
        print(f"  {i + 1}/{len(P['shots'])} {s['section']:<9} {s['clip']} @{s['src']:.1f}s  {nframes} кадр.", flush=True)

    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        for seg in seg_list:
            f.write(f"file '{seg}'\n")
    total = round(acc * fps) / fps
    fo = P.get("fade_out", 1.2)
    post = []
    if P.get("grain", True):
        post.append("noise=alls=3:allf=t")
    post.append("vignette=angle=PI/5")
    post.append(f"fade=out:st={total - fo:.3f}:d={fo}")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-ss", str(P.get("music_start", 0)), "-i", P["music"],
         "-filter_complex",
         f"[0:v]{','.join(post)}[v];[1:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,"
         f"afade=in:d=0.05,afade=out:st={total - fo:.3f}:d={fo}[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    print(f"готово: {out} ({total:.1f} с)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
