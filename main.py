import json
import math
import os
import sys

LIMIT = 25000
TARGET = 100000
HORIZON = 30


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def median(xs):
    if not xs:
        return 0.0
    ys = sorted(xs)
    n = len(ys)
    mid = n // 2
    if n % 2:
        return ys[mid]
    return (ys[mid - 1] + ys[mid]) / 2.0


def clip(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def log_slope(xs):
    # Least-squares slope of log(x + 10) against day index.
    n = len(xs)
    if n < 2:
        return 0.0
    ys = [math.log(v + 10.0) for v in xs]
    mx = (n - 1) / 2.0
    my = mean(ys)
    den = sum((i - mx) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return sum((i - mx) * (ys[i] - my) for i in range(n)) / den


def series_of(game):
    d = game.get("daily_visits") or []
    d = [max(0, int(v)) for v in d]
    age = int(game.get("days_since_release") or len(d) or 1)
    if 0 < age < len(d):
        d = d[-age:]
    return d


def features(game):
    d = series_of(game)
    if not d:
        return None
    n = len(d)
    last3 = d[-3:]
    last4 = d[-4:]
    weights = list(range(1, len(last4) + 1))
    level = sum(v * w for v, w in zip(last4, weights)) / sum(weights)
    # Cap the level near the recent median so one huge day cannot set it.
    level = min(level, 1.8 * median(last4) + 20.0)
    recent = mean(last3)
    mid = mean(d[-7:-3]) if n >= 7 else mean(d[:-3]) if n > 3 else mean(d)
    first = mean(d[: max(1, n - 7)]) if n > 7 else mean(d[: max(1, n // 2)])
    tail = d[-10:]
    slope = log_slope(tail)
    slope_recent = log_slope(d[-5:])
    slope_prev = log_slope(d[-10:-5]) if n >= 10 else slope
    accel = slope_recent - slope_prev
    last7 = d[-7:]
    total7 = sum(last7)
    spike_share = (max(last7) / total7) if total7 > 0 else 0.0
    last2 = mean(d[-2:])
    peak = max(last7) if last7 else 0
    fade = (last2 / peak) if peak > 0 else 0.0
    sustained = (recent + 10.0) / (mid + 10.0)
    growth = math.exp(clip(slope, -0.25, 0.35)) - 1.0
    return {
        "level": level,
        "recent": recent,
        "mid": mid,
        "first": first,
        "slope": slope,
        "accel": accel,
        "spike_share": spike_share,
        "fade": fade,
        "sustained": sustained,
        "growth": growth,
        "d": d,
    }


def platform_drift(games):
    vals = []
    for g in games:
        d = series_of(g)
        if len(d) >= 14:
            vals.append(math.log((sum(d[-7:]) + 10.0) / (sum(d[:7]) + 10.0)))
        elif len(d) >= 4:
            h = len(d) // 2
            vals.append(math.log((sum(d[h:]) + 10.0) / (sum(d[:h]) + 10.0)))
    return median(vals)


def project(game, f, fav_med, sess_med):
    visits = int(game.get("visits") or 0)
    fav_rate = (float(game.get("favorites") or 0) / visits) if visits > 0 else 0.0
    sess = float(game.get("avg_session_min") or 0.0)
    q = 1.0
    if fav_med > 0 and fav_rate > 0:
        q *= clip((fav_rate / fav_med) ** 0.18, 0.82, 1.22)
    if sess_med > 0 and sess > 0:
        q *= clip((sess / sess_med) ** 0.12, 0.88, 1.15)
    q = clip(q, 0.75, 1.3)
    persistence = clip(0.5 + 0.42 * q, 0.55, 1.0)
    g = clip(f["growth"] * persistence, -0.12, 0.20)
    # Sum of a geometric daily series over the next 30 days.
    if abs(g) < 1e-9:
        nxt = f["level"] * HORIZON
    else:
        nxt = f["level"] * (1.0 + g) * ((1.0 + g) ** HORIZON - 1.0) / g
    # A one-day spike or a fade after the peak should not project like growth.
    if f["spike_share"] > 0.45:
        nxt *= 0.55
    if f["fade"] < 0.55:
        nxt *= 0.6
    return visits + nxt, q


def rank_games(data):
    games = data.get("games") or []
    eligible = []
    for g in games:
        try:
            visits = int(g.get("visits") or 0)
        except Exception:
            continue
        if visits < LIMIT and isinstance(g.get("id"), str):
            eligible.append(g)
    if not eligible:
        return []
    fav_rates = []
    sessions = []
    for g in eligible:
        v = int(g.get("visits") or 0)
        if v > 0:
            fav_rates.append(float(g.get("favorites") or 0) / v)
        sessions.append(float(g.get("avg_session_min") or 0.0))
    fav_med = median(fav_rates)
    sess_med = median(sessions)
    drift = platform_drift(games)
    if drift > 0.25:
        min_ratio, max_picks = 0.85, 10
    elif drift > -0.05:
        min_ratio, max_picks = 0.95, 8
    elif drift > -0.35:
        min_ratio, max_picks = 1.05, 4
    else:
        min_ratio, max_picks = 1.2, 3
    scored = []
    for g in eligible:
        f = features(g)
        if f is None or f["level"] < 80:
            continue
        total, q = project(g, f, fav_med, sess_med)
        ratio = total / TARGET
        if ratio < min_ratio:
            continue
        if f["sustained"] < 0.95 and f["slope"] < 0.02:
            continue
        if f["spike_share"] > 0.4 and f["fade"] < 0.75:
            continue
        score = math.log(ratio) + 0.35 * clip(f["accel"], -0.2, 0.2) + 0.12 * math.log(max(f["sustained"], 0.2)) + 0.05 * (q - 1.0)
        scored.append((-score, g["id"]))
    scored.sort()
    return [gid for _, gid in scored[:max_picks]]


def read_snapshot(path):
    with open(path, "rb") as fh:
        return json.loads(fh.read().decode("utf-8-sig"))


def write_answer(path, ranked):
    text = json.dumps({"ranked": ranked}, separators=(",", ":")) + "\n"
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def main(argv):
    if len(argv) >= 3:
        write_answer(argv[2], rank_games(read_snapshot(argv[1])))
        return 0
    if os.path.exists("input.json"):
        write_answer("output.json", rank_games(read_snapshot("input.json")))
        return 0
    in_dir = "/input"
    if os.path.isdir(in_dir):
        names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
        if names:
            for name in names:
                ranked = rank_games(read_snapshot(os.path.join(in_dir, name)))
                write_answer(os.path.join("/output", name[:-3] + ".out"), ranked)
            return 0
    write_answer("output.json", [])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
