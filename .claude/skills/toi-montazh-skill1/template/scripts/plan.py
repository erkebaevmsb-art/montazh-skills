"""Авто-план той-монтажа под бит.
python3 scripts/plan.py work/beats.json work/shots.json work/plan.json [--len 60] [--tags work/tags.json]

tags.json (по желанию, его пишет Claude после просмотра листов):
  {"12": "wide", "5": "hook", "30": "ceremony", "41": "party", "50": "hero", "7": "skip", ...}
  Метки: hook, wide, perform, ceremony, party, hero, skip.
Без меток моменты раскладываются по движению: спокойные → церемония, бешеные → танцы.

Структура (как в образце, доли от длины ролика):
  hook     0–5%    — флеш-нарезка, кадр на полбита
  wide     5–12%   — общий план зала/свет, 4 бита на кадр, замедление
  perform 12–44%   — артисты, ведущий, гости, 2 бита на кадр
  ceremony 44–64%  — жених и невеста, выход, 4 бита, замедление
  party   64–93%   — танцпол, 1 бит, на громких местах полбита
  ending  93–100%  — общий план + герой до конца, затемнение
"""
import argparse
import json

import numpy as np

SECTIONS = [  # имя, конец (доля), шаг в битах, замедлять?
    ("hook", 0.05, 0.5, False),
    ("wide", 0.12, 4, True),
    ("perform", 0.44, 2, True),
    ("ceremony", 0.64, 4, True),
    ("party", 0.93, 1, False),
    ("ending", 1.00, 4, True),
]
WANT = {  # какие метки подходят разделу (по порядку предпочтения)
    "hook": ["hook", "party", "perform"],
    "wide": ["wide", "perform"],
    "perform": ["perform", "hook", "party"],
    "ceremony": ["ceremony", "wide"],
    "party": ["party", "hook", "perform"],
    "ending": ["wide", "hero", "party"],
}


def auto_tag(m):
    mo = m.get("motion_n", 0.5)
    if mo < 0.25:
        return "ceremony"
    if mo > 0.6:
        return "party"
    return "perform"


def grid(beats, dur, length):
    """Точки сетки: биты + половинки битов, от 0 до length."""
    b = np.array([x for x in beats if x < length])
    if len(b) < 2:
        step = 0.6
        b = np.arange(0, length, step)
    half = (b[:-1] + b[1:]) / 2
    return b, half


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("beats")
    ap.add_argument("shots")
    ap.add_argument("out")
    ap.add_argument("--len", type=float, default=None, help="длина ролика, с (по умолчанию — вся музыка, но не больше 75)")
    ap.add_argument("--start", type=float, default=0.0, help="с какой секунды музыки начинать")
    ap.add_argument("--tags", default=None)
    a = ap.parse_args()

    B = json.load(open(a.beats))
    S = json.load(open(a.shots))
    tags = json.load(open(a.tags)) if a.tags else {}
    length = a.len or min(B["duration"] - a.start, 75.0)
    beats = [x - a.start for x in B["beats"] if x >= a.start]
    energy = [e for x, e in zip(B["beats"], B["energy"]) if x >= a.start]
    b, half = grid(beats, B["duration"], length)
    bl = float(np.median(np.diff(b))) if len(b) > 1 else 0.6

    pools = {}
    for m in S["moments"]:
        t = tags.get(str(m["id"])) or auto_tag(m)
        if t == "skip":
            continue
        m["tag"] = t
        pools.setdefault(t, []).append(m)
    for t in pools:  # лучшие — сначала (резкость + движение для танцев)
        key = (lambda m: m["sharp_n"] + m["motion_n"]) if t in ("party", "hook") else (lambda m: m["sharp_n"])
        pools[t].sort(key=key, reverse=True)
    used = {}

    def pick(section, need_src):
        for t in WANT[section] + list(pools.keys()):
            for m in pools.get(t, []):
                k = m["id"]
                cnt = used.get(k, 0)
                ln = m["end"] - m["start"]
                if cnt == 0 and ln >= need_src * 0.98:
                    used[k] = 1
                    return m, m["start"] + max(0.0, (ln - need_src) / 2)
        # всё занято — берём повторно самый длинный кусок с другим смещением
        allm = [m for p in pools.values() for m in p]
        m = max(allm, key=lambda m: (m["end"] - m["start"]) - used.get(m["id"], 0))
        used[m["id"]] = used.get(m["id"], 0) + 1
        ln = m["end"] - m["start"]
        off = min(max(0.0, ln - need_src), 0.4 * used[m["id"]])
        return m, m["start"] + off

    shots = []
    t = 0.0
    sec_start = 0.0
    hot = float(np.percentile(energy, 85)) if energy else 1.0
    for name, end_frac, step, slow in SECTIONS:
        end_t = length * end_frac
        if name != "ending" and len(b):  # граница раздела — ровно на бит
            end_t = float(b[np.argmin(np.abs(b - end_t))])
        # точки этого раздела
        pts = sorted(set([round(x, 3) for x in b if sec_start < x <= end_t] +
                         ([round(x, 3) for x in half if sec_start < x <= end_t] if step == 0.5 else [])))
        if step >= 1:
            pts = pts[int(step) - 1::int(step)] if pts else []
        if name == "ending":  # общий план 4 бита, потом герой до конца
            pts = [p for p in pts[:1] if end_t - p >= bl * 2] + [round(end_t, 3)]
        elif not pts:
            pts.append(round(end_t, 3))
        for p in pts:
            if p - t < bl * 0.4:  # слишком короткий кусок — склеиваем
                continue
            dur = p - t
            # громкие места танцпола — двойная скорость нарезки
            if name == "party":
                bi = int(np.searchsorted(b, t))
                e = energy[bi] if bi < len(energy) else 0.5
                if e >= hot and dur > bl * 0.9:
                    shots.append(make(pick, name, dur / 2, False))
                    shots.append(make(pick, name, dur / 2, False))
                    t = p
                    continue
            shots.append(make(pick, name, dur, slow))
            t = p
        sec_start = end_t
    if shots and length - t > 0.01:  # хвост — последнему кадру
        shots[-1]["dur"] = round(shots[-1]["dur"] + length - t, 3)
    # точные границы на выходе
    acc = 0.0
    for s in shots:
        s["out_start"] = round(acc, 3)
        acc += s["dur"]
    plan = {
        "music": B["file"], "music_start": a.start, "length": round(acc, 3),
        "fps": 30, "w": 1080, "h": 1920,
        "grade": "warm",  # warm | neutral | none
        "flash_on_sections": True, "fade_out": 1.2, "grain": True,
        "shots": shots,
    }
    json.dump(plan, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(f"кадров: {len(shots)}, длина: {acc:.1f} с, темп {B['tempo']} BPM")


def make(pick, section, dur, slow):
    # замедление 50% только если исходник 50+ к/с, иначе родная скорость
    m, src = pick(section, dur)
    speed = 0.5 if (slow and m["fps"] >= 49) else 1.0
    if m["end"] - src < dur * speed:
        src = max(m["start"], m["end"] - dur * speed)
    return {"section": section, "moment": m["id"], "clip": m["clip"], "src": round(src, 3),
            "dur": round(dur, 3), "speed": speed, "x": 0.5}


if __name__ == "__main__":
    main()
