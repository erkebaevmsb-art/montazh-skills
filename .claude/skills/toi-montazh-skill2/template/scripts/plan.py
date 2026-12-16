"""Авто-план «Той монтаж скилл 2» под бит.
python3 scripts/plan.py work/beats.json work/shots.json work/plan.json [--len 110] [--tags work/tags.json]

tags.json (его пишет Claude после просмотра листов):
  {"12": "venue", "5": "hook", "30": "couple", "41": "party", "50": "final", "7": "skip", ...}
  Метки: hook, venue, wide, couple, perform, firstdance, fun, party, final, skip.

Структура (как в образце, доли от длины):
  hook       0–6%    флеш по полбита, стробы и вспышки; в конце — «уход в белое» и фасад ресторана
  wide       6–10%   общий зал / выход пары под искры, 4 бита, замедление
  entrance  10–32%   выход пары, портреты жениха и невесты, артисты, ведущий, родители — 2 бита
  firstdance 32–44%  первый танец в дыму, 4 бита, замедление
  fun       44–54%   конкурсы, призы, руки вверх, гости кричат — 1 бит
  party     54–93%   танцпол по 1 биту; три «взрыва» (2 бита нарезки по четверти бита)
  ending    93–100%  длинный общий план зала, уходит в ч/б и в чёрное
"""
import argparse
import json

import numpy as np

SECTIONS = [  # имя, конец (доля), шаг в битах, замедлять?
    ("hook", 0.06, 0.5, False),
    ("wide", 0.10, 4, True),
    ("entrance", 0.32, 2, True),
    ("firstdance", 0.44, 4, True),
    ("fun", 0.54, 1, False),
    ("party", 0.93, 1, False),
    ("ending", 1.00, 0, False),
]
BURSTS = [0.54, 0.69, 0.85]  # где «взрывы» (доли от длины)
WANT = {
    "hook": ["hook", "party", "fun", "perform"],
    "wide": ["wide", "couple", "venue"],
    "entrance": ["couple", "perform"],
    "firstdance": ["firstdance", "couple"],
    "fun": ["fun", "party", "hook"],
    "party": ["party", "fun", "hook"],
    "burst": ["party", "hook", "fun", "perform"],
    "ending": ["final", "wide", "party"],
}


def auto_tag(m):
    mo = m.get("motion_n", 0.5)
    if mo < 0.2:
        return "firstdance"
    if mo < 0.4:
        return "couple"
    if mo > 0.65:
        return "party"
    return "fun"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("beats")
    ap.add_argument("shots")
    ap.add_argument("out")
    ap.add_argument("--len", type=float, default=None, help="длина ролика, с (по умолчанию вся музыка, но не больше 120)")
    ap.add_argument("--start", type=float, default=0.0, help="с какой секунды музыки начинать")
    ap.add_argument("--tags", default=None)
    a = ap.parse_args()

    B = json.load(open(a.beats))
    S = json.load(open(a.shots))
    tags = json.load(open(a.tags)) if a.tags else {}
    length = a.len or min(B["duration"] - a.start, 120.0)
    beats = np.array([x - a.start for x in B["beats"] if a.start <= x < a.start + length])
    energy = [e for x, e in zip(B["beats"], B["energy"]) if a.start <= x < a.start + length]
    if len(beats) < 8:
        beats = np.arange(0, length, 0.55)
        energy = [0.5] * len(beats)
    bl = float(np.median(np.diff(beats)))
    hot = float(np.percentile(energy, 85))

    def snap(t):
        return float(beats[np.argmin(np.abs(beats - t))])

    def beat_len_at(t):
        i = int(np.clip(np.searchsorted(beats, t), 1, len(beats) - 1))
        return float(beats[i] - beats[i - 1])

    pools = {}
    for m in S["moments"]:
        t = tags.get(str(m["id"])) or auto_tag(m)
        if t == "skip":
            continue
        m["tag"] = t
        pools.setdefault(t, []).append(m)
    for t in pools:
        key = (lambda m: m["sharp_n"] + m["motion_n"]) if t in ("party", "hook", "fun") else (lambda m: m["sharp_n"])
        pools[t].sort(key=key, reverse=True)
    used = {}

    def pick(section, need_src, allow_reuse=False):
        order = WANT[section] + [t for t in pools if t not in ("venue", "final")]
        for t in order:
            for m in pools.get(t, []):
                ln = m["end"] - m["start"]
                if used.get(m["id"], 0) == 0 and ln >= need_src * 0.98:
                    used[m["id"]] = 1
                    return m, m["start"] + max(0.0, (ln - need_src) / 2)
        # всё занято (или «взрыв») — берём другой кусок уже использованного момента
        cand = [m for t in order for m in pools.get(t, [])] or [m for p in pools.values() for m in p]
        m = min(cand, key=lambda m: used.get(m["id"], 0))
        used[m["id"]] = used.get(m["id"], 0) + 1
        ln = m["end"] - m["start"]
        off = (0.37 * used[m["id"]]) % max(ln - need_src, 0.01)
        return m, m["start"] + off

    def make(section, dur, slow, **fx):
        m, src = pick(section, dur)
        speed = 0.5 if (slow and m["fps"] >= 49) else 1.0
        if m["end"] - src < dur * speed:
            src = max(m["start"], m["end"] - dur * speed)
        s = {"section": section, "moment": m["id"], "clip": m["clip"], "src": round(src, 3),
             "dur": round(dur, 3), "speed": speed, "x": 0.5}
        s.update(fx)
        return s

    shots = []
    t = 0.0
    sec_start = 0.0
    burst_at = [snap(length * f) for f in BURSTS]
    for name, end_frac, step, slow in SECTIONS:
        end_t = length if name == "ending" else snap(length * end_frac)
        if name == "party":  # финальному общему плану нужно минимум ~6.5 с (уход в ч/б + затемнение)
            end_t = min(end_t, snap(length - max(length * 0.07, 6.5)))
        if name == "ending":
            shots.append(make("ending", end_t - t, False))
            t = end_t
            break
        b_in = [x for x in beats if sec_start < x <= end_t]
        if step == 0.5:
            pts = sorted(set(b_in + [(x + y) / 2 for x, y in zip(beats[:-1], beats[1:]) if sec_start < (x + y) / 2 <= end_t]))
        else:
            pts = b_in[int(step) - 1::int(step)]
        if not pts or pts[-1] < end_t - 0.01:
            pts.append(end_t)
        n_in = 0
        for p in pts:
            if p - t < bl * 0.4:
                continue
            dur = p - t
            fx = {}
            if name == "hook":
                n_in += 1
                if n_in % 4 == 1:
                    fx["flash"] = True
                if n_in % 3 == 2:
                    fx["strobe"] = True
                if p >= end_t - bl * 0.6 and "venue" in pools:  # последний бит хука — фасад
                    if shots:
                        shots[-1]["white_out"] = True  # уход в белое перед фасадом
                    m, src = pools["venue"][0], pools["venue"][0]["start"]
                    used[m["id"]] = 1
                    shots.append({"section": "hook", "moment": m["id"], "clip": m["clip"], "src": src,
                                  "dur": round(end_t - t, 3), "speed": 1.0, "x": 0.5, "venue": True})
                    t = end_t
                    break
            if name == "party" and any(abs(t - ba) < bl * 0.3 for ba in burst_at):
                # «взрыв»: 2 бита нарезки по четверти бита, первая — со вспышкой
                q = beat_len_at(t) / 4
                end_b = min(t + q * 8, end_t)
                k = 0
                while t + q * 0.6 < end_b:
                    d = min(q, end_b - t)
                    shots.append(make("burst", d, False, **({"flash": True} if k == 0 else {})))
                    t += d
                    k += 1
                continue
            if p <= t:
                continue
            if name in ("party", "fun"):
                bi = int(np.clip(np.searchsorted(beats, t), 0, len(energy) - 1))
                if energy[bi] >= hot and n_in % 2 == 0:
                    fx["strobe"] = True
                n_in += 1
                if name == "party" and n_in % 23 == 11:
                    fx["bw"] = True  # одна ч/б вставка как в образце
            shots.append(make(name, p - t, slow, **fx))
            t = p
        sec_start = end_t
        nxt = [s for s in SECTIONS if s[1] > end_frac]
        if nxt and nxt[0][0] in ("wide", "fun", "ending") and not shots[-1].get("venue"):
            shots[-1]["white_out"] = True
    acc = 0.0
    for s in shots:
        s["out_start"] = round(acc, 3)
        acc += s["dur"]
    plan = {
        "music": B["file"], "music_start": a.start, "length": round(acc, 3),
        "fps": 30, "w": 1080, "h": 1920,
        "grade": "punch",  # punch | neutral | none
        "ending_bw": round(min(4.0, max(shots[-1]["dur"] - 1.5, 0)), 2) if shots else 0, "fade_out": 1.5,
        "shots": shots,
    }
    json.dump(plan, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(f"кадров: {len(shots)}, длина: {acc:.1f} с, темп {B['tempo']} BPM")


if __name__ == "__main__":
    main()
