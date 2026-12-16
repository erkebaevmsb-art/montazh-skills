"""Авто-план «Той монтаж скилл 3» (кинематографичный «The Wedding Moment») под бит.
python3 scripts/plan.py work/beats.json work/shots.json work/plan.json --names "Erkebulan & Asel" [--tags work/tags.json]
    [--len 30] [--start 0] [--format auto|16:9|9:16] [--header "THE WEDDING MOMENT"]

tags.json (пишет Claude после просмотра листов): {"12": "detail", "40": "hero", "77": "story", "90": "couple", "5": "skip"}
  detail — детали крупно (цветы, букет, платье, кольца, туфли, руки, декор, макияж)
  hero   — один красивый кадр под имена (кольца, букет, пара крупно) — нужен 1, лучше 2
  bw     — кадры с движением для ч/б флеш-нарезки (руки, платье, пара идёт, кружится)
  story  — зал, декор, пара, гости, родители — основная часть (идёт по порядку съёмки)
  couple — пара крупно, нежно — для финала
  skip   — брак
Вместо tags можно дать work/lists.json: {"detail":[id,...], "hero":[id], "bw":[...], "story":[...], "couple":[...]}
— тогда кадры берутся ровно в этом порядке.

Структура (как в образце, в битах; b — длина бита):
  intro   2,1,1,1,1 бит — детали, замедление; сверху появляется шапка «THE  WEDDING  MOMENT»
  trans   2 бита — тёплая вспышка света (light leak) + уход в белое
  title   7 бит — один герой-кадр, медленный наезд, имена пишутся рукописным шрифтом
  bw      4 бита — ч/б флеш-нарезка по ~0.4 бита со шлейфом, в конце закрываются кино-полосы
  story   всё остальное — по 3 бита (2–4), медленный наезд/отъезд, вспышка света каждый 4-й кадр,
          внизу тонкая подпись «Имя | Имя»
  finale  6 бит — пара крупно по 2 бита со вспышками, затемнение в чёрное
"""
import argparse
import json

import numpy as np

STORY_PATTERN = [3, 3, 4, 3, 2, 3, 4, 3, 3, 2]


def bl_guess(beats):
    return float(np.median(np.diff(beats)))


def auto_tag(m):
    if m.get("bright", 100) < 35:
        return "skip"
    mo = m.get("motion_n", 0.5)
    if mo < 0.25:
        return "detail"
    if mo > 0.7:
        return "bw"
    return "story"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("beats")
    ap.add_argument("shots")
    ap.add_argument("out")
    ap.add_argument("--len", type=float, default=None, help="длина, с (по умолчанию вся музыка)")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--tags", default=None)
    ap.add_argument("--lists", default=None)
    ap.add_argument("--names", default="Name & Name")
    ap.add_argument("--header", default="THE WEDDING MOMENT")
    ap.add_argument("--format", default="auto", help="auto | 16:9 | 9:16")
    a = ap.parse_args()

    B = json.load(open(a.beats))
    S = json.load(open(a.shots))
    tags = json.load(open(a.tags)) if a.tags else {}
    L = json.load(open(a.lists)) if a.lists else {}
    length = a.len or (B["duration"] - a.start)
    beats = [x - a.start for x in B["beats"] if a.start <= x < a.start + length + 0.01]
    if len(beats) < 16:
        beats = list(np.arange(0, length, 0.5))
    if beats[0] < bl_guess(beats) * 0.5:
        beats[0] = 0.0  # первый бит почти в нуле — считаем его нулём
    else:
        beats = [0.0] + beats
    bl = float(np.median(np.diff(beats)))
    while beats[-1] + bl < length:  # продлеваем сетку до конца, если бит-трекер закончил раньше
        beats.append(beats[-1] + bl)
    beats = np.array(beats)

    M = {m["id"]: m for m in S["moments"]}
    pools = {}
    for m in S["moments"]:
        t = tags.get(str(m["id"])) or (None if L else auto_tag(m))
        if t is None:
            for k, v in L.items():
                if m["id"] in v:
                    t = k
        if not t or t == "skip":
            continue
        pools.setdefault(t, []).append(m)
    for t, ids in L.items():  # порядок из lists.json
        pools[t] = [M[i] for i in ids if i in M]
    if not L:
        for t in ("detail", "hero", "couple"):
            pools.get(t, []).sort(key=lambda m: -m["sharp_n"])
    used = set()
    last = [None]
    FALLBACK = {"detail": ["detail", "hero", "story", "couple"], "hero": ["hero", "detail", "couple", "story"],
                "bw": ["bw", "story", "couple", "detail"], "story": ["story", "couple", "detail", "bw"],
                "couple": ["couple", "hero", "story"]}

    def pick(kind, need, reuse=False):
        for second in (False, True):
            for t in FALLBACK[kind]:
                for m in pools.get(t, []):
                    if (reuse or m["id"] not in used) and (second or m["clip"] != last[0]) \
                            and m["end"] - m["start"] >= need * 0.95:
                        used.add(m["id"])
                        last[0] = m["clip"]
                        return m
        cand = [m for t in FALLBACK[kind] for m in pools.get(t, [])] or list(M.values())
        m = max(cand, key=lambda m: m["end"] - m["start"])
        last[0] = m["clip"]
        return m

    shots = []

    def bi(t):
        return int(np.argmin(np.abs(beats - t)))

    def add(kind, section, nbeats, slow=True, **fx):
        t0 = shots[-1]["out_end"] if shots else 0.0
        i0 = bi(t0)
        t1 = float(beats[min(i0 + nbeats, len(beats) - 1)]) if nbeats else length
        if nbeats and i0 + nbeats >= len(beats):
            t1 = length
        dur = t1 - t0
        m = pick(kind, dur * 0.5 if slow else dur)
        speed = 0.5 if (slow and m["fps"] >= 49 and m["end"] - m["start"] >= dur * 0.5) else 1.0
        ln = m["end"] - m["start"]
        src = m["start"] + max(0.0, (ln - dur * speed) / 2)
        s = {"section": section, "moment": m["id"], "clip": m["clip"], "src": round(src, 3),
             "dur": round(dur, 3), "speed": speed, "x": 0.5, "out_start": round(t0, 3), "out_end": round(t1, 3)}
        s.update(fx)
        shots.append(s)
        return s

    # intro: детали
    for k, nb in enumerate([2, 1, 1, 1, 1]):
        add("detail", "intro", nb, zoom=[1.0, 1.05] if k % 2 == 0 else [1.06, 1.0])
    # trans: вспышка света и уход в белое
    add("detail", "trans", 2, leak_in=0.6, white_out=0.25, zoom=[1.0, 1.08])
    # title: герой-кадр под имена
    add("hero", "title", 7, zoom=[1.0, 1.1], white_in=0.2)
    # bw: ч/б флеш по ~0.4 бита (сырой кусок, без замедления, со шлейфом)
    t_bw0 = shots[-1]["out_end"]
    t_bw1 = float(beats[min(bi(t_bw0) + 4, len(beats) - 1)])
    piece = bl * 0.4
    n = max(3, int(round((t_bw1 - t_bw0) / piece)))
    edges = np.linspace(t_bw0, t_bw1, n + 1)
    for k in range(n):
        d = float(edges[k + 1] - edges[k])
        m = pick("bw", d)
        ln = m["end"] - m["start"]
        src = m["start"] + (0.29 * k) % max(ln - d, 0.01)
        s = {"section": "bw", "moment": m["id"], "clip": m["clip"], "src": round(src, 3), "dur": round(d, 3),
             "speed": 1.0, "x": 0.5, "bw": True, "ghost": True, "zoom": [1.08, 1.0],
             "out_start": round(float(edges[k]), 3), "out_end": round(float(edges[k + 1]), 3)}
        if k >= n - 3:
            s["bars"] = [(k - (n - 3)) / 3, (k - (n - 3) + 1) / 3]  # кино-полосы закрываются
        shots.append(s)
    # story
    fin_beats = 6
    t_fin = float(beats[max(len(beats) - 1 - fin_beats, bi(shots[-1]["out_end"]) + 2)])
    k = 0
    first_story = True
    while True:
        t0 = shots[-1]["out_end"]
        nb = STORY_PATTERN[k % len(STORY_PATTERN)]
        if float(beats[min(bi(t0) + nb, len(beats) - 1)]) > t_fin - bl * 1.5:
            nb = max(1, bi(t_fin) - bi(t0))
            if nb <= 0:
                break
        fx = {"zoom": [1.0, 1.06] if k % 2 == 0 else [1.07, 1.0]}
        if first_story:
            fx["leak_in"] = 0.7  # тёплая вспышка после ч/б
            first_story = False
        elif k % 4 == 3:
            fx["leak_in"] = 0.45
        add("story", "story", nb, **fx)
        k += 1
        if shots[-1]["out_end"] >= t_fin - 0.05:
            break
    # finale: пара крупно, вспышки, затемнение
    for j in range(3):
        last_one = j == 2
        add("couple", "finale", 0 if last_one else 2, leak_in=0.5, zoom=[1.0, 1.06])
    for s in shots:
        s.pop("out_end", None)

    vert = sum(1 for m in S["moments"] if m["h"] > m["w"])
    fmt = a.format
    if fmt == "auto":
        fmt = "9:16" if vert * 2 > len(S["moments"]) else "16:9"
    W, H = (1080, 1920) if fmt == "9:16" else (1920, 1080)
    t_title0 = next(s["out_start"] for s in shots if s["section"] == "title")
    t_bw = next(s["out_start"] for s in shots if s["section"] == "bw")
    t_story = next(s["out_start"] for s in shots if s["section"] == "story")
    t_fin_real = next(s["out_start"] for s in shots if s["section"] == "finale")
    plan = {
        "music": B["file"], "music_start": a.start, "length": round(length, 3), "fps": 30, "w": W, "h": H,
        "grade": "film",  # film | soft | none
        "fade_out": 1.5,
        "text": {
            "names": a.names, "header": a.header,
            "header_in": 0.4, "header_out": round(t_bw - 0.1, 2),
            "names_in": round(t_title0 + 0.35, 2), "names_out": round(t_bw - 0.1, 2),
            "lower_in": round(t_story + 0.6, 2), "lower_out": round(min(t_fin_real, t_story + 16), 2),
        },
        "shots": shots,
    }
    json.dump(plan, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(f"кадров: {len(shots)}, длина: {length:.1f} с, темп {B['tempo']} BPM, формат {fmt}")


if __name__ == "__main__":
    main()
