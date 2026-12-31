"""Auto-update LeetCode, CodeChef, Codeforces, and GitHub stats for README.md and assets/."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSETS_BADGES = os.path.join(ROOT, "assets", "badges")
ASSETS_STATS = os.path.join(ROOT, "assets", "stats")
CACHE_PATH = os.path.join(os.path.dirname(__file__), "stats_cache.json")
README_PATH = os.path.join(ROOT, "README.md")

LC_USER = "Somil_Raghu7719"
CC_USER = "somilraghu1"
CF_USER = "SomilRaghuwanshi"
GH_USER = "SomilRaghuwanshi"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"


def http_get(url: str, timeout: int = 25) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.headers.get("Content-Type", "").lower()


def http_post_json(url: str, payload: dict, timeout: int = 25) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": UA,
            "Content-Type": "application/json",
            "Referer": "https://leetcode.com",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def is_valid_svg(data: bytes) -> bool:
    head = data[:1200].decode("utf-8", errors="ignore").lower()
    if "<svg" not in head:
        return False
    bad_markers = ("something went wrong", "deployment_paused", "rate limit", "user not found", "error 503")
    full_lower = data.decode("utf-8", errors="ignore").lower()
    if any(m in full_lower for m in bad_markers):
        return False
    try:
        ET.fromstring(data)
        return True
    except ET.ParseError:
        return False


def download_svg(urls: list[str], dest_path: str) -> bool:
    for url in urls:
        try:
            data, _ = http_get(url, timeout=25)
            if is_valid_svg(data):
                with open(dest_path, "wb") as f:
                    f.write(data)
                print(f"OK {os.path.relpath(dest_path, ROOT)}")
                return True
            print(f"SKIP invalid SVG from {url}")
        except Exception as e:
            print(f"ERR {url}: {e}")
    return False


def load_cache() -> dict:
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "leetcode": {
            "total": 812,
            "easy": 270,
            "medium": 489,
            "hard": 53,
            "rating": 1874,
            "top_pct": 5.62,
            "contests": 32,
            "tier": "Knight",
            "max_streak": 98,
        },
        "codechef": {
            "rating": 1506,
            "max_rating": 1506,
            "stars": 2,
            "division": "Div 3",
            "league": "Bronze League",
            "global_rank": 24346,
            "country_rank": 23041,
            "solved": 337,
            "contests": 16,
            "history": [],
        },
        "codeforces": {
            "rating": None,
            "max_rating": None,
            "rank": None,
            "solved": 46,
            "contests": 0,
        },
    }


def fetch_leetcode(prev: dict) -> dict:
    out = dict(prev)
    query = """
    query getUserProfile($username: String!) {
      matchedUser(username: $username) {
        submitStatsGlobal {
          acSubmissionNum { difficulty count }
        }
        userCalendar {
          streak
        }
      }
      userContestRanking(username: $username) {
        attendedContestsCount
        rating
        topPercentage
        badge { name }
      }
    }
    """
    try:
        res = http_post_json("https://leetcode.com/graphql", {"query": query, "variables": {"username": LC_USER}})
        data = res.get("data") or {}
        mu = data.get("matchedUser") or {}
        ac_list = (mu.get("submitStatsGlobal") or {}).get("acSubmissionNum") or []
        counts = {item["difficulty"]: int(item["count"]) for item in ac_list if "difficulty" in item}
        if counts.get("All"):
            out["total"] = counts["All"]
            out["easy"] = counts.get("Easy", out["easy"])
            out["medium"] = counts.get("Medium", out["medium"])
            out["hard"] = counts.get("Hard", out["hard"])

        cal = mu.get("userCalendar") or {}
        if cal.get("streak"):
            out["max_streak"] = max(int(out.get("max_streak", 0)), int(cal["streak"]))

        ucr = data.get("userContestRanking") or {}
        if ucr.get("rating"):
            out["rating"] = round(float(ucr["rating"]))
        if ucr.get("topPercentage") is not None:
            out["top_pct"] = round(float(ucr["topPercentage"]), 2)
        if ucr.get("attendedContestsCount") is not None:
            out["contests"] = int(ucr["attendedContestsCount"])
        badge_name = (ucr.get("badge") or {}).get("name")
        if badge_name:
            out["tier"] = badge_name
        print(f"LC OK: {out['total']} solved, rating {out['rating']} ({out['tier']})")
    except Exception as e:
        print(f"LC API warn (using cached): {e}")

    download_svg(
        [f"https://leetcard.jacoblin.cool/{LC_USER}?theme=dark&font=Inter&ext=contest"],
        os.path.join(ASSETS_STATS, "leetcode-stats.svg"),
    )

    tier_enc = urllib.parse.quote(str(out["tier"]))
    badge_url = (
        f"https://img.shields.io/badge/LeetCode-{tier_enc}_%7C_{out['rating']}_"
        f"(Top_{out['top_pct']}%25)-FFA116?style=for-the-badge&logo=leetcode&logoColor=black"
    )
    download_svg([badge_url], os.path.join(ASSETS_BADGES, "cp-leetcode.svg"))
    return out


def fetch_codechef(prev: dict) -> dict:
    out = dict(prev)
    try:
        raw, _ = http_get(f"https://www.codechef.com/users/{CC_USER}")
        html = raw.decode("utf-8", errors="ignore")

        m_rating = re.search(r'<div class="rating-number">(\d+)', html)
        if m_rating:
            out["rating"] = int(m_rating.group(1))

        m_max = re.search(r"Highest Rating\s*(\d+)", html)
        if m_max:
            out["max_rating"] = int(m_max.group(1))

        m_div = re.search(r"\((Div\s*\d+)\)", html)
        if m_div:
            out["division"] = m_div.group(1)

        m_gr = re.search(r"<strong>(\d+)</strong>\s*</a>\s*Global Rank", html, re.S)
        if m_gr:
            out["global_rank"] = int(m_gr.group(1))

        m_cr = re.search(r"<strong>(\d+)</strong>\s*</a>\s*Country Rank", html, re.S)
        if m_cr:
            out["country_rank"] = int(m_cr.group(1))

        m_solved = re.search(r"Total Problems Solved:\s*(\d+)", html)
        if m_solved:
            out["solved"] = int(m_solved.group(1))

        m_hist = re.search(r"all_rating\s*=\s*(\[.*?\]);", html, re.S)
        if m_hist:
            hist = json.loads(m_hist.group(1))
            if hist:
                out["history"] = [
                    {"date": h["end_date"][:10], "rating": int(h["rating"])}
                    for h in hist
                    if "end_date" in h and "rating" in h
                ]
                out["contests"] = len(out["history"])

        r = out["rating"]
        out["stars"] = 7 if r >= 2500 else 6 if r >= 2200 else 5 if r >= 2000 else 4 if r >= 1800 else 3 if r >= 1600 else 2 if r >= 1400 else 1
        print(f"CC OK: {out['solved']} solved, rating {out['rating']} ({out['stars']}*), {out['contests']} contests")
    except Exception as e:
        print(f"CC scrape warn (using cached): {e}")

    render_codechef_card(out)
    badge_url = f"https://img.shields.io/badge/CodeChef-{out['rating']}_%E2%98%85-5B4638?style=for-the-badge&logo=codechef&logoColor=white"
    download_svg([badge_url], os.path.join(ASSETS_BADGES, "cp-codechef.svg"))
    return out


def render_codechef_card(cc: dict) -> None:
    history = cc.get("history") or []
    if not history:
        return

    dates = [datetime.strptime(p["date"], "%Y-%m-%d").timestamp() for p in history]
    ratings = [int(p["rating"]) for p in history]
    t_min, t_max = dates[0], max(dates[-1], dates[0] + 86400)
    r_low = max(800, (min(ratings) // 100) * 100)
    r_high = max(r_low + 400, ((max(ratings) + 49) // 50) * 50)

    gx0, gx1 = 56.0, 476.0
    gy0, gy1 = 276.0, 366.0

    coords = []
    for t, r in zip(dates, ratings):
        x = gx0 + (t - t_min) / (t_max - t_min) * (gx1 - gx0)
        y = gy1 - (r - r_low) / (r_high - r_low) * (gy1 - gy0)
        coords.append((round(x, 2), round(y, 2)))

    polyline_pts = " ".join(f"{x},{y}" for x, y in coords)
    area_pts = f"{coords[0][0]},{gy1} " + polyline_pts + f" {coords[-1][0]},{gy1}"

    step = max(100, ((r_high - r_low) // 3 // 50) * 50)
    ticks = list(range(r_low, r_high, step))
    if ticks[-1] != r_high:
        ticks.append(r_high)

    grid_lines = []
    for val in ticks:
        y = round(gy1 - (val - r_low) / (r_high - r_low) * (gy1 - gy0), 2)
        grid_lines.append(f'<text x="48" y="{y + 3.5:.2f}" text-anchor="end" class="grid-lbl">{val}</text>')
        grid_lines.append(f'<line x1="56" y1="{y}" x2="476" y2="{y}" stroke="#262626" stroke-width="1"/>')

    dots = "\n    ".join(
        f'<circle cx="{x}" cy="{y}" r="2.6" fill="#C98A5B" stroke="#101010" stroke-width="1"/>'
        for x, y in coords
    )

    start_lbl = history[0]["date"][:7].replace("-", "/")
    end_lbl = history[-1]["date"][:7].replace("-", "/")
    star_colors = {1: "#666666", 2: "#1E7E34", 3: "#3366CC", 4: "#684273", 5: "#FFBF00", 6: "#FF7F00", 7: "#D0011B"}
    pill_col = star_colors.get(int(cc["stars"]), "#1E7E34")

    svg = f"""<svg width="500" height="400" viewBox="0 0 500 400" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{CC_USER} | CodeChef Stats Card">
  <title>{CC_USER} | CodeChef Stats Card</title>
  <defs>
    <linearGradient id="ccArea" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#C98A5B" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#C98A5B" stop-opacity="0.0"/>
    </linearGradient>
  </defs>
  <style>
    * {{ font-family: 'Segoe UI', Inter, Ubuntu, sans-serif; }}
    .title {{ fill: #f0f0f0; font-size: 22px; font-weight: 700; }}
    .rank {{ fill: #dcdcdc; font-size: 16px; font-weight: 700; }}
    .sub {{ fill: #9e9e9e; font-size: 12px; font-weight: 500; }}
    .label {{ fill: #b8b8b8; font-size: 12.5px; font-weight: 500; }}
    .val {{ fill: #f0f0f0; font-size: 25px; font-weight: 700; }}
    .val-sm {{ fill: #f0f0f0; font-size: 14.5px; font-weight: 700; }}
    .pill-txt {{ fill: #ffffff; font-size: 12.5px; font-weight: 700; }}
    .grid-lbl {{ fill: #8c8c8c; font-size: 10.5px; font-weight: 500; }}
  </style>

  <rect x="0.5" y="0.5" width="499" height="399" rx="4" fill="#101010" stroke="#404040" stroke-width="1"/>

  <g transform="translate(20, 16) scale(1.18)">
    <path fill="#C98A5B" d="M11.2574.0039c-.37.0101-.7353.041-1.1003.095C9.6164.153 9.0766.4236 8.482.694c-.757.3244-1.5147.6486-2.2176.7027-1.1896.3785-1.568.919-1.8925 1.3516 0 .054-.054.1079-.054.1079-.4325.865-.4873 1.73-.325 2.5952.1621.5407.3786 1.0282.5408 1.5148.3785 1.0274.7578 2.0007.92 3.1362.1622.3244.3235.7571.4316 1.1897.2704.8651.542 1.8383 1.353 2.5952l.0057-.0028c.0175.0183.0301.0387.0482.0568.0072-.0036.0141-.0063.0213-.0099l-.0213-.5849c.6489-.9733 1.5673-1.6221 2.865-1.8925.5195-.1093 1.081-.1497 1.6625-.1278a8.7733 8.7733 0 0 1 1.7988.2357c1.4599.3785 2.595 1.1358 2.6492 1.7846.0273.3549.0398.6952.0326 1.0364-.001.064-.0046.1285-.007.193l.1362.0682c.075-.0375.1424-.107.2059-.1902.0008-.001.002-.002.0028-.0028.0018-.0023.0039-.0061.0057-.0085.0396-.0536.0747-.1236.1107-.1931.0188-.0377.0372-.0866.0554-.1292.2048-.4622.362-1.1536.538-1.9635.0541-.2703.1092-.4864.1633-.7027.4326-.9733 1.0266-1.8382 1.6213-2.6492.9733-1.3518 1.8928-2.5962 1.7846-4.0561-1.784-3.4608-4.2718-4.0017-5.5695-4.272-.2163-.0541-.3233-.0539-.4856-.108-1.3382-.2433-2.4945-.3953-3.6046-.3648zm5.0428 14.3788a9.8602 9.8602 0 0 0-.0326-.9824c-.0541-.703-1.1892-1.46-2.7032-1.8386-.588-.1336-1.1764-.2142-1.7448-.2356-.539-.0137-1.0657.0248-1.5546.1277-1.2436.2704-2.2162.9193-2.811 1.8925l.0511 1.431c.6672-.3558 1.7326-.8747 3.139-.9994.0662-.0059.1368-.0059.2044-.0099.1177-.013.2667-.044.4444-.044 1.6075 0 3.2682.5336 4.8767 1.6483.039-.2744.0611-.549.071-.8234l.044.0227c.0028-.0622.0143-.1268.0156-.1888z"/>
  </g>
  <text x="60" y="38" class="title">{CC_USER}</text>
  <rect x="206" y="19" width="54" height="22" rx="5" fill="{pill_col}"/>
  <text x="233" y="34" text-anchor="middle" class="pill-txt">{cc['stars']} ★</text>
  <text x="480" y="38" text-anchor="end" class="rank">#{cc['global_rank']:,}</text>

  <g transform="translate(30, 80)">
    <circle cx="42" cy="42" r="40" fill="none" stroke="#363636" stroke-width="6"/>
    <circle cx="42" cy="42" r="40" fill="none" stroke="#C98A5B" stroke-width="6"
            stroke-dasharray="205 252" stroke-linecap="round" transform="rotate(-90 42 42)"/>
    <text x="42" y="40" text-anchor="middle" class="val" font-size="24">{cc['solved']}</text>
    <text x="42" y="57" text-anchor="middle" class="sub" font-size="11">Solved</text>
  </g>

  <g transform="translate(158, 82)">
    <text x="0" y="12" class="label">Country Rank</text>
    <text x="305" y="12" text-anchor="end" class="val-sm">#{cc['country_rank']:,} · India</text>
    <line x1="0" y1="22" x2="305" y2="22" stroke="#363636" stroke-width="3" stroke-linecap="round"/>
    <line x1="0" y1="22" x2="215" y2="22" stroke="#5cb85c" stroke-width="3" stroke-linecap="round"/>

    <text x="0" y="48" class="label">C++ Skill Test</text>
    <text x="305" y="48" text-anchor="end" class="val-sm">93% Score</text>
    <line x1="0" y1="58" x2="305" y2="58" stroke="#363636" stroke-width="3" stroke-linecap="round"/>
    <line x1="0" y1="58" x2="284" y2="58" stroke="#C98A5B" stroke-width="3" stroke-linecap="round"/>

    <text x="0" y="84" class="label">Badges</text>
    <text x="305" y="84" text-anchor="end" class="val-sm">Silver Solver (250+) · 25d Streak</text>
    <line x1="0" y1="94" x2="305" y2="94" stroke="#363636" stroke-width="3" stroke-linecap="round"/>
    <line x1="0" y1="94" x2="245" y2="94" stroke="#f0ad4e" stroke-width="3" stroke-linecap="round"/>
  </g>

  <line x1="12" y1="200" x2="488" y2="200" stroke="#363636" stroke-width="1"/>

  <text x="20" y="220" class="label">Contest Rating</text>
  <text x="20" y="250" class="val">{cc['rating']}</text>

  <text x="160" y="220" class="label">Highest Rating</text>
  <text x="160" y="250" class="val">{cc['max_rating']}</text>

  <text x="480" y="220" text-anchor="end" class="label">{cc['division']} · {cc['league']}</text>
  <text x="480" y="250" text-anchor="end" class="val">{cc['contests']} Contests</text>

  {"".join(grid_lines)}
  <polygon points="{area_pts}" fill="url(#ccArea)"/>
  <polyline points="{polyline_pts}" fill="none" stroke="#C98A5B" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
  {dots}

  <text x="56" y="385" class="sub">{start_lbl}</text>
  <text x="476" y="385" text-anchor="end" class="sub">{end_lbl}</text>
</svg>
"""
    with open(os.path.join(ASSETS_STATS, "codechef-stats.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    print("OK assets/stats/codechef-stats.svg")


def fetch_codeforces(prev: dict) -> dict:
    out = dict(prev)
    try:
        info_raw, _ = http_get(f"https://codeforces.com/api/user.info?handles={CF_USER}")
        info = json.loads(info_raw.decode("utf-8"))["result"][0]
        out["rating"] = info.get("rating")
        out["max_rating"] = info.get("maxRating")
        rank = info.get("rank")
        out["rank"] = rank.title() if rank else None

        rating_raw, _ = http_get(f"https://codeforces.com/api/user.rating?handle={CF_USER}")
        out["contests"] = len(json.loads(rating_raw.decode("utf-8")).get("result") or [])

        status_raw, _ = http_get(f"https://codeforces.com/api/user.status?handle={CF_USER}")
        subs = json.loads(status_raw.decode("utf-8")).get("result") or []
        solved_set = {
            (s.get("problem", {}).get("contestId"), s.get("problem", {}).get("index"))
            for s in subs
            if s.get("verdict") == "OK"
        }
        out["solved"] = len(solved_set)
        print(f"CF OK: {out['solved']} solved, rating={out['rating']}, contests={out['contests']}")
    except Exception as e:
        print(f"CF API warn (using cached): {e}")

    if out.get("rating"):
        rank_lbl = urllib.parse.quote(str(out.get("rank") or "Rated"))
        cf_badge = f"https://img.shields.io/badge/Codeforces-{rank_lbl}_%7C_{out['rating']}_({out['solved']}_Solved)-1F8ACB?style=for-the-badge&logo=codeforces&logoColor=white"
    else:
        cf_badge = f"https://img.shields.io/badge/Codeforces-{CF_USER}_%7C_{out['solved']}_Solved-1F8ACB?style=for-the-badge&logo=codeforces&logoColor=white"
    download_svg([cf_badge], os.path.join(ASSETS_BADGES, "cp-codeforces.svg"))
    return out


def refresh_github_cards() -> None:
    download_svg(
        [
            f"https://github-stats-extended.vercel.app/api?username={GH_USER}&show_icons=true&theme=tokyonight&hide_border=true",
            f"https://github-readme-stats-sigma-five.vercel.app/api?username={GH_USER}&show_icons=true&theme=tokyonight&hide_border=true",
        ],
        os.path.join(ASSETS_STATS, "github-stats.svg"),
    )
    download_svg(
        [
            f"https://github-stats-extended.vercel.app/api/top-langs/?username={GH_USER}&layout=compact&theme=tokyonight&hide_border=true",
            f"https://github-readme-stats-sigma-five.vercel.app/api/top-langs/?username={GH_USER}&layout=compact&theme=tokyonight&hide_border=true",
        ],
        os.path.join(ASSETS_STATS, "github-top-langs.svg"),
    )
    download_svg(
        [f"https://streak-stats.demolab.com?user={GH_USER}&theme=tokyonight&hide_border=true"],
        os.path.join(ASSETS_STATS, "github-streak.svg"),
    )
    download_svg(
        [
            f"https://fabianocouto-activity-graph.vercel.app/graph?username={GH_USER}&theme=tokyo-night&hide_border=true&area=true",
            f"https://ghchart.rshah.org/2f81f7/{GH_USER}",
        ],
        os.path.join(ASSETS_STATS, "github-activity-graph.svg"),
    )


def update_hero_telemetry() -> None:
    try:
        raw, _ = http_get(f"https://github.com/users/{GH_USER}/contributions")
        html = raw.decode("utf-8", errors="ignore")

        m_tot = re.search(r"([\d,]+)\s+contributions?\s+in\s+the\s+last\s+year", html, re.I)
        days = {}
        for m in re.finditer(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="([^"]+)"', html):
            days[m.group(2)] = (m.group(1), 0)
        for m in re.finditer(r'for="([^"]+)"[^>]*>([^<]+)</tool-tip>', html):
            cid, tip = m.group(1), m.group(2).strip()
            if cid in days:
                d_str, _ = days[cid]
                m_cnt = re.match(r"(\d+)\s+contribution", tip)
                days[cid] = (d_str, int(m_cnt.group(1)) if m_cnt else 0)

        sorted_days = sorted(days.values(), key=lambda x: x[0])
        if not sorted_days:
            print("Hero telemetry warn: no contribution cells parsed")
            return

        total = int(m_tot.group(1).replace(",", "")) if m_tot else sum(c for _, c in sorted_days)
        active_days = sum(1 for _, c in sorted_days if c > 0)
        longest = cur = 0
        prev_date = None
        for d_str, c in sorted_days:
            dt = datetime.strptime(d_str, "%Y-%m-%d").date()
            if c > 0:
                cur = (cur + 1) if (prev_date is not None and (dt - prev_date).days == 1) else 1
                longest = max(longest, cur)
            else:
                cur = 0
            prev_date = dt

        hud_text = f"{total} CONTRIBUTIONS  ·  {active_days} DAYS IN ORBIT  ·  LONGEST BURN {longest} DAYS"
        for fname in ("singularity-hero-dark.svg", "singularity-hero-light.svg"):
            p = os.path.join(ROOT, "assets", fname)
            with open(p, "r", encoding="utf-8") as f:
                svg = f.read()
            svg = re.sub(
                r"\d+\s+CONTRIBUTIONS\s+·\s+\d+\s+DAYS IN ORBIT\s+·\s+LONGEST BURN\s+\d+\s+DAYS",
                hud_text,
                svg,
            )
            svg = re.sub(r"is made of \d+ contributions", f"is made of {total} contributions", svg)
            with open(p, "w", encoding="utf-8") as f:
                f.write(svg)
        print(f"OK hero telemetry: {hud_text}")
    except Exception as e:
        print(f"Hero telemetry warn: {e}")


def update_readme(lc: dict, cc: dict, cf: dict) -> None:
    total = int(lc["total"]) + int(cc["solved"]) + int(cf["solved"])
    with open(README_PATH, "r", encoding="utf-8") as f:
        text = f.read()

    # 1. About Me solved count
    text = re.sub(
        r"<!-- CP_ABOUT_SOLVED -->.*?<!-- /CP_ABOUT_SOLVED -->",
        f"<!-- CP_ABOUT_SOLVED -->**{total:,}+ DSA problems solved**<!-- /CP_ABOUT_SOLVED -->",
        text,
        flags=re.S,
    )

    # 2. CP Table
    cf_tier = (
        f"**{cf['rating']:,}** · **{cf['rank']}**"
        if cf.get("rating")
        else "**Unrated** *(New Account)*"
    )
    cf_notes = (
        f"{cf['contests']} contests · Active competitive programmer"
        if cf.get("contests")
        else "Active practice · Starting rated contests soon"
    )
    table_block = (
        "<!-- CP_TABLE_START -->\n"
        "| Platform | Handle | Rating / Tier | Problems Solved | Contests / Highlights |\n"
        "| :--- | :--- | :--- | :---: | :--- |\n"
        f"| **LeetCode** | [`{LC_USER}`](https://leetcode.com/u/{LC_USER}/) | **{lc['rating']:,}** · **{lc['tier']}** (Top {lc['top_pct']}%) | **{lc['total']:,}** *({lc['easy']}E · {lc['medium']}M · {lc['hard']}H)* | {lc['contests']} contests · {lc['max_streak']}-day max streak · Annual Badge 2026 |\n"
        f"| **CodeChef** | [`{CC_USER}`](https://www.codechef.com/users/{CC_USER}) | **{cc['rating']:,}** · {cc['stars']}★ ({cc['division']}) | **{cc['solved']:,}** | {cc['contests']} contests · Silver Problem Solver · 93% C++ Skill Test |\n"
        f"| **Codeforces** | [`{CF_USER}`](https://codeforces.com/profile/{CF_USER}) | {cf_tier} | **{cf['solved']:,}** | {cf_notes} |\n"
        f"| **GitHub / DSA** | [`data-Structures-Algo`](https://github.com/{GH_USER}/data-Structures-Algo) | **Striver A2Z & CP** | **{total:,}+ Total** | Structured C++ solutions across LeetCode & CP sheets |\n"
        "<!-- /CP_TABLE_END -->"
    )
    text = re.sub(
        r"<!-- CP_TABLE_START -->.*?<!-- /CP_TABLE_END -->",
        table_block,
        text,
        flags=re.S,
    )

    # 3. Achievements top bullets
    ach_block = (
        "<!-- CP_ACHIEVEMENTS_START -->\n"
        f"- 🏆 **LeetCode {lc['tier']}** (`{lc['rating']:,}` rating · **Top {lc['top_pct']}%** globally) with **{lc['total']:,}** solved problems and **2026 Annual Badge** (200-Day & 100-Day streaks)\n"
        f"- 💡 **{total:,}+ DSA & Competitive Programming problems** solved across LeetCode, CodeChef, and Codeforces\n"
        f"- ⭐ **CodeChef {cc['rating']:,} ({cc['stars']}★)** with **{cc['solved']:,}** solved problems, Silver Problem Solver, and `93%` C++ Skill Test score\n"
        "<!-- /CP_ACHIEVEMENTS_END -->"
    )
    text = re.sub(
        r"<!-- CP_ACHIEVEMENTS_START -->.*?<!-- /CP_ACHIEVEMENTS_END -->",
        ach_block,
        text,
        flags=re.S,
    )

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(text)
    print("OK README.md updated")


def main() -> None:
    cache = load_cache()
    lc = fetch_leetcode(cache["leetcode"])
    cc = fetch_codechef(cache["codechef"])
    cf = fetch_codeforces(cache["codeforces"])
    refresh_github_cards()
    update_hero_telemetry()

    new_cache = {"leetcode": lc, "codechef": cc, "codeforces": cf}
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(new_cache, f, indent=2)

    update_readme(lc, cc, cf)


if __name__ == "__main__":
    main()
