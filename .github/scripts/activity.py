"""Build README artwork from public GitHub activity. Run with Python 3.11+."""

import json
import os
import re
from collections import Counter
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "chenho2000"
ROOT = Path(__file__).resolve().parents[2]
INK = "#10252B"
AQUA = "#85CED1"
PAPER = "#F5F9F8"
MUTED = "#B5CCCF"
COLORS = ["#8DDBDD", "#59A8E9", "#F3BD80", "#D699BC", "#A7A2EF", "#A3D59C"]


def get(url, **options):
    req = Request(url, **options)
    req.add_header("User-Agent", "chenho2000-profile")
    with urlopen(req, timeout=25) as response:
        return response.read().decode()


def public_repos():
    """Include forks in the public total. Count languages on original repos only."""
    repos = {}
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    page = 1
    while True:
        batch = json.loads(
            get(
                f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}",
                headers=headers,
            )
        )
        for repo in batch:
            if not repo["private"] and repo["owner"]["login"] == USER:
                repos[repo["id"]] = repo
        if len(batch) < 100:
            break
        page += 1
    if not repos:
        raise ValueError("Could not verify public repositories")
    languages = Counter(r["language"] for r in repos.values() if not r["fork"] and r["language"])
    return len(repos), languages


def calendar():
    """Collect each calendar year since account creation, including the partial current year."""
    now = datetime.now(UTC)
    years = range(2020, now.year + 1)
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        # Local preview uses the same totals shown on the public profile, with no credentials.
        counts = {}
        for year in years:
            html = get(
                f"https://github.com/users/{USER}/contributions?from={year}-01-01&to={year}-12-31"
            )
            heading = re.search(
                r'id="js-contribution-activity-description"[^>]*>(.*?)</h2>', html, re.DOTALL
            )
            match = heading and re.search(r"([0-9,]+)\s+contributions?\b", heading[1])
            if not match:
                raise ValueError(f"Missing contribution count for {year}")
            counts[year] = int(match[1].replace(",", ""))
        return counts

    # Actions uses the repository's built-in token, with access to this public repo only.
    fields = []
    for year in years:
        end = now.strftime("%Y-%m-%dT%H:%M:%SZ") if year == now.year else f"{year}-12-31T23:59:59Z"
        fields.append(
            f'y{year}: contributionsCollection(from:"{year}-01-01T00:00:00Z",to:"{end}")'
            "{contributionCalendar{totalContributions}}"
        )
    query = 'query {user(login:"' + USER + '"){' + " ".join(fields) + "}}"
    result = json.loads(
        get(
            "https://api.github.com/graphql",
            data=json.dumps({"query": query}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
    )
    if result.get("errors"):
        raise RuntimeError(result["errors"][0]["message"])
    return {
        year: result["data"]["user"][f"y{year}"]["contributionCalendar"]["totalContributions"]
        for year in years
    }


def render(years, repos, languages, small):
    width, height = (560, 561) if small else (1080, 333)
    inset = 32 if small else 50
    span = width - 2 * inset
    total = sum(years.values())
    summary = f"{total:,} contributions since {min(years)}, {repos} public repositories."
    items = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))[:6]
    if len(languages) > 6:
        items[-1] = ("Other", sum(languages.values()) - sum(n for _, n in items[:-1]))
    if not items or not total or len(years) < 2:
        raise ValueError("Incomplete activity data")
    detail = ", ".join(f"{y}: {c}" for y, c in years.items())
    mix = ", ".join(f"{k}: {v}" for k, v in items)
    parts = [
        f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
<title id="title">GitHub activity. {summary}</title>
<desc id="desc">Contributions by year. {detail}. Original repositories by primary language. {escape(mix)}.</desc>
<style>
text {{font-family:Arial,sans-serif;fill:{PAPER}}}
.mono {{font-family:'Courier New',monospace;letter-spacing:1.2px;fill:{AQUA}}}
.value {{font-weight:700;letter-spacing:-3px}}
.muted {{fill:{MUTED}}}
@media (prefers-reduced-motion:no-preference) {{
  .trace {{animation:draw 1.6s ease-out}}
  .point {{animation:pulse 1.8s ease-out}}
  @keyframes pulse {{0%,100% {{stroke-width:3px}} 50% {{stroke-width:7px}}}}
  @keyframes draw {{from {{stroke-dashoffset:1}} to {{stroke-dashoffset:0}}}}
}}
</style>
<path fill="{INK}" d="M0 0H{width}V{height - 24}l-24 24H0Z"/>'''
    ]
    add = parts.append

    def text(x, y, value, size, cls="", anchor="start"):
        add(
            f'<text x="{x:g}" y="{y:g}" font-size="{size}" class="{cls}" '
            f'text-anchor="{anchor}">{escape(str(value))}</text>'
        )

    # The three angled strokes echo the masthead on the personal site.
    add(
        f'<path transform="translate({inset + 4} 33) skewX(-22)" fill="{AQUA}" d="M0 0h4v15H0zM7 0h4v15H7zM14 0h4v15H14z"/>'
    )
    text(inset + 34, 47, "GITHUB ACTIVITY", 18 if small else 17, "mono")
    text(width - inset, 47, f"{min(years)} — {max(years)}", 18 if small else 17, "mono", "end")
    for x, value, label in [
        (inset, total, "Contributions"),
        (width / 2 if small else 277, repos, "Public repos"),
    ]:
        text(x - 3, 129 if small else 137, f"{value:,}", 72 if small else 79, "value")
        text(x, 161 if small else 173, label, 23 if small else 24, "muted")

    # Keep the chart legible as new calendar years appear. The headline is all-time.
    series = list(years.items())[-9:]
    peak = max(1, max(n for _, n in series))
    start, end = (64, width - 64) if small else (510, width - inset - 23)
    base, amplitude = (306, 78) if small else (143, 68)
    points = [
        (round(start + (end - start) * i / (len(series) - 1)), base - round(amplitude * n / peak))
        for i, (_, n) in enumerate(series)
    ]
    path = "M" + " L".join(f"{x} {y}" for x, y in points)
    add(f'<path d="{path} V{base + 6} H{start}Z" fill="{AQUA}" opacity=".09"/>')
    add(f'<path d="{path}" fill="none" stroke="#5EABB0" stroke-width="3" stroke-linejoin="round"/>')
    add(
        f'<path d="{path}" fill="none" stroke="{AQUA}" stroke-width="3" stroke-linejoin="round" '
        'class="trace" pathLength="1" stroke-dasharray="1"/>'
    )
    for (x, y), (year, count) in zip(points, series):
        add(
            f'<circle cx="{x}" cy="{y}" r="5" fill="{INK}" stroke="{AQUA}" stroke-width="3" class="point"/>'
        )
        text(x, y - 16, count, 20 if small else 19, "", "middle")
        text(x, base + 34, year, 18 if small else 16, "muted", "middle")

    top = 373 if small else 202
    add(f'<path d="M{inset} {top}h{span}" stroke="#38575E"/>')
    text(inset, top + 37, "PRIMARY LANGUAGE BY REPO", 17 if small else 16, "mono")
    text(
        width - inset,
        top + 37,
        f"{sum(languages.values())} NON-FORK REPOS",
        17 if small else 16,
        "mono",
        "end",
    )
    x = inset
    for i, (name, count) in enumerate(items):
        size = (span + 4) * count / sum(languages.values())
        add(
            f'<path d="M{x:.1f} {top + 60}h{max(1, size - 4):.1f}" stroke="{COLORS[i]}" stroke-width="9"/>'
        )
        x += size
    # Allow longer language names to move between ranks without colliding.
    widths = [43 + 10 * len(name + str(count)) for name, count in items]
    gap = (span - sum(widths)) / max(len(items) - 1, 1)
    x = inset
    for i, (name, count) in enumerate(items):
        if small:
            x = inset + (i % 2) * 270
        y = top + (100 + 33 * (i // 2) if small else 101)
        add(f'<circle cx="{x + 5}" cy="{y - 7}" r="5" fill="{COLORS[i]}"/>')
        text(x + 19, y, f"{name}  {count}", 21 if small else 19)
        x += widths[i] + gap
    add("</svg>\n")
    output = "\n".join(parts)
    ElementTree.fromstring(output)
    return output


def main():
    years = calendar()
    repos, languages = public_repos()
    files = {
        name: render(years, repos, languages, small)
        for name, small in (("activity.svg", False), ("activity-mobile.svg", True))
    }
    readme = ROOT / "README.md"
    alt = (
        f"GitHub activity since {min(years)}. {sum(years.values()):,} contributions, "
        f"{repos} public repositories. Primary languages excluding forks and unclassified repositories: "
        + ", ".join(
            f"{k} ({v})" for k, v in sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))
        )
        + "."
    )
    content, replacements = re.subn(
        r'(<img [^>]*src="./assets/activity.svg" alt=")[^"]*',
        lambda match: match[1] + escape(alt),
        readme.read_text(encoding="utf-8"),
    )
    if replacements != 1:
        raise ValueError("Missing or duplicate README activity image")
    readme.write_text(content, encoding="utf-8")
    for name, data in files.items():
        (ROOT / "assets" / name).write_text(data, encoding="utf-8")
    print(f"{sum(years.values())} contributions, {repos} repositories. {dict(languages)}")


if __name__ == "__main__":
    main()
