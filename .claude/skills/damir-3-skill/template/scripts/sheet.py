# python3 scripts/sheet.py media  -> work/sheets/<файл>.jpg: кадры каждого клипа с секундами, чтобы выбрать моменты
import pathlib, subprocess, sys
out = pathlib.Path("work/sheets"); out.mkdir(parents=True, exist_ok=True)
for f in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    if f.suffix.lower() not in (".mp4", ".mov", ".m4v", ".mkv", ".webm"): continue
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vf",
        f"fps={15 / d:.5f},scale=240:426:force_original_aspect_ratio=decrease,pad=240:426:-1:-1,"
        "drawtext=text='%{pts\\:hms}':fontsize=22:fontcolor=yellow:box=1:boxcolor=black:x=4:y=4,tile=8x2",
        "-frames:v", "1", str(out / (f.name + ".jpg"))], check=True)
    print(f"{f.name}: {d:.1f} с")
