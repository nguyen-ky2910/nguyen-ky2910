"""Build SVG charts from public GitHub activity."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape, unescape
from pathlib import Path
import json
import os
import re
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "nguyen-ky2910"
PROJECTS = {
    "GEMM_32x32_KV260_AI_ACCELERATOR": ("GEMM FPGA", "#82aaff"),
    "GEMM_ASIC_SKY130": ("GEMM ASIC", "#6de4c1"),
    "RISC_V_CPU": ("RISC-V CPU", "#e0a1ff"),
}
OUTPUT = Path(__file__).resolve().parents[1] / "assets"
TODAY = datetime.now(timezone.utc).date()
WEEKS = 16
STATS_PROVIDER = "https://github-readme-stats.vercel.app/api"
STYLE = "theme=tokyonight&hide_border=true"
CARDS = {
    "stats.svg": f"{STATS_PROVIDER}?username={USER}&show_icons=true&rank_icon=github&{STYLE}",
    "languages.svg": f"{STATS_PROVIDER}/top-langs/?username={USER}&layout=compact&langs_count=8&{STYLE}",
    "streak.svg": f"https://streak-stats.demolab.com/?user={USER}&{STYLE}",
}

LANDSCAPE_LEVELS = (
    (0, "0", ("#202e50", "#131d39", "#172543")),
    (1, "1–2", ("#5beedd", "#218e97", "#18616f")),
    (3, "3–5", ("#ab9dff", "#7051ca", "#48358d")),
    (6, "6–9", ("#ff8ccf", "#cb4b98", "#8d306b")),
    (10, "10+", ("#ffe091", "#e69849", "#a75e32")),
)


def fetch(url):
    headers = {"User-Agent": "github-profile-charts"}
    if url.startswith("https://api.github.com/"):
        headers["Accept"] = "application/vnd.github+json"
        if token := os.environ.get("PROFILE_GITHUB_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, headers=headers), timeout=25) as response:
        return response.read().decode("utf-8")


def svg(width, height, title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img"><title>{escape(title)}</title>'
        f'<rect width="{width}" height="{height}" rx="16" fill="#111827"/>'
        '<g font-family="system-ui, sans-serif" fill="#cbd5e1">'
        + "".join(body) + "</g></svg>\n"
    )


def label(x, y, value, size=13, anchor="start", color="#cbd5e1"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
        f'fill="{color}">{escape(str(value))}</text>'
    )


def weekly_activity():
    monday = TODAY - timedelta(days=TODAY.weekday())
    start = monday - timedelta(weeks=WEEKS - 1)
    labels = [start + timedelta(weeks=i) for i in range(WEEKS)]
    series = {}
    for repo in PROJECTS:
        counts = Counter()
        page = 1
        while True:
            url = (
                f"https://api.github.com/repos/{USER}/{repo}/commits"
                f"?since={start}T00:00:00Z&per_page=100&page={page}"
            )
            commits = json.loads(fetch(url))
            if not isinstance(commits, list):
                raise ValueError(f"Unexpected commits response for {repo}")
            for commit in commits:
                day = date.fromisoformat(commit["commit"]["committer"]["date"][:10])
                week = (day - start).days // 7
                if 0 <= week < len(labels):
                    counts[week] += 1
            if len(commits) < 100:
                break
            page += 1
        series[repo] = [counts[i] for i in range(len(labels))]
    return labels, series


def activity_chart(weeks, series):
    peak = max(max(counts) for counts in series.values())
    step = max(1, (peak + 3) // 4)
    chart_height, baseline = 132, 205
    body = [
        label(32, 35, "Commit activity by repository", 22, color="#f1f5f9"),
        label(32, 57, f"Default branches · {WEEKS} weeks · current week in progress"),
    ]
    for tick in range(5):
        y = baseline - chart_height * tick / 4
        body.append(f'<path d="M52 {y}H870" stroke="#344156"/>')
        body.append(label(42, y + 4, tick * step, 12, "end"))
    for i, week in enumerate(weeks):
        x = 61 + i * 51
        if i % 2 == 0:
            body.append(label(x + 18, 228, week.strftime("%d %b"), 12, "middle"))
        for j, (repo, (name, color)) in enumerate(PROJECTS.items()):
            count = series[repo][i]
            if count:
                height = count * chart_height / (4 * step)
                body.append(
                    f'<rect x="{x + j * 13}" y="{baseline - height:.1f}" width="10" '
                    f'height="{height:.1f}" rx="2" fill="{color}">'
                    f'<title>{escape(name)}: {count} commits, week of {week}</title></rect>'
                )
    for j, (name, color) in enumerate(PROJECTS.values()):
        x = 32 + j * 168
        body.append(f'<circle cx="{x + 5}" cy="254" r="5" fill="{color}"/>')
        body.append(label(x + 18, 258, name))
    return svg(900, 278, "Commit activity across selected public repositories", body)


def contribution_days():
    page = fetch(f"https://github.com/users/{USER}/contributions")
    labels = {}
    for attrs, content in re.findall(r"<tool-tip\b([^>]*)>(.*?)</tool-tip>", page, re.S):
        target = re.search(r'\bfor="([^"]+)"', attrs)
        count = re.match(r"\s*(No|[\d,]+) contributions? on\b", unescape(content))
        if target and count:
            value = count.group(1)
            labels[target.group(1)] = 0 if value == "No" else int(value.replace(",", ""))
    counts = {}
    for attrs in re.findall(r"<td\b([^>]*)>", page):
        day = re.search(r'\bdata-date="([\d-]+)"', attrs)
        cell = re.search(r'\bid="([^"]+)"', attrs)
        if day and cell and cell.group(1) in labels:
            counts[date.fromisoformat(day.group(1))] = labels[cell.group(1)]
    if not 360 <= len(counts) <= 372 or (max(counts) - min(counts)).days + 1 != len(counts):
        raise ValueError("Incomplete GitHub contribution calendar")
    return counts


def isometric_tile(x, y, height, colors):
    cap, front, side = colors
    top = y - height
    return (
        f'<path d="M{x - 10:.1f} {top + 9.4:.1f}l14 3.1v{height:.1f}l-14 -3.1z" fill="{front}"/>'
        f'<path d="M{x + 14:.1f} {top + 3.1:.1f}l-10 9.4v{height:.1f}l10 -9.4z" fill="{side}"/>'
        f'<path d="M{x:.1f} {top:.1f}l14 3.1l-10 9.4l-14 -3.1z" fill="{cap}"/>'
    )


def monthly_activity(months):
    peak_month = max(months, key=months.get)
    peak = months[peak_month]
    caption = f"Peak {peak_month:%b %Y} · {peak:,}" if peak else "0 contributions"
    step = 283 / len(months)
    parts = [
        '<rect x="36.5" y="448.5" width="323" height="103" rx="14" fill="#111a35" stroke="#2e3a5c"/>',
        label(52, 472, "Monthly totals", 15, color="#eaf0ff"),
        label(343, 472, caption, 12, "end", "#89c4dd"),
        '<path d="M53 526.5H343" stroke="#354362"/>',
    ]
    for i, (month, total) in enumerate(months.items()):
        width = min(step * 0.66, 35)
        x = 56 + i * step
        height = 2 + 40 * total / max(peak, 1)
        fill = "url(#monthly)" if total else "#354362"
        parts.append(
            f'<rect x="{x:.1f}" y="{526 - height:.1f}" width="{width:.1f}" '
            f'height="{height:.1f}" rx="2" fill="{fill}"><title>{month:%B %Y}: {total:,} contributions</title></rect>'
        )
        if i % 3 == 0:
            parts.append(label(round(x + width / 2, 1), 543, month.strftime("%b"), 11, "middle", "#aebee2"))
    return "\n".join(parts)


def landscape_chart(counts):
    days = sorted(counts)
    start, end = days[0], days[-1]
    sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    peak = max(counts.values())
    total = sum(counts.values())
    active = sum(count > 0 for count in counts.values())
    months = Counter()
    longest = streak = 0
    cells = []
    for day in days:
        count = counts[day]
        months[day.replace(day=1)] += count
        streak = streak + 1 if count else 0
        longest = max(longest, streak)
        week, weekday = divmod((day - sunday).days, 7)
        cells.append((147 + 15.2 * week - 10.8 * weekday, 288 + 3.25 * week + 10.2 * weekday, day))

    body = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="626" viewBox="0 0 1000 626" '
        'role="img" aria-labelledby="title description">',
        '<title id="title">A year on GitHub</title>',
        f'<desc id="description">{start} to {end}. {total:,} contributions on {active} days. '
        f'Longest streak: {longest} days. Best day: {peak} contributions. '
        'Each tile is one day. Color and height show the number of contributions.</desc>',
        '''<defs>
  <linearGradient id="background" x2="1" y2="1">
    <stop stop-color="#101b34"/><stop offset="0.56" stop-color="#10132d"/><stop offset="1" stop-color="#211436"/>
  </linearGradient>
  <linearGradient id="spectrum">
    <stop stop-color="#5beedd"/><stop offset="0.45" stop-color="#ab9dff"/>
    <stop offset="0.74" stop-color="#ff8ccf"/><stop offset="1" stop-color="#ffe091"/>
  </linearGradient>
  <linearGradient id="monthly" x2="0" y2="1">
    <stop stop-color="#67eadc"/><stop offset="1" stop-color="#656edf"/>
  </linearGradient>
  <radialGradient id="right-halo">
    <stop stop-color="#8b52c6" stop-opacity="0.24"/><stop offset="1" stop-color="#8b52c6" stop-opacity="0"/>
  </radialGradient>
  <pattern id="dots" width="20" height="20" patternUnits="userSpaceOnUse">
    <circle cx="2" cy="2" r="1" fill="#91a4df" fill-opacity="0.15"/>
  </pattern>
  <clipPath id="frame"><rect x="1" y="1" width="998" height="624" rx="24"/></clipPath>
</defs>
<g clip-path="url(#frame)">
  <path d="M0 0H1000V626H0Z" fill="url(#background)"/>
  <ellipse cx="812" cy="395" rx="310" ry="229" fill="url(#right-halo)"/>
  <rect x="35" y="208" width="930" height="346" fill="url(#dots)"/>
  <path d="M0 2H1000" stroke="url(#spectrum)" stroke-width="4"/>
  <g fill="none" stroke="#7495cc" stroke-opacity="0.28">
    <path d="M488 60h40l15-15h49l13 13h27m-105 11h24l15-15h21m370 208h-27l-14 14h-35l-14-14h-34m116 16h-12l-14 14h-29m-672 88h-38l-13 13H79l-16 16H36"/>
    <circle cx="632" cy="58" r="3"/><circle cx="488" cy="60" r="3"/>
    <circle cx="830" cy="262" r="3"/><circle cx="224" cy="380" r="3"/>
  </g>
</g>
<rect x="1" y="1" width="998" height="624" rx="24" fill="none" stroke="#53547d"/>
<g font-family="system-ui, -apple-system, Segoe UI, sans-serif">''',
        '<text x="36" y="68" fill="#f5f6ff" font-size="39" font-weight="750">A year on GitHub</text>',
        '<rect x="671.5" y="37.5" width="292" height="40" rx="20" fill="#151d39" stroke="#3d486e"/>',
        label(817, 63, f"{start:%d %b %Y} – {end:%d %b %Y}", 16, "middle", "#e0e8ff"),
    ]
    metrics = (
        ("Contributions", f"{total:,}", "#5beedd"),
        ("Active days", f"{active:,}", "#ab9dff"),
        ("Longest streak", f"{longest} {'day' if longest == 1 else 'days'}", "#ff8ccf"),
        ("Best day", f"{peak:,}", "#ffe091"),
    )
    for i, (name, value, accent) in enumerate(metrics):
        x = 36 + 235 * i
        body.extend((
            f'<rect x="{x + 0.5}" y="104.5" width="222" height="86" rx="14" fill="#141d38" stroke="#344161"/>',
            f'<path d="M{x + 16} 105h36" stroke="{accent}" stroke-width="2" stroke-linecap="round"/>',
            label(x + 17, 133, name, 15, color="#c3cfee"),
            f'<text x="{x + 17}" y="173" fill="{accent}" font-size="34" font-weight="750">{escape(value)}</text>',
        ))

    # Store each week on the long axis and paint the projected columns from back to front.
    last_week = (end - sunday).days // 7
    right_x, right_y = 147 + 15.2 * last_week, 288 + 3.25 * last_week
    body.append(
        f'<path d="M145 291L{right_x + 20:.1f} {right_y + 8:.1f}l-76 73L66 365z" '
        'fill="#0c132b" stroke="#455582" stroke-width="1.2"/>'
    )
    for x, y, day in sorted(cells, key=lambda item: item[1]):
        count = counts[day]
        height = 2.5 if count == 0 else 6 + 68 * (count / peak) ** 0.65
        colors = next(colors for minimum, _, colors in reversed(LANDSCAPE_LEVELS) if count >= minimum)
        body.append(f'<g><title>{day}: {count} contributions</title>{isometric_tile(x, y, height, colors)}</g>')
    for month in months:
        if (month - start).days < 7:
            continue
        week = (month - sunday).days // 7
        x, y = 72 + 15.2 * week, 366 + 3.25 * week
        body.append(f'<path d="M{x:.1f} {y:.1f}l-4 5" stroke="#7484ad"/>')
        body.append(label(round(x - 5, 1), round(y + 20, 1), month.strftime("%b"), 13, "middle", "#becbf0"))

    body.extend((
        monthly_activity(months),
        '<rect x="36.5" y="566.5" width="927" height="38" rx="12" fill="#111a35" stroke="#344161"/>',
        label(53, 591, "Contributions per day", 14, color="#e2eaff"),
    ))
    for i, (_, name, (cap, front, side)) in enumerate(LANDSCAPE_LEVELS):
        x = 541 + 84 * i
        body.append(isometric_tile(x, 583, 4, (cap, front, side)))
        body.append(label(x + 23, 591, name, 14, color="#d7e3ff"))
    body.append("</g></svg>")
    return "\n".join(body) + "\n"


def refresh_cards():
    for name, url in CARDS.items():
        try:
            content = fetch(url)
            root = ElementTree.fromstring(content)
            if root.tag != "{http://www.w3.org/2000/svg}svg":
                raise ValueError("Expected an SVG image")
            if any(
                node.tag.rsplit("}", 1)[-1] in {"script", "foreignObject"}
                or any(
                    key.rsplit("}", 1)[-1].startswith("on")
                    or (key.rsplit("}", 1)[-1] == "href" and not value.startswith("#"))
                    for key, value in node.attrib.items()
                )
                for node in root.iter()
            ):
                raise ValueError("Unexpected active SVG content")
            errors = r"rate limit|something went wrong|maximum retries|please try again|error fetching"
            if re.search(errors, content, re.I):
                raise ValueError("Provider returned an error image")
            normalized = "\n".join(line.rstrip() for line in content.splitlines()).strip() + "\n"
            (OUTPUT / name).write_text(normalized, encoding="utf-8", newline="\n")
        except (URLError, TimeoutError, ElementTree.ParseError, ValueError) as error:
            print(f"Keeping previous {name}: {error}")


def main():
    weeks, series = weekly_activity()
    counts = contribution_days()
    charts = {
        "project-activity.svg": activity_chart(weeks, series),
        "contributions-3d.svg": landscape_chart(counts),
        "project-activity.json": json.dumps(
            {"week_start_utc": [str(week) for week in weeks], "commits": series},
            indent=2,
        ) + "\n",
    }
    OUTPUT.mkdir(exist_ok=True)
    for name, content in charts.items():
        (OUTPUT / name).write_text(content, encoding="utf-8", newline="\n")
    refresh_cards()


if __name__ == "__main__":
    main()
