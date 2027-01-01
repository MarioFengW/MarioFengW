"""Draw the GitHub activity of the profile README in the style of mariofengw.github.io.

A workflow runs it every day. Only the Python standard library is needed. The rest of the
artwork is drawn by build_art.mjs, by hand, from the website's own code.

Usage:
  GITHUB_TOKEN=... python scripts/generate_activity.py --login MarioFengW
  python scripts/generate_activity.py --input path/to/gh_stats.json
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS_DIR = ROOT / "assets"

# The tokens of the website's global.css; `levels` goes from a quiet day to a busy one.
THEMES: dict[str, dict] = {
    "dark": {
        "bg": "#000000", "ink": "#d6d3cc", "dim": "#aeaca6", "faint": "#8f8e89",
        "blue": "#8094ae", "amber": "#dcae66", "green": "#a9cc93", "cream": "#e6cfae",
        "levels": ["#1c1c1b", "#35404e", "#566579", "#8094ae", "#d5dff0"],
        "glyphs": ["#6b6a64", "#a3b6d0", "#d5dff0", "#0b0f14", "#1f2a3a"],
    },
    "light": {
        "bg": "#f4f2ec", "ink": "#15171a", "dim": "#4a5059", "faint": "#5f656e",
        "blue": "#465c7a", "amber": "#80540f", "green": "#35682d", "cream": "#6c5230",
        "levels": ["#e1ddd2", "#bcc5cf", "#8d9db1", "#5d7391", "#2b3c56"],
        "glyphs": ["#8f8c83", "#37507f", "#15171a", "#ffffff", "#f4f2ec"],
    },
}


def fetch_komarev_count(login: str, fallback: int | None = None) -> int:
    """Fetch current profile view count from komarev.com, falling back safely."""
    url = f"https://komarev.com/ghpvc/?username={login}&style=flat-square"
    req = urllib.request.Request(url, headers={"User-Agent": "MarioFengW-Profile-SVG-Generator"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            svg = resp.read().decode("utf-8", errors="replace")
        # komarev SVG contains <text ...>907</text> (repeated twice for shadow/fg)
        nums = re.findall(r">(\d[\d,]*)</text>", svg)
        if nums:
            # Subtract 1 for this script's own fetch so daily runs don't inflate views
            val = int(nums[-1].replace(",", ""))
            return max(1, val - 1)
    except Exception:
        pass
    if fallback is not None:
        return fallback
    # Keep the count of the drawing that is there
    existing = ASSETS_DIR / "dark" / "visitors.svg"
    if existing.exists():
        m = re.search(r'data-visitors="([\d,]+)"', existing.read_text(encoding="utf-8"))
        if m:
            return int(m.group(1).replace(",", ""))
    return 0


GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
            weekday
          }
        }
      }
    }
  }
}
""".strip()

WMO_CONDITIONS = {
    0: "clear",
    1: "mostly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "mist",
    48: "fog",
    51: "drizzle",
    53: "drizzle",
    55: "drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    80: "showers",
    81: "showers",
    82: "heavy showers",
    95: "storm",
}


def fetch_guadalajara_weather() -> str | None:
    """Fetch live Guadalajara sky condition from Open-Meteo (same endpoint as portfolio & vault)."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=20.6597&longitude=-103.3496"
        "&current=temperature_2m,weather_code&timezone=America%2FMexico_City"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "MarioFengW-Profile-SVG-Generator"})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current") or {}
        temp = cur.get("temperature_2m")
        code = int(cur.get("weather_code", -1))
        if temp is None:
            return None
        cond = WMO_CONDITIONS.get(code, "cloudy" if code > 0 else "clear")
        return f"GDL {round(float(temp))}°C {cond}"
    except Exception:
        return None


def fetch_github_stats(login: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "MarioFengW-Profile-SVG-Generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def summarize_stats(raw: dict, weather_label: str | None = None) -> dict:
    user = raw["data"]["user"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]
    if len(weeks) > 52:
        weeks = weeks[-52:]

    all_days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in all_days if d["contributionCount"] > 0)

    # Day-of-week totals (0=Sun..6=Sat) & monthly totals
    dow_totals = [0] * 7
    month_totals: dict[str, int] = {}
    for d in all_days:
        cnt = int(d["contributionCount"])
        dow_totals[int(d["weekday"])] += cnt
        ym = d["date"][:7]
        month_totals[ym] = month_totals.get(ym, 0) + cnt

    peak_ym, peak_month_cnt = max(month_totals.items(), key=lambda kv: kv[1]) if month_totals else ("-", 0)

    longest = 0
    cur = 0
    for d in all_days:
        if d["contributionCount"] > 0:
            cur += 1
            if cur > longest:
                longest = cur
        else:
            cur = 0

    current_streak = 0
    idx = len(all_days) - 1
    if idx >= 0 and all_days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and all_days[idx]["contributionCount"] > 0:
        current_streak += 1
        idx -= 1

    non_zero = sorted(d["contributionCount"] for d in all_days if d["contributionCount"] > 0)
    if non_zero:
        q1 = non_zero[int(len(non_zero) * 0.35)]
        q2 = non_zero[int(len(non_zero) * 0.70)]
        q3 = non_zero[int(len(non_zero) * 0.90)]
        thresholds = (max(1, q1), max(2, q2), max(4, q3))
    else:
        thresholds = (1, 3, 6)

    return {
        "login": user["login"],
        "public_repos": user["repositories"]["totalCount"],
        "total_contributions": cal["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc.get("restrictedContributionsCount", 0),
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "restricted": cc.get("restrictedContributionsCount", 0),
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest,
        "dow_totals": dow_totals,
        "peak_month": peak_ym,
        "peak_month_cnt": peak_month_cnt,
        "thresholds": thresholds,
        "weeks": weeks,
        "weather": weather_label,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def _level_for(count: int, thresholds: tuple[int, int, int]) -> int:
    if count <= 0:
        return 0
    t1, t2, t3 = thresholds
    if count <= t1:
        return 1
    if count <= t2:
        return 2
    if count <= t3:
        return 3
    return 4


def _font(family: str, name: str) -> str:
    data = base64.b64encode((HERE / "fonts" / f"{name}.woff2").read_bytes()).decode()
    return f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{data})}}"


GLYPHS = ".:+#@"  # from a quiet day to a busy one
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def render_activity_svg(theme_name: str, stats: dict, phone: bool = False) -> str:
    """One square per day. The phone gets the last half of the year, at a size that can be read."""
    t = THEMES[theme_name]
    weeks = stats["weeks"][-24:] if phone else stats["weeks"]
    width, left = (396, 20) if phone else (880, 30)
    pitch = (width - 2 * left) / len(weeks)
    side = round(pitch * 0.82, 1)
    css = (
        _font("M", "mono") + _font("P", "pixelta")
        + ".m{font-family:M,ui-monospace,Menlo,Consolas,monospace;font-size:11.5px}"
        + ".p{font-family:P,ui-monospace,monospace;font-size:46px}"
        + "".join(f".l{i}{{fill:{c}}}" for i, c in enumerate(t["levels"]))
        + "".join(f".g{i}{{fill:{c}}}" for i, c in enumerate(t["glyphs"]))
        + f".g{{font:{side * 0.86:.1f}px M,ui-monospace,Menlo,Consolas,monospace;text-anchor:middle}}"
    )
    out: list[str] = []

    def text(x: float, y: float, value: str, colour: str, cls: str = "m", anchor: str = "start") -> None:
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" fill="{t[colour]}" text-anchor="{anchor}">{escape(value)}</text>')

    def square(x: float, y: float, size: float, level: int) -> None:
        drop = 0.62 if level == 0 else 0.79  # the point sits in the middle too
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" class="l{level}"/>'
            f'<text x="{x + size / 2:.1f}" y="{y + size * drop:.1f}" class="g g{level}">{GLYPHS[level]}</text>'
        )

    numbers = [
        (stats["total_contributions"], "contributions, 12 months", "blue"),
        (stats["commits"], "commits", "amber"),
        (stats["prs"], "pull requests", "green"),
        (stats["public_repos"], "public repositories", "cream"),
    ]
    per_row = 2 if phone else 4
    for i, (value, label, colour) in enumerate(numbers):
        x = left + (i % per_row) * (width - 2 * left) / per_row
        y = 56 + (i // per_row) * 78
        text(x, y, f"{value:,}", colour, "p")
        text(x, y + 20, label, "dim")

    top = 118 + (78 if phone else 0)
    month = weeks[0]["contributionDays"][0]["date"][5:7]
    for w, week in enumerate(weeks):
        x = left + w * pitch
        first = week["contributionDays"][0]["date"][5:7]
        if first != month:
            month = first
            text(x, top, MONTHS[int(first) - 1], "faint")
        for day in week["contributionDays"]:
            level = _level_for(int(day["contributionCount"]), stats["thresholds"])
            y = top + 12 + int(day["weekday"]) * pitch
            square(x, y, side, level)

    foot = top + 12 + 7 * pitch + 22
    streak = f"{stats['current_streak']}d current streak · " if stats["current_streak"] and not phone else ""
    text(left, foot, f"{streak}{stats['longest_streak']}d longest streak · {stats['active_days']} active days", "dim")
    # Legend, from a quiet day to a busy one.
    if phone:
        foot += 22
    end = left + 5 * 15 + 34 if phone else width - left
    text(end, foot, "more", "faint", anchor="end")
    for level in range(5):
        square(end - 34 - (5 - level) * 15, foot - 10, side, level)
    if not phone:
        text(end - 34 - 5 * 15 - 6, foot, "less", "faint", anchor="end")
    foot += 22
    synced = f"52 weeks · synced {stats['synced_date']}"
    if stats.get("weather"):
        synced = f"{stats['weather']} · {synced}"
    text(left, foot, synced, "faint")

    height = round(foot + 24)
    label = f"GitHub activity: {stats['total_contributions']:,} contributions in 12 months, {stats['active_days']} active days"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="{label}"><title>{label}</title><style>{css}</style>'
        f'<rect width="{width}" height="{height}" fill="{t["bg"]}"/>{"".join(out)}</svg>\n'
    )


def render_visitors_svg(theme_name: str, visitors: int) -> str:
    t = THEMES[theme_name]
    count = f"{visitors:,}"
    width = 104 + len(count) * 11
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 36" width="{width}" height="36" role="img" '
        f'aria-label="Profile visitors: {count}" data-visitors="{count}"><title>Profile visitors: {count}</title>'
        f'<style>{_font("M", "mono")}{_font("P", "pixelta")}.m{{font:11.5px M,ui-monospace,monospace}}.p{{font:24px P,ui-monospace,monospace}}</style>'
        f'<rect width="{width}" height="36" fill="{t["bg"]}"/><text x="14" y="23" class="m" fill="{t["dim"]}">'
        f'<tspan fill="{t["blue"]}">//</tspan> visitors</text><text x="{width - 12}" y="26" text-anchor="end" class="p" fill="{t["amber"]}">{count}</text></svg>\n'
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw the GitHub activity of the profile.")
    parser.add_argument("--login", default="MarioFengW", help="GitHub username")
    parser.add_argument("--input", type=Path, default=None, help="Read the GraphQL answer from a file instead of the API")
    parser.add_argument("--no-weather", action="store_true", help="Skip the weather of Guadalajara")
    parser.add_argument("--visitors", type=int, default=None, help="Use this count instead of asking komarev.com")
    args = parser.parse_args()

    if args.input:
        raw = json.loads(args.input.read_text(encoding="utf-8-sig"))
    else:
        token = os.environ.get("METRICS_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            print("Error: set GITHUB_TOKEN or METRICS_TOKEN, or pass --input <file.json>", file=sys.stderr)
            sys.exit(1)
        raw = fetch_github_stats(args.login, token)

    stats = summarize_stats(raw, weather_label=None if args.no_weather else fetch_guadalajara_weather())
    visitors = args.visitors if args.visitors is not None else fetch_komarev_count(args.login)
    for theme in THEMES:
        (ASSETS_DIR / theme).mkdir(parents=True, exist_ok=True)
        for name, phone in (("telemetry", False), ("telemetry-phone", True)):
            path = ASSETS_DIR / theme / f"{name}.svg"
            path.write_text(render_activity_svg(theme, stats, phone), encoding="utf-8")
            print(f"Wrote {path.relative_to(ROOT)} ({path.stat().st_size:,} bytes)")
        (ASSETS_DIR / theme / "visitors.svg").write_text(render_visitors_svg(theme, visitors), encoding="utf-8")


if __name__ == "__main__":
    main()
