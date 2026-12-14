#!/usr/bin/env python3
"""福建体彩 36选7 / 31选7 选号网页。

从乐彩网公开开奖读取近 300 期，按出现次数加权生成参考号码。
开奖是独立随机的，这套号码不提高中奖概率。
"""

from __future__ import annotations

import json
import statistics
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations
from math import comb
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"

GAMES = {
    "fj36x7": {
        "name": "福建体彩36选7",
        "pool": 36,
        "schedule": "每周二、四、六",
        "draw_days": (1, 3, 5),
        "zones": (12, 24, 36),
        "zone_names": ("01-12", "13-24", "25-36"),
        "source": "https://www.500.com/static/info/kaijiang/xml/fjslxq/list.xml",
        "page": "https://www.17500.cn/kj/list-fj36x7.html",
        "combos": 8347680,
    },
    "fj31x7": {
        "name": "福建体彩31选7",
        "pool": 31,
        "schedule": "每天",
        "draw_days": None,
        "zones": (10, 20, 31),
        "zone_names": ("01-10", "11-20", "21-31"),
        "source": "https://www.500.com/static/info/kaijiang/xml/fjsyxq/list.xml",
        "page": "https://www.17500.cn/kj/list-fj31x7.html",
        "combos": 2629575,
    },
}

WEEKDAY = "一二三四五六日"
CACHE_SECONDS = 600
_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()


def fetch_history(lot: str) -> str:
    req = urllib.request.Request(
        GAMES[lot]["source"],
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", "replace")


def parse_draws(xml_text: str, pool: int) -> list[dict]:
    import xml.etree.ElementTree as ET

    root = ET.fromstring(xml_text)
    rows = []
    for node in root.findall("row"):
        opencode = node.get("opencode") or ""
        issue = node.get("expect") or ""
        date = (node.get("opentime") or "")[:10]
        if "|" not in opencode or len(issue) != 7 or len(date) != 10:
            continue
        red_text, blue_text = opencode.split("|", 1)
        reds = [int(n) for n in red_text.split(",") if n]
        blue = int(blue_text.split(",")[0])
        if len(reds) != 7 or len(set(reds)) != 7:
            continue
        if any(n < 1 or n > pool for n in reds) or not (1 <= blue <= pool) or blue in reds:
            continue
        rows.append({"issue": issue, "date": date, "red": reds, "blue": blue})
        if len(rows) >= 300:
            break
    return rows


def zone_of(nums: list[int], cuts: tuple[int, ...]) -> tuple[int, ...]:
    counts = [0] * len(cuts)
    for n in nums:
        prev = 0
        for i, cut in enumerate(cuts):
            if prev < n <= cut:
                counts[i] += 1
                break
            prev = cut
    return tuple(counts)


def next_issue(last_issue: str, next_date) -> str:
    if next_date.year != int(last_issue[:4]):
        return f"{next_date.year}001"
    return str(int(last_issue) + 1)


def next_draw_date(last_date: str, draw_days: tuple[int, ...] | None):
    day = datetime.strptime(last_date, "%Y-%m-%d").date() + timedelta(days=1)
    if draw_days is None:
        return day
    while day.weekday() not in draw_days:
        day += timedelta(days=1)
    return day


def forecast(lot: str, rows: list[dict]) -> dict:
    game = GAMES[lot]
    pool = game["pool"]
    cuts = game["zones"]
    score = {n: 0 for n in range(1, pool + 1)}
    c30, c100, c300 = Counter(), Counter(), Counter()
    last_seen: dict[int, int] = {}
    bscore = {n: 0 for n in range(1, pool + 1)}
    blast: dict[int, int] = {}
    for idx, row in enumerate(rows):
        weight = 3 if idx < 30 else 2 if idx < 100 else 1
        for n in row["red"]:
            score[n] += weight
            c300[n] += 1
            if idx < 100:
                c100[n] += 1
            if idx < 30:
                c30[n] += 1
            last_seen.setdefault(n, idx)
        blue = row["blue"]
        bscore[blue] += weight
        blast.setdefault(blue, idx)

    ranked = sorted(range(1, pool + 1), key=lambda n: (-score[n], last_seen.get(n, 999), n))
    brank = sorted(range(1, pool + 1), key=lambda n: (-bscore[n], blast.get(n, 999), n))
    hot7 = set(ranked[:7])
    special = next(n for n in brank if n not in hot7)

    sample = rows[:100]
    odd_counts = [sum(n % 2 for n in row["red"]) for row in sample]
    sums = [sum(row["red"]) for row in sample]
    ordered_sums = sorted(sums)
    p25 = ordered_sums[len(ordered_sums) // 4]
    p75 = ordered_sums[(len(ordered_sums) * 3) // 4]
    target_odd = Counter(odd_counts).most_common(1)[0][0]
    zone_counts = Counter(zone_of(row["red"], cuts) for row in sample)
    target_zone = zone_counts.most_common(1)[0][0]
    repeats = [
        len(set(rows[i]["red"]) & set(rows[i + 1]["red"]))
        for i in range(min(100, len(rows) - 1))
    ]
    target_repeat = round(statistics.mean(repeats)) if repeats else 1
    latest_red = set(rows[0]["red"])

    per_zone: list[list[int]] = [[] for _ in cuts]
    for n in ranked:
        prev = 0
        for i, cut in enumerate(cuts):
            if prev < n <= cut and len(per_zone[i]) < 6:
                per_zone[i].append(n)
                break
            prev = cut
    pool_nums = [n for bucket in per_zone for n in bucket]
    best_key = None
    best_nums: list[int] = []
    for combo in combinations(pool_nums, 7):
        nums = list(combo)
        odd = sum(n % 2 for n in nums)
        total = sum(nums)
        zone = zone_of(nums, cuts)
        repeat = len(set(nums) & latest_red)
        weight = sum(score[n] for n in nums)
        sum_dist = 0 if p25 <= total <= p75 else min(abs(total - p25), abs(total - p75))
        key = (
            0 if zone == target_zone else 1,
            abs(odd - target_odd),
            sum_dist,
            abs(repeat - target_repeat),
            -weight,
            tuple(sorted(nums)),
        )
        if best_key is None or key < best_key:
            best_key = key
            best_nums = sorted(nums)

    plans = []
    for keep, drag_count, take in ((7, 0, 0), (6, 3, 1), (5, 4, 2), (4, 5, 3), (3, 6, 4)):
        dan = ranked[:keep]
        drag = ranked[keep : keep + drag_count]
        bets = 1 if keep == 7 else comb(len(drag), take)
        plans.append(
            {
                "keep": keep,
                "dan": sorted(dan),
                "drag": sorted(drag),
                "take": take,
                "bets": bets,
                "cost": bets * 2,
            }
        )

    shape_zone = zone_of(best_nums, cuts)
    ranked_rows = [
        {
            "n": n,
            "score": score[n],
            "c30": c30[n],
            "c100": c100[n],
            "c300": c300[n],
            "omit": last_seen.get(n, len(rows)),
        }
        for n in ranked[:15]
    ]
    next_day = next_draw_date(rows[0]["date"], game["draw_days"])
    return {
        "lot": lot,
        "name": game["name"],
        "pool": pool,
        "schedule": game["schedule"],
        "source": game["source"],
        "combos": game["combos"],
        "draws": len(rows),
        "latest": rows[0],
        "next": {
            "issue": next_issue(rows[0]["issue"], next_day),
            "date": next_day.isoformat(),
            "weekday": "周" + WEEKDAY[next_day.weekday()],
        },
        "plans": plans,
        "special": special,
        "shape": {
            "numbers": best_nums,
            "odd": sum(n % 2 for n in best_nums),
            "even": 7 - sum(n % 2 for n in best_nums),
            "sum": sum(best_nums),
            "zones": list(shape_zone),
            "zoneLabels": list(game["zone_names"]),
            "overlap": len(set(best_nums) & latest_red),
        },
        "shapeRule": {
            "odd": target_odd,
            "sumLow": p25,
            "sumHigh": p75,
            "zones": list(target_zone),
            "repeat": target_repeat,
        },
        "ranked": ranked_rows,
        "recent": rows[:8],
        "updated": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def build(lot: str, refresh: bool = False) -> dict:
    if lot not in GAMES:
        raise ValueError("unknown game")
    now = time.time()
    with _lock:
        cached = _cache.get(lot)
        if cached and not refresh and now - cached[0] < CACHE_SECONDS:
            return cached[1]
    html = fetch_history(lot)
    rows = parse_draws(html, GAMES[lot]["pool"])
    if len(rows) < 30:
        raise RuntimeError(f"开奖记录不足，只读到 {len(rows)} 期")
    payload = forecast(lot, rows)
    with _lock:
        _cache[lot] = (time.time(), payload)
    return payload


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {self.address_string()} {fmt % args}")

    def send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/forecast":
            qs = parse_qs(parsed.query)
            lot = (qs.get("lot") or ["fj36x7"])[0]
            refresh = (qs.get("refresh") or ["0"])[0] == "1"
            try:
                self.send_json(200, build(lot, refresh))
            except Exception as exc:  # noqa: BLE001 — return the failure to the page
                self.send_json(502, {"error": str(exc)})
            return
        if parsed.path == "/api/both":
            refresh = (parse_qs(parsed.query).get("refresh") or ["0"])[0] == "1"
            out = {}
            errors = {}
            for lot in GAMES:
                try:
                    out[lot] = build(lot, refresh)
                except Exception as exc:  # noqa: BLE001
                    errors[lot] = str(exc)
            if not out:
                self.send_json(502, {"error": "两个玩法都没有读到开奖", "errors": errors})
                return
            self.send_json(200, {"games": out, "errors": errors})
            return

        rel = "index.html" if parsed.path in ("", "/") else parsed.path.lstrip("/")
        target = (WEB / rel).resolve()
        if not str(target).startswith(str(WEB)) or not target.is_file():
            self.send_error(404)
            return
        kind = "text/html; charset=utf-8"
        if target.suffix == ".css":
            kind = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            kind = "text/javascript; charset=utf-8"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    import os

    port = int(os.environ.get("PORT", "8787"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"福建体彩选号 http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
