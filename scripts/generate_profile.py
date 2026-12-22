#!/usr/bin/env python3
"""
Generate live pixel-art SVG assets for the zhsaikot GitHub profile README.
Fetches live weather & time for Dhaka, Bangladesh (Open-Meteo) and GitHub
stats/commits/repos (GitHub GraphQL + REST API), then renders crisp SVGs.
"""

from __future__ import annotations

import hashlib
import html
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

USERNAME = os.getenv("GITHUB_USERNAME", "zhsaikot")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
README_PATH = ROOT_DIR / "README.md"

DHAKA_TZ = timezone(timedelta(hours=6))
DHAKA_LAT = 23.8103
DHAKA_LON = 90.4125

PALETTE_BY_LANG = {
    "TypeScript": ("#102a4c", "#3b82f6", "#60a5fa"),
    "HTML": ("#4c150c", "#ea580c", "#fb923c"),
    "JavaScript": ("#423b0c", "#eab308", "#fde047"),
    "PHP": ("#241d42", "#6366f1", "#a5b4fc"),
    "CSS": ("#2e1842", "#9333ea", "#c084fc"),
    "Python": ("#0f2d3c", "#0284c7", "#38bdf8"),
}
DEFAULT_PALETTE = ("#122e22", "#22c55e", "#4ade80")

LANG_COLORS = {
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "PHP": "#4F5D95",
    "Python": "#3572A5",
    "Shell": "#89e051",
    "SCSS": "#c6538c",
}


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def fetch_dhaka_weather() -> dict[str, Any]:
    """Fetch current weather code and local time for Dhaka using Open-Meteo."""
    now_dhaka = datetime.now(DHAKA_TZ)
    result = {
        "hour": now_dhaka.hour,
        "minute": now_dhaka.minute,
        "is_day": 6 <= now_dhaka.hour < 18,
        "weather_code": 0,  # Clear
        "temp_c": 28,
    }
    try:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": DHAKA_LAT,
                "longitude": DHAKA_LON,
                "current": "temperature_2m,weather_code,is_day",
                "timezone": "Asia/Dhaka",
            },
            timeout=10,
        )
        if resp.ok:
            cur = resp.json().get("current", {})
            result["weather_code"] = int(cur.get("weather_code", result["weather_code"]))
            result["is_day"] = bool(cur.get("is_day", 1 if result["is_day"] else 0))
            result["temp_c"] = round(float(cur.get("temperature_2m", result["temp_c"])))
    except Exception:
        pass
    return result


def github_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def compute_best_streak(weeks: list[dict[str, Any]]) -> int:
    best = 0
    current = 0
    for week in weeks:
        for day in week.get("contributionDays", []):
            if day.get("contributionCount", 0) > 0:
                current += 1
                if current > best:
                    best = current
            else:
                current = 0
    return best


def fetch_github_data() -> dict[str, Any]:
    """Fetch user profile, stats, top languages, recent commits, and featured repos."""
    data: dict[str, Any] = {
        "followers": 1,
        "public_repos": 35,
        "commits": 568,
        "prs": 71,
        "stars": 1,
        "best_streak": 7,
        "languages": ["TypeScript", "JavaScript", "HTML", "PHP", "CSS"],
        "recent_commits": [
            "SaveVid: Improve engine auto-fallback",
            "SaveVid: Add full PWA support, share",
            "SaveVid: Redesign SaveVid UI matching",
            "portfoliozhs: Add dedicated /services",
            "portfoliozhs: Implement global header",
            "portfoliozhs: Make Services and Tools",
        ],
        "repos": {},
    }

    headers = github_headers()

    # 1. REST: User basic info
    try:
        u_resp = requests.get(f"https://api.github.com/users/{USERNAME}", headers=headers, timeout=10)
        if u_resp.ok:
            u_json = u_resp.json()
            data["followers"] = int(u_json.get("followers", data["followers"]))
            data["public_repos"] = int(u_json.get("public_repos", data["public_repos"]))
    except Exception:
        pass

    # 2. REST: Public repos (stars, languages, featured repo metadata)
    try:
        r_resp = requests.get(
            f"https://api.github.com/users/{USERNAME}/repos",
            params={"per_page": 100, "sort": "updated"},
            headers=headers,
            timeout=10,
        )
        if r_resp.ok:
            repos_list = r_resp.json()
            total_stars = 0
            lang_counts: dict[str, int] = {}
            for repo in repos_list:
                stars = int(repo.get("stargazers_count", 0))
                total_stars += stars
                lang = repo.get("language")
                if lang:
                    lang_counts[lang] = lang_counts.get(lang, 0) + 1
                data["repos"][repo["name"]] = {
                    "description": repo.get("description") or "",
                    "stars": stars,
                    "language": lang or "",
                }
            if total_stars > 0:
                data["stars"] = total_stars
            if lang_counts:
                sorted_langs = sorted(lang_counts.items(), key=lambda x: x[1], reverse=True)
                data["languages"] = [k for k, _ in sorted_langs[:6]]
    except Exception:
        pass

    # 3. REST: Latest real commits from recently pushed repositories
    try:
        pushed_resp = requests.get(
            f"https://api.github.com/users/{USERNAME}/repos",
            params={"per_page": 8, "sort": "pushed"},
            headers=headers,
            timeout=10,
        )
        if pushed_resp.ok:
            commits_found: list[str] = []
            for repo in pushed_resp.json():
                full_name = repo.get("full_name", "")
                repo_short = repo.get("name", "")
                if not full_name:
                    continue
                c_resp = requests.get(
                    f"https://api.github.com/repos/{full_name}/commits",
                    params={"per_page": 3},
                    headers=headers,
                    timeout=10,
                )
                if not c_resp.ok:
                    continue
                for c_item in c_resp.json():
                    author_name = (c_item.get("commit", {}).get("author", {}) or {}).get("name", "")
                    msg = (c_item.get("commit", {}).get("message") or "").splitlines()[0].strip()
                    if not msg or "github-actions[bot]" in author_name or msg.startswith("chore: update pixel profile"):
                        continue
                    commits_found.append(f"{repo_short}: {msg}")
                    break
                if len(commits_found) >= 5:
                    break
            if commits_found:
                data["recent_commits"] = commits_found[:5]
    except Exception:
        pass

    # 4. GraphQL (when GITHUB_TOKEN is available) for exact commits, PRs, streak
    if GITHUB_TOKEN:
        query = """
        query($login: String!) {
          user(login: $login) {
            followers { totalCount }
            repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER) {
              totalCount
              nodes { stargazerCount }
            }
            pullRequests { totalCount }
            pinnedItems(first: 6, types: REPOSITORY) {
              nodes {
                ... on Repository {
                  name
                  description
                  url
                  stargazerCount
                  primaryLanguage {
                    name
                    color
                  }
                }
              }
            }
            contributionsCollection {
              totalCommitContributions
              restrictedContributionsCount
              contributionCalendar {
                weeks {
                  contributionDays {
                    contributionCount
                  }
                }
              }
            }
          }
        }
        """
        try:
            g_resp = requests.post(
                "https://api.github.com/graphql",
                json={"query": query, "variables": {"login": USERNAME}},
                headers=headers,
                timeout=15,
            )
            if g_resp.ok:
                g_json = g_resp.json()
                if g_json.get("errors"):
                    print("GraphQL errors:", g_json["errors"])
                user_node = (g_json.get("data") or {}).get("user")
                if user_node:
                    cc = user_node["contributionsCollection"]
                    data["commits"] = int(cc["totalCommitContributions"]) + int(
                        cc["restrictedContributionsCount"]
                    )
                    data["prs"] = int(user_node["pullRequests"]["totalCount"])
                    data["followers"] = int(user_node["followers"]["totalCount"])
                    data["public_repos"] = int(user_node["repositories"]["totalCount"])
                    data["stars"] = sum(
                        int(n["stargazerCount"]) for n in user_node["repositories"]["nodes"]
                    )
                    weeks = cc["contributionCalendar"]["weeks"]
                    streak = compute_best_streak(weeks)
                    if streak > 0:
                        data["best_streak"] = streak
                    pinned_nodes = user_node.get("pinnedItems", {}).get("nodes", [])
                    if pinned_nodes:
                        data["pinned"] = [
                            {
                                "name": p["name"],
                                "description": p.get("description") or "",
                                "url": p["url"],
                                "stars": int(p.get("stargazerCount", 0)),
                                "language": (p.get("primaryLanguage") or {}).get("name") or "Code",
                            }
                            for p in pinned_nodes
                            if p
                        ]
        except Exception:
            pass

    # 5. Fallback for pinned repos when running locally without GITHUB_TOKEN
    if not data.get("pinned"):
        try:
            p_resp = requests.get(f"https://github.com/{USERNAME}", timeout=10)
            if p_resp.ok:
                names = re.findall(
                    rf'href="/{re.escape(USERNAME)}/([^"/]+)"[^>]*>\s*<span class="repo"',
                    p_resp.text,
                )
                pinned_list = []
                for rname in names[:6]:
                    info = data["repos"].get(rname, {})
                    pinned_list.append(
                        {
                            "name": rname,
                            "description": info.get("description") or f"GitHub repository {rname}",
                            "url": f"https://github.com/{USERNAME}/{rname}",
                            "stars": info.get("stars", 0),
                            "language": info.get("language") or "Code",
                        }
                    )
                if pinned_list:
                    data["pinned"] = pinned_list
        except Exception:
            pass

    if not data.get("pinned"):
        data["pinned"] = [
            {
                "name": rname,
                "description": info.get("description") or f"GitHub repository {rname}",
                "url": f"https://github.com/{USERNAME}/{rname}",
                "stars": info.get("stars", 0),
                "language": info.get("language") or "Code",
            }
            for rname, info in list(data["repos"].items())[:4]
        ]

    return data


def render_banner_room(weather: dict[str, Any], gh: dict[str, Any]) -> str:
    """Render the 860x360 pixel-art room SVG."""
    w, h = 860, 360
    is_day = weather["is_day"]
    wcode = weather["weather_code"]
    is_rain = wcode in {51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99}
    is_cloudy = wcode in {2, 3, 45, 48} or is_rain

    # Sky palette
    if is_day:
        sky_bg = "#3b4d63" if is_cloudy else "#63a4ff"
        sky_hi = "#52667a" if is_cloudy else "#8ec5ff"
    else:
        sky_bg = "#0c1424"
        sky_hi = "#152238"

    # Wallpaper vertical stripes
    stripes = []
    for x in range(0, w, 24):
        stripes.append(f'<rect x="{x}" y="0" width="12" height="276" fill="#171d2b" />')
    stripes_svg = "\n  ".join(stripes)

    # Window celestial / weather elements
    window_fx = []
    if is_day and not is_rain:
        # Pixel sun
        window_fx.append(
            '<rect x="148" y="54" width="24" height="24" fill="#facc15" />'
            '<rect x="144" y="58" width="32" height="16" fill="#fde047" />'
            '<rect x="152" y="50" width="16" height="32" fill="#fde047" />'
        )
    elif not is_day:
        # Moon + stars
        window_fx.append(
            '<rect x="152" y="56" width="16" height="16" fill="#fef08a" />'
            '<rect x="158" y="56" width="10" height="10" fill="' + sky_bg + '" />'
            '<rect x="56" y="58" width="4" height="4" fill="#e2e8f0" />'
            '<rect x="92" y="72" width="4" height="4" fill="#cbd5e1" />'
            '<rect x="140" y="92" width="4" height="4" fill="#e2e8f0" />'
            '<rect x="64" y="132" width="4" height="4" fill="#94a3b8" />'
        )
    if is_cloudy:
        cloud_col = "#94a3b8" if is_day else "#334155"
        window_fx.append(
            f'<rect x="48" y="78" width="44" height="12" fill="{cloud_col}" />'
            f'<rect x="56" y="70" width="28" height="8" fill="{cloud_col}" />'
            f'<rect x="120" y="96" width="40" height="10" fill="{cloud_col}" />'
            f'<rect x="128" y="90" width="24" height="6" fill="{cloud_col}" />'
        )
    if is_rain:
        for rx, ry in [(54, 102), (74, 124), (104, 108), (132, 122), (162, 114), (88, 146), (146, 148)]:
            window_fx.append(f'<rect x="{rx}" y="{ry}" width="3" height="10" fill="#60a5fa" />')

    window_fx_svg = "\n  ".join(window_fx)

    # Analog clock hands (Dhaka time)
    cx, cy = 708, 56
    hr = weather["hour"] % 12
    mn = weather["minute"]
    hr_angle = math.radians((hr + mn / 60.0) * 30.0 - 90.0)
    mn_angle = math.radians(mn * 6.0 - 90.0)
    hx = round(cx + 10 * math.cos(hr_angle))
    hy = round(cy + 10 * math.sin(hr_angle))
    mx = round(cx + 15 * math.cos(mn_angle))
    my = round(cy + 15 * math.sin(mn_angle))

    # Monitor commits
    commits = gh["recent_commits"][:5]
    commit_lines = []
    cy_pos = 122
    for c in commits:
        short = c[:33] + ("…" if len(c) > 33 else "")
        commit_lines.append(
            f'<text x="342" y="{cy_pos}" fill="#93c5fd" font-family="monospace" font-size="10">{esc(short)}</text>'
        )
        cy_pos += 14
    commits_svg = "\n  ".join(commit_lines)

    # Bookshelf books colored by user's top languages
    book_colors = [LANG_COLORS.get(lang, "#39d353") for lang in gh["languages"][:6]]
    while len(book_colors) < 5:
        book_colors.append("#39d353")
    books_svg_parts = []
    bx = 636
    book_heights = [30, 26, 32, 28, 30]
    for i, col in enumerate(book_colors[:5]):
        bh = book_heights[i]
        by = 126 - bh
        books_svg_parts.append(f'<rect x="{bx}" y="{by}" width="12" height="{bh}" fill="{col}" />')
        books_svg_parts.append(f'<rect x="{bx + 2}" y="{by + 4}" width="8" height="2" fill="#0d1117" opacity="0.35" />')
        bx += 15
    books_svg = "\n  ".join(books_svg_parts)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="100%" shape-rendering="crispEdges">
  <!-- Background Wall -->
  <rect width="{w}" height="276" fill="#131824" />
  {stripes_svg}

  <!-- Wooden Floor -->
  <rect x="0" y="276" width="{w}" height="84" fill="#2b1e16" />
  <rect x="0" y="276" width="{w}" height="4" fill="#3d2b1f" />
  <rect x="0" y="302" width="{w}" height="2" fill="#211710" />
  <rect x="0" y="330" width="{w}" height="2" fill="#211710" />

  <!-- Window -->
  <rect x="34" y="34" width="180" height="148" fill="#3a281d" />
  <rect x="42" y="42" width="164" height="132" fill="{sky_bg}" />
  <rect x="42" y="42" width="164" height="44" fill="{sky_hi}" opacity="0.45" />
  {window_fx_svg}
  <!-- Window Crossbars & Sill -->
  <rect x="121" y="42" width="6" height="132" fill="#1e2430" />
  <rect x="42" y="105" width="164" height="6" fill="#1e2430" />
  <rect x="26" y="182" width="196" height="10" fill="#523828" />

  <!-- Nameplate -->
  <rect x="242" y="26" width="356" height="42" fill="#f4ecd8" />
  <rect x="242" y="26" width="356" height="3" fill="#c8bda2" />
  <rect x="242" y="65" width="356" height="3" fill="#c8bda2" />
  <text x="420" y="54" text-anchor="middle" fill="#1f1b16" font-family="monospace" font-weight="800" font-size="22" letter-spacing="3">MD. ZIAUL HASAN</text>

  <!-- Wall Clock -->
  <circle cx="{cx}" cy="{cy}" r="24" fill="#f4ecd8" />
  <circle cx="{cx}" cy="{cy}" r="24" fill="none" stroke="#3a281d" stroke-width="4" />
  <line x1="{cx}" y1="{cy}" x2="{hx}" y2="{hy}" stroke="#1f1b16" stroke-width="3" stroke-linecap="square" />
  <line x1="{cx}" y1="{cy}" x2="{mx}" y2="{my}" stroke="#1f1b16" stroke-width="2" stroke-linecap="square" />
  <rect x="{cx - 2}" y="{cy - 2}" width="4" height="4" fill="#ef4444" />

  <!-- Bookshelves -->
  <rect x="624" y="126" width="168" height="8" fill="#5c3e2b" />
  <rect x="624" y="186" width="168" height="8" fill="#5c3e2b" />
  {books_svg}

  <!-- Desk Lamp (Left) -->
  <rect x="268" y="124" width="38" height="24" fill="#d97706" />
  <rect x="284" y="148" width="6" height="58" fill="#475569" />
  <rect x="272" y="200" width="30" height="6" fill="#334155" />

  <!-- Monitor -->
  <rect x="330" y="88" width="212" height="114" fill="#334155" />
  <rect x="336" y="94" width="200" height="100" fill="#0d1117" />
  <rect x="422" y="202" width="28" height="12" fill="#475569" />
  <rect x="404" y="210" width="64" height="6" fill="#64748b" />
  <!-- Terminal Prompt & Commits -->
  <text x="342" y="108" fill="#39d353" font-family="monospace" font-weight="700" font-size="10">$ git log --oneline</text>
  {commits_svg}

  <!-- Desk -->
  <rect x="262" y="216" width="336" height="14" fill="#6d4c37" />
  <rect x="276" y="230" width="14" height="52" fill="#4f3626" />
  <rect x="570" y="230" width="14" height="52" fill="#4f3626" />

  <!-- Coffee Mug -->
  <rect x="528" y="198" width="16" height="18" fill="#e2e8f0" />
  <rect x="544" y="202" width="5" height="10" fill="#cbd5e1" />
  <rect x="532" y="188" width="3" height="6" fill="#94a3b8" opacity="0.6" />
  <rect x="538" y="184" width="3" height="8" fill="#94a3b8" opacity="0.5" />

  <!-- Office Chair -->
  <rect x="394" y="224" width="44" height="44" fill="#334155" />
  <rect x="412" y="268" width="8" height="18" fill="#1e293b" />
  <rect x="398" y="286" width="36" height="6" fill="#1e293b" />

  <!-- Plant on Floor Left -->
  <rect x="164" y="250" width="32" height="32" fill="#9a4e2a" />
  <rect x="160" y="244" width="40" height="8" fill="#b45d34" />
  <rect x="177" y="208" width="6" height="36" fill="#22c55e" />
  <rect x="156" y="216" width="22" height="10" fill="#4ade80" />
  <rect x="182" y="224" width="22" height="10" fill="#16a34a" />
  <rect x="166" y="200" width="26" height="10" fill="#4ade80" />

  <!-- Sleeping Orange Cat -->
  <rect x="652" y="264" width="48" height="18" fill="#f59e0b" />
  <rect x="692" y="256" width="16" height="18" fill="#fbbf24" />
  <rect x="694" y="252" width="4" height="4" fill="#fbbf24" />
  <rect x="702" y="252" width="4" height="4" fill="#fbbf24" />
  <rect x="634" y="274" width="20" height="6" fill="#d97706" />

  <!-- Signature -->
  <text x="844" y="348" text-anchor="end" fill="#64748b" font-family="monospace" font-size="10">zhsaikot.live</text>
</svg>'''


def render_about_card(gh: dict[str, Any]) -> str:
    """Render the > ABOUT terminal card with a custom pixel-art developer sprite."""
    # Custom 16x16 developer character sprite (glasses, hair, blazer, shirt)
    sprite_rows = [
        "....HHHHHHHH....",
        "...HHHHHHHHHH...",
        "..HHHHHHHHHHHH..",
        "..HHSSSSSSSSHH..",
        "..HSGGGGSSGGGGH.",
        "..HSGBBGSSGBBGH.",
        "..HSSSSSSSSSSSH.",
        "...SSSSSSSSSSS..",
        "....SSSSSSSSS...",
        "...BBBBWWWBBBB..",
        "..BBBBWWWWWBBBB.",
        "..BBBBBBWBBBBBB.",
        "..BBBBBBBBBBBBB.",
        "..BBBBBBBBBBBBB.",
        "..BBBBBBBBBBBBB.",
        "................",
    ]
    palette = {
        "H": "#1e1b18",  # Dark hair
        "S": "#d49a6a",  # Skin tone
        "G": "#0f172a",  # Glasses frame
        "B": "#475569",  # Blazer / Suit
        "W": "#e2e8f0",  # Shirt
    }
    px_rects = []
    ox, oy, ps = 724, 34, 6
    for r, row in enumerate(sprite_rows):
        for c, ch in enumerate(row):
            if ch in palette:
                px_rects.append(
                    f'<rect x="{ox + c * ps}" y="{oy + r * ps}" width="{ps}" height="{ps}" fill="{palette[ch]}" />'
                )
    sprite_svg = "\n  ".join(px_rects)

    meta = f"Dhaka, Bangladesh · OrangeToolz · {gh['followers']} followers · {gh['public_repos']} repositories"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 176" width="100%" shape-rendering="crispEdges">
  <rect x="1" y="1" width="858" height="174" rx="8" fill="#0d1117" stroke="#30363d" stroke-width="1.5" />
  <text x="28" y="34" fill="#39d353" font-family="monospace" font-weight="700" font-size="13">&gt; ABOUT</text>
  <text x="28" y="68" fill="#ffffff" font-family="system-ui, -apple-system, sans-serif" font-weight="800" font-size="24">MD. Ziaul Hasan</text>
  <text x="28" y="96" fill="#c9d1d9" font-family="system-ui, -apple-system, sans-serif" font-size="13.5">Senior WordPress Developer • Elementor Pro &amp; WooCommerce Architect</text>
  <text x="28" y="116" fill="#c9d1d9" font-family="system-ui, -apple-system, sans-serif" font-size="13.5">6+ Yrs Exp • 600+ Websites Delivered • Top Rated Freelancer on Upwork</text>
  <text x="28" y="148" fill="#8b949e" font-family="monospace" font-size="12">{esc(meta)}</text>

  <!-- Pixel Avatar Frame -->
  <rect x="712" y="24" width="120" height="118" fill="#581c1c" stroke="#e2e8f0" stroke-width="2" />
  {sprite_svg}
</svg>'''


def render_stats_bar(gh: dict[str, Any]) -> str:
    """Render the 4-column stats bar SVG."""
    items = [
        (str(gh["commits"]), "COMMITS", 40),
        (str(gh["prs"]), "PULL REQS", 250),
        (str(gh["stars"]), "STARS", 460),
        (f"{gh['best_streak']}D", "BEST STREAK", 660),
    ]
    cols = []
    for val, label, x in items:
        cols.append(
            f'<text x="{x}" y="44" fill="#ffffff" font-family="monospace" font-weight="800" font-size="26">{esc(val)}</text>'
            f'<text x="{x}" y="66" fill="#8b949e" font-family="monospace" font-size="11" letter-spacing="1">{esc(label)}</text>'
        )
    cols_svg = "\n  ".join(cols)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 86" width="100%">
  <rect x="1" y="1" width="858" height="84" rx="8" fill="#0d1117" stroke="#30363d" stroke-width="1.5" />
  {cols_svg}
</svg>'''


def wrap_text(text: str, max_chars: int = 40, max_lines: int = 3) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if len(cur) + len(w) + 1 <= max_chars:
            cur = f"{cur} {w}".strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
        if len(lines) == max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and len(" ".join(words)) > len(" ".join(lines)):
        lines[-1] = lines[-1][: max_chars - 1].rstrip() + "…"
    return lines


def render_project_card(repo: dict[str, Any]) -> str:
    """Render a 420x138 clickable pixel-art project card SVG."""
    name = repo["name"]
    desc = repo.get("description") or f"GitHub repository {name}"
    stars = repo.get("stars", 0)
    lang = repo.get("language") or "Code"
    bg_col, c1, c2 = PALETTE_BY_LANG.get(lang, DEFAULT_PALETTE)
    lang_col = LANG_COLORS.get(lang, "#39d353")

    # Deterministic 8x8 symmetric pixel identicon
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    grid_rects = []
    ox, oy, cell = 28, 30, 10
    for r in range(8):
        byte = digest[r]
        for c in range(4):
            bit = (byte >> c) & 1
            if bit:
                fill = c2 if (r + c) % 2 == 0 else c1
                grid_rects.append(f'<rect x="{ox + c * cell}" y="{oy + r * cell}" width="{cell}" height="{cell}" fill="{fill}" />')
                grid_rects.append(f'<rect x="{ox + (7 - c) * cell}" y="{oy + r * cell}" width="{cell}" height="{cell}" fill="{fill}" />')
    identicon = "\n  ".join(grid_rects)

    desc_lines = wrap_text(desc, max_chars=38, max_lines=3)
    desc_svg_parts = []
    dy = 52
    for line in desc_lines:
        desc_svg_parts.append(
            f'<text x="136" y="{dy}" fill="#8b949e" font-family="system-ui, -apple-system, sans-serif" font-size="11.5">{esc(line)}</text>'
        )
        dy += 15
    desc_svg = "\n  ".join(desc_svg_parts)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 138" width="100%" shape-rendering="crispEdges">
  <rect x="1" y="1" width="418" height="136" rx="8" fill="#0d1117" stroke="#30363d" stroke-width="1.5" />
  <rect x="20" y="22" width="96" height="96" rx="6" fill="{bg_col}" />
  {identicon}
  <text x="136" y="34" fill="#ffffff" font-family="monospace" font-weight="700" font-size="14">{esc(name)}</text>
  {desc_svg}
  <text x="136" y="116" fill="#39d353" font-family="monospace" font-size="12">★ {stars}</text>
  <rect x="312" y="106" width="10" height="10" rx="2" fill="{lang_col}" />
  <text x="328" y="115" fill="#c9d1d9" font-family="system-ui, -apple-system, sans-serif" font-size="11.5">{esc(lang)}</text>
</svg>'''


def sync_readme_projects(pinned: list[dict[str, Any]]) -> None:
    """Sync the 2-column pinned projects grid inside README.md."""
    if not README_PATH.exists():
        return
    content = README_PATH.read_text(encoding="utf-8")
    start_marker = "<!-- PINNED_PROJECTS_START -->"
    end_marker = "<!-- PINNED_PROJECTS_END -->"
    if start_marker not in content or end_marker not in content:
        return

    rows = []
    for i in range(0, len(pinned), 2):
        cells = []
        for j in range(2):
            if i + j < len(pinned):
                idx = i + j + 1
                repo = pinned[i + j]
                cells.append(
                    f'    <td width="50%" align="center">\n'
                    f'      <a href="{esc(repo["url"])}">\n'
                    f'        <img src="./assets/project-{idx}.svg" alt="{esc(repo["name"])}" width="430" />\n'
                    f'      </a>\n'
                    f'    </td>'
                )
            else:
                cells.append('    <td width="50%"></td>')
        rows.append("  <tr>\n" + "\n".join(cells) + "\n  </tr>")

    table_html = f"{start_marker}\n<table>\n" + "\n".join(rows) + f"\n</table>\n{end_marker}"
    new_content = re.sub(
        rf"{re.escape(start_marker)}.*?{re.escape(end_marker)}",
        table_html,
        content,
        flags=re.DOTALL,
    )
    if new_content != content:
        README_PATH.write_text(new_content, encoding="utf-8")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    weather = fetch_dhaka_weather()
    gh = fetch_github_data()

    (ASSETS_DIR / "banner-room.svg").write_text(render_banner_room(weather, gh), encoding="utf-8")
    (ASSETS_DIR / "about-card.svg").write_text(render_about_card(gh), encoding="utf-8")
    (ASSETS_DIR / "stats-bar.svg").write_text(render_stats_bar(gh), encoding="utf-8")

    pinned = gh.get("pinned", [])[:6]
    for old_proj in ASSETS_DIR.glob("project-*.svg"):
        old_proj.unlink()

    for idx, repo in enumerate(pinned, start=1):
        (ASSETS_DIR / f"project-{idx}.svg").write_text(render_project_card(repo), encoding="utf-8")

    sync_readme_projects(pinned)
    print(f"Generated {3 + len(pinned)} pixel-art SVGs in {ASSETS_DIR} (pinned: {[r['name'] for r in pinned]})")


if __name__ == "__main__":
    main()
