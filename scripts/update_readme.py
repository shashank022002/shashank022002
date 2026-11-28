"""Fetch live GitHub profile data via GraphQL/REST and render profile SVGs."""

from datetime import date, datetime, timedelta, timezone
import base64
import html
import json
import math
import os
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    avatarUrl(size: 104)
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        description
        stargazerCount
        isPrivate
        url
        pushedAt
        primaryLanguage { name color }
        languages(first: 4, orderBy: {field: SIZE, direction: DESC}) {
          totalSize
          edges {
            size
            node { name color }
          }
        }
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 15) {
                nodes {
                  messageHeadline
                  committedDate
                }
              }
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_COLORS = {
    "NONE": "#1b222c",
    "FIRST_QUARTILE": "#0e4429",
    "SECOND_QUARTILE": "#006d32",
    "THIRD_QUARTILE": "#26a641",
    "FOURTH_QUARTILE": "#39d353",
}


def api_request(url: str, token: str, payload: dict | None = None) -> dict | list:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-readme-updater",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_avatar_data_uri(url: str) -> str:
    if not url:
        return ""
    req = urllib.request.Request(url, headers={"User-Agent": "profile-readme-updater"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        ctype = resp.headers.get_content_type() or "image/png"
        b64 = base64.b64encode(resp.read()).decode("ascii")
        return f"data:{ctype};base64,{b64}"


def extract_commits(repos: list[dict]) -> list[str]:
    entries = []
    for repo in repos[:6]:
        target = (repo.get("defaultBranchRef") or {}).get("target") or {}
        for c in (target.get("history") or {}).get("nodes") or []:
            msg = c["messageHeadline"]
            if msg.startswith("chore: update live GitHub profile stats"):
                continue
            text = f"{repo['name']}: {msg}"
            entries.append((c["committedDate"], text[:32] + "…" if len(text) > 33 else text))
    entries.sort(key=lambda x: x[0], reverse=True)
    return [line for _, line in entries[:7]]


def compute_streaks(weeks: list[dict]) -> tuple[int, int]:
    days = {
        date.fromisoformat(d["date"]): d["contributionCount"]
        for w in weeks
        for d in w["contributionDays"]
    }
    if not days:
        return 0, 0
    best = cur = 0
    for d in sorted(days):
        cur = cur + 1 if days[d] > 0 else 0
        best = max(best, cur)

    today = date.today()
    cursor = today if days.get(today, 0) > 0 else today - timedelta(days=1)
    current = 0
    while days.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)
    return current, best


def wrap_text(text: str, width: int = 34, max_lines: int = 3) -> list[str]:
    words = (text or "A project in progress.").split()
    lines, cur = [], ""
    for w in words:
        w = w[: width - 1] + "…" if len(w) > width else w
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = f"{cur} {w}".strip()
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                lines[-1] = lines[-1][: width - 1] + "…"
                return lines
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


def render_banner(name: str, commits: list[str], languages: list[str]) -> str:
    ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    is_day = 6 <= ist.hour < 18
    sky_color = "#6ab7ff" if is_day else "#0c1428"
    sky_details = (
        '<rect x="42" y="72" width="22" height="10" fill="#ffffff" />'
        '<rect x="48" y="66" width="12" height="8" fill="#ffffff" />'
        '<rect x="170" y="62" width="28" height="28" fill="#f7d547" />'
        '<rect x="164" y="68" width="40" height="16" fill="#f7d547" />'
        '<rect x="176" y="56" width="16" height="40" fill="#f7d547" />'
        if is_day
        else '<rect x="172" y="60" width="22" height="22" fill="#f5ecd7" />'
        '<rect x="52" y="62" width="5" height="5" fill="#ffffff" />'
        '<rect x="88" y="88" width="4" height="4" fill="#ffffff" />'
        '<rect x="150" y="142" width="5" height="5" fill="#ffffff" />'
        '<rect x="68" y="156" width="4" height="4" fill="#ffffff" />'
    )
    hr_ang = math.radians(((ist.hour % 12) + ist.minute / 60.0) * 30.0 - 90.0)
    min_ang = math.radians(ist.minute * 6.0 - 90.0)
    hx = 732.0 + 13.0 * math.cos(hr_ang)
    hy = 60.0 + 13.0 * math.sin(hr_ang)
    mx = 732.0 + 18.0 * math.cos(min_ang)
    my = 60.0 + 18.0 * math.sin(min_ang)

    commit_rows = commits or ["$ git status: clean"]
    commit_svg = "\n      ".join(
        f'<text x="327" y="{117 + i * 14}">{html.escape(line)}</text>'
        for i, line in enumerate(commit_rows[:7])
    )
    book_palette = ["#d94234", "#3b78d8", "#7c4dff", "#f7d547", "#39d353", "#e86a5e", "#f0883e", "#58a6ff", "#a371f7", "#d29922", "#2ea043", "#f778ba"]
    book_count = max(1, min(len(languages), 12))
    books = []
    for i in range(book_count):
        shelf_y = 160 if i < 6 else 228
        col = i % 6
        h = 44 - (i % 3) * 4
        books.append(f'<rect x="{652 + col * 26}" y="{shelf_y - h}" width="22" height="{h}" fill="{book_palette[i]}" />')
    books_svg = "\n    ".join(books)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 420" width="840" height="420" shape-rendering="crispEdges">
  <defs>
    <clipPath id="roomClip"><rect x="0" y="0" width="840" height="420" rx="10" /></clipPath>
    <clipPath id="screenClip"><rect x="320" y="104" width="214" height="118" /></clipPath>
    <pattern id="wallpaper" width="40" height="420" patternUnits="userSpaceOnUse">
      <rect x="0" y="0" width="20" height="420" fill="#182032" />
      <rect x="20" y="0" width="20" height="420" fill="#1d263b" />
    </pattern>
  </defs>
  <g clip-path="url(#roomClip)">
    <rect x="0" y="0" width="840" height="324" fill="url(#wallpaper)" />
    <rect x="0" y="324" width="840" height="96" fill="#3a2920" />
    <rect x="0" y="324" width="840" height="6" fill="#4f372a" />
    <rect x="0" y="346" width="840" height="3" fill="#2e2019" />
    <rect x="0" y="370" width="840" height="3" fill="#2e2019" />
    <rect x="0" y="394" width="840" height="3" fill="#2e2019" />
    <rect x="30" y="42" width="198" height="156" fill="#0d1117" />
    <rect x="38" y="50" width="86" height="64" fill="{sky_color}" />
    <rect x="134" y="50" width="86" height="64" fill="{sky_color}" />
    <rect x="38" y="122" width="86" height="66" fill="{sky_color}" />
    <rect x="134" y="122" width="86" height="66" fill="{sky_color}" />
    {sky_details}
    <rect x="22" y="198" width="214" height="12" fill="#6c4932" />
    <rect x="136" y="294" width="44" height="36" fill="#8b4f2b" />
    <rect x="130" y="286" width="56" height="10" fill="#a05d34" />
    <rect x="155" y="226" width="8" height="60" fill="#329932" />
    <rect x="128" y="246" width="27" height="12" fill="#329932" />
    <rect x="163" y="236" width="28" height="12" fill="#329932" />
    <rect x="163" y="264" width="28" height="12" fill="#329932" />
    <rect x="148" y="220" width="14" height="10" fill="#3fb950" />
    <rect x="257" y="30" width="340" height="44" fill="#f5ecd7" stroke="#0d1117" stroke-width="3" />
    <text x="427" y="52" text-anchor="middle" dominant-baseline="central" font-family="'Courier New', Consolas, monospace" font-size="28" font-weight="bold" letter-spacing="2" fill="#1b1815">{html.escape(name.upper())}</text>
    <circle cx="732" cy="60" r="27" fill="#0d1117" />
    <circle cx="732" cy="60" r="23" fill="#f5ecd7" />
    <line x1="732" y1="60" x2="{hx:.1f}" y2="{hy:.1f}" stroke="#1b1815" stroke-width="3" stroke-linecap="round" />
    <line x1="732" y1="60" x2="{mx:.1f}" y2="{my:.1f}" stroke="#1b1815" stroke-width="2" stroke-linecap="round" />
    <rect x="646" y="160" width="168" height="12" fill="#6c4932" />
    <rect x="646" y="228" width="168" height="12" fill="#6c4932" />
    {books_svg}
    <polygon points="240,248 258,142 320,142 338,248" fill="#2c3340" opacity="0.55" />
    <rect x="268" y="124" width="42" height="18" fill="#e6c24c" />
    <rect x="285" y="142" width="8" height="106" fill="#2c3340" />
    <rect x="250" y="248" width="352" height="18" fill="#704c33" />
    <rect x="266" y="266" width="18" height="64" fill="#5c3d28" />
    <rect x="568" y="266" width="18" height="64" fill="#5c3d28" />
    <rect x="312" y="96" width="230" height="134" fill="#3a4252" />
    <rect x="320" y="104" width="214" height="118" fill="#0d161b" />
    <rect x="412" y="230" width="30" height="14" fill="#4b5466" />
    <rect x="380" y="242" width="94" height="6" fill="#5c667a" />
    <g clip-path="url(#screenClip)" font-family="'Courier New', Consolas, monospace" font-size="9.5" fill="#5fd98a">
      {commit_svg}
      <text x="327" y="216" fill="#9be9a8">$ git log --oneline</text>
    </g>
    <rect x="530" y="220" width="24" height="28" fill="#e6e1d6" />
    <rect x="554" y="226" width="7" height="14" fill="#e6e1d6" />
    <rect x="422" y="268" width="60" height="12" fill="#2c3340" />
    <rect x="448" y="280" width="8" height="44" fill="#2c3340" />
    <rect x="434" y="320" width="36" height="8" fill="#2c3340" />
    <rect x="668" y="308" width="56" height="20" fill="#d98a3c" />
    <rect x="648" y="318" width="20" height="10" fill="#d98a3c" />
    <rect x="708" y="294" width="24" height="20" fill="#d98a3c" />
    <rect x="708" y="288" width="6" height="6" fill="#d98a3c" />
    <rect x="726" y="288" width="6" height="6" fill="#d98a3c" />
  </g>
</svg>
"""


def render_about(name: str, bio: str, followers: int, repo_count: int, stars: int, avatar_uri: str) -> str:
    safe_bio = bio[:77] + "…" if len(bio) > 78 else bio
    avatar_svg = (
        f'<image x="701" y="45" width="104" height="104" href="{avatar_uri}" preserveAspectRatio="xMidYMid slice" />'
        if avatar_uri
        else '<rect x="701" y="45" width="104" height="104" fill="#1b1448" />'
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 190" width="840" height="190">
  <rect x="1" y="1" width="838" height="188" rx="10" fill="#11161f" stroke="#21262d" stroke-width="1.5" />
  <text x="28" y="42" font-family="'Courier New', Consolas, monospace" font-size="15" font-weight="bold" letter-spacing="1.5" fill="#39d353">&gt; ABOUT</text>
  <text x="28" y="84" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="25" font-weight="800" fill="#ffffff">{html.escape(name[:32])}</text>
  <text x="28" y="114" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="14" fill="#c9d1d9">{html.escape(safe_bio)}</text>
  <text x="28" y="156" font-family="'Courier New', Consolas, monospace" font-size="12" fill="#8b949e">{followers} followers  ·  {repo_count} repositories  ·  ★ {stars} stars</text>
  <rect x="698" y="42" width="110" height="110" fill="#ffffff" />
  {avatar_svg}
</svg>
"""


def render_stats(commits: int, prs: int, repos: int, stars: int, best_streak: int) -> str:
    cols = [
        (28, str(commits), "COMMITS"),
        (190, str(prs), "PULL REQS"),
        (352, str(repos), "REPOS"),
        (514, str(stars), "STARS"),
        (676, f"{best_streak}D", "BEST STREAK"),
    ]
    items = "\n  ".join(
        f'<text x="{x}" y="38" font-family="\'Courier New\', Consolas, monospace" font-size="24" font-weight="bold" fill="#ffffff">{val}</text>\n'
        f'  <text x="{x}" y="58" font-family="\'Courier New\', Consolas, monospace" font-size="11.5" letter-spacing="1.2" fill="#8b949e">{label}</text>'
        for x, val, label in cols
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 76" width="840" height="76">
  <rect x="1" y="1" width="838" height="74" rx="10" fill="#11161f" stroke="#21262d" stroke-width="1.5" />
  {items}
</svg>
"""


def relative_time(iso_ts: str) -> str:
    if not iso_ts:
        return ""
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    days = max(0, (datetime.now(timezone.utc) - dt).days)
    if days == 0:
        return "today"
    if days < 30:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def render_donut(languages: dict | None, cx: int, cy: int) -> str:
    edges = (languages or {}).get("edges") or []
    total = (languages or {}).get("totalSize") or 0
    if not edges or total <= 0:
        return ""
    r = 21
    circ = 2 * 3.14159265 * r
    offset = 0.0
    arcs = []
    for edge in edges:
        frac = edge["size"] / total
        seg = frac * circ
        color = html.escape(edge["node"].get("color") or "#3572A5")
        arcs.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" stroke-width="5.5" '
            f'stroke-dasharray="{seg:.2f} {circ:.2f}" stroke-dashoffset="{-offset:.2f}" '
            f'transform="rotate(-90 {cx} {cy})" />'
        )
        offset += seg
    pct = round(edges[0]["size"] * 100 / total)
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#21262d" stroke-width="5.5" />\n    '
        + "\n    ".join(arcs)
        + f'\n    <text x="{cx}" y="{cy + 4}" text-anchor="middle" font-family="\'Courier New\', Consolas, monospace" font-size="10.5" font-weight="bold" fill="#ffffff">{pct}%</text>'
    )


def render_projects(repos: list[dict]) -> str:
    cards = []
    for idx, repo in enumerate(repos[:4]):
        cx0 = 28 if idx % 2 == 0 else 428
        cy0 = 64 if idx < 2 else 236
        title = repo["name"][:23] + "…" if len(repo["name"]) > 24 else repo["name"]
        donut_svg = render_donut(repo.get("languages"), 334, 90)
        wrap_w = 32 if donut_svg else 44
        desc_lines = "\n    ".join(
            f'<text x="18" y="{82 + i * 16}" font-family="system-ui, -apple-system, \'Segoe UI\', sans-serif" font-size="11.5" fill="#8b949e">{html.escape(line)}</text>'
            for i, line in enumerate(wrap_text(repo.get("description") or "No description provided.", width=wrap_w, max_lines=2))
        )
        lang = repo.get("primaryLanguage")
        lang_svg = ""
        if lang:
            lname = lang["name"][:14]
            pill_w = len(lname) * 7 + 16
            lang_svg = (
                f'<rect x="18" y="108" width="{pill_w}" height="18" rx="9" fill="#161d29" stroke="#21262d" stroke-width="1" />\n    '
                f'<text x="{18 + pill_w / 2:.1f}" y="120.5" text-anchor="middle" font-family="\'Courier New\', Consolas, monospace" font-size="10.5" fill="#8b949e">{html.escape(lname)}</text>'
            )
        updated = relative_time(repo.get("pushedAt", ""))
        dot_color = "#39d353" if updated == "today" or updated.endswith("d ago") else "#484f58"
        cards.append(
            f"""  <g transform="translate({cx0}, {cy0})">
    <rect x="0" y="0" width="384" height="156" rx="8" fill="#0d1117" stroke="#21262d" stroke-width="1.2" />
    <circle cx="18" cy="17" r="2.5" fill="#484f58" />
    <text x="27" y="20.5" font-family="'Courier New', Consolas, monospace" font-size="10.5" fill="#8b949e">{html.escape(title)}</text>
    <circle cx="366" cy="17" r="3.5" fill="{dot_color}" />
    <line x1="0" y1="32" x2="384" y2="32" stroke="#21262d" stroke-width="1" />
    <text x="18" y="60" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="15.5" font-weight="700" fill="#ffffff">{html.escape(title)} <tspan fill="#39d353" font-weight="400">_</tspan></text>
    {desc_lines}
    {lang_svg}
    {donut_svg}
    <text x="18" y="142" font-family="'Courier New', Consolas, monospace" font-size="11" fill="#39d353">★ {repo["stargazerCount"]}</text>
    <text x="60" y="142" font-family="'Courier New', Consolas, monospace" font-size="10.5" fill="#8b949e">updated {html.escape(updated)}</text>
  </g>"""
        )
    cards_svg = "\n".join(cards)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 416" width="840" height="416">
  <rect x="1" y="1" width="838" height="414" rx="10" fill="#11161f" stroke="#21262d" stroke-width="1.5" />
  <text x="28" y="42" font-family="'Courier New', Consolas, monospace" font-size="15" font-weight="bold" letter-spacing="1.5" fill="#39d353">&gt; PROJECTS</text>
{cards_svg}
</svg>
"""


ISO_PALETTE = {
    "FIRST_QUARTILE": ("#196127", "#0e4429", "#092e1c"),
    "SECOND_QUARTILE": ("#26a641", "#006d32", "#004c23"),
    "THIRD_QUARTILE": ("#39d353", "#26a641", "#19752b"),
    "FOURTH_QUARTILE": ("#56e86f", "#39d353", "#239a3b"),
}


def render_activity(weeks: list[dict], cur_streak: int, best_streak: int, total_year: int) -> str:
    all_counts = [d["contributionCount"] for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for c in all_counts if c > 0)
    busiest_day = max(all_counts, default=0)
    recent = weeks[-26:]
    max_count = max(
        (d["contributionCount"] for w in recent for d in w["contributionDays"]),
        default=1,
    ) or 1
    dx, dy = 10.5, 5.25
    ox, oy = 115.0, 66.0
    blocks = []
    active_idx = 0
    for wi, week in enumerate(recent):
        for di, day in enumerate(week["contributionDays"]):
            x = ox + (wi - di) * dx
            y = oy + (wi + di) * dy
            pts = f"{x:.1f},{y:.1f} {x+dx:.1f},{y+dy:.1f} {x:.1f},{y+2*dy:.1f} {x-dx:.1f},{y+dy:.1f}"
            count = day["contributionCount"]
            if count <= 0:
                blocks.append(f'<polygon points="{pts}" fill="#1b222c" stroke="#21262d" stroke-width="0.6" />')
                continue
            h = 6.0 + 40.0 * (count / max_count)
            top_c, left_c, right_c = ISO_PALETTE.get(day["contributionLevel"], ISO_PALETTE["FIRST_QUARTILE"])
            top_pts = f"{x:.1f},{y-h:.1f} {x+dx:.1f},{y+dy-h:.1f} {x:.1f},{y+2*dy-h:.1f} {x-dx:.1f},{y+dy-h:.1f}"
            left_pts = f"{x-dx:.1f},{y+dy-h:.1f} {x:.1f},{y+2*dy-h:.1f} {x:.1f},{y+2*dy:.1f} {x-dx:.1f},{y+dy:.1f}"
            right_pts = f"{x:.1f},{y+2*dy-h:.1f} {x+dx:.1f},{y+dy-h:.1f} {x+dx:.1f},{y+dy:.1f} {x:.1f},{y+2*dy:.1f}"
            delay = 0.25 + active_idx * 0.06
            active_idx += 1
            blocks.append(
                f'<polygon points="{pts}" fill="{left_c}" stroke="#21262d" stroke-width="0.6" />'
                f'<g class="pop" style="transform-origin: {x:.1f}px {y+2*dy:.1f}px; animation-delay: {delay:.2f}s;">'
                f'<polygon points="{left_pts}" fill="{left_c}" />'
                f'<polygon points="{right_pts}" fill="{right_c}" />'
                f'<polygon points="{top_pts}" fill="{top_c}" />'
                f'</g>'
            )
    grid_svg = "\n    ".join(blocks)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 250" width="840" height="250">
  <style>
    @keyframes popUp {{
      0% {{ transform: scaleY(0); opacity: 0; }}
      100% {{ transform: scaleY(1); opacity: 1; }}
    }}
    .pop {{
      animation: popUp 0.55s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
  </style>
  <rect x="1" y="1" width="838" height="248" rx="10" fill="#11161f" stroke="#21262d" stroke-width="1.5" />
  <text x="28" y="42" font-family="'Courier New', Consolas, monospace" font-size="15" font-weight="bold" letter-spacing="1.5" fill="#39d353">&gt; ACTIVITY</text>
  <g>
    {grid_svg}
  </g>
  <text x="488" y="80" font-family="'Courier New', Consolas, monospace" font-size="11" letter-spacing="1.2" fill="#8b949e">CURRENT STREAK</text>
  <text x="488" y="106" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="22" font-weight="800" fill="#ffffff">{cur_streak} days</text>
  <text x="488" y="138" font-family="'Courier New', Consolas, monospace" font-size="11" letter-spacing="1.2" fill="#8b949e">BEST STREAK</text>
  <text x="488" y="164" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="22" font-weight="800" fill="#ffffff">{best_streak} days</text>
  <text x="488" y="196" font-family="'Courier New', Consolas, monospace" font-size="11" letter-spacing="1.2" fill="#8b949e">THIS YEAR</text>
  <text x="488" y="222" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="22" font-weight="800" fill="#ffffff">{total_year}</text>
  <text x="664" y="80" font-family="'Courier New', Consolas, monospace" font-size="11" letter-spacing="1.2" fill="#8b949e">ACTIVE DAYS</text>
  <text x="664" y="106" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="22" font-weight="800" fill="#39d353">{active_days} days</text>
  <text x="664" y="138" font-family="'Courier New', Consolas, monospace" font-size="11" letter-spacing="1.2" fill="#8b949e">BUSIEST DAY</text>
  <text x="664" y="164" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif" font-size="22" font-weight="800" fill="#39d353">{busiest_day}</text>
</svg>
"""


def main() -> None:
    token = os.environ["GITHUB_TOKEN"]
    login = os.environ.get("GITHUB_USERNAME", "shashank022002")
    user = api_request("https://api.github.com/graphql", token, {"query": QUERY, "variables": {"login": login}})["data"]["user"]

    name = user.get("name") or login
    repos = user["repositories"]["nodes"]
    stars = sum(r["stargazerCount"] for r in repos)
    langs = list(
        dict.fromkeys(
            e["node"]["name"]
            for r in repos
            for e in (r.get("languages") or {}).get("edges") or []
        )
    )
    contribs = user["contributionsCollection"]
    total_commits = contribs["totalCommitContributions"] + contribs["restrictedContributionsCount"]
    cal = contribs["contributionCalendar"]
    cur_streak, best_streak = compute_streaks(cal["weeks"])
    public_repos = [r for r in repos if not r.get("isPrivate")]
    top_repos = public_repos[:4]
    commits = extract_commits(public_repos)
    avatar_uri = fetch_avatar_data_uri(user.get("avatarUrl", ""))
    ver = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")

    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "banner.svg").write_text(render_banner(name, commits, langs), encoding="utf-8")
    (ASSETS / "about.svg").write_text(
        render_about(name, user.get("bio") or (f"Working on {top_repos[0]['name']} right now." if top_repos else ""), user["followers"]["totalCount"], user["repositories"]["totalCount"], stars, avatar_uri),
        encoding="utf-8",
    )
    (ASSETS / "stats.svg").write_text(
        render_stats(total_commits, contribs["totalPullRequestContributions"], user["repositories"]["totalCount"], stars, best_streak),
        encoding="utf-8",
    )
    (ASSETS / "activity.svg").write_text(
        render_activity(cal["weeks"], cur_streak, best_streak, cal["totalContributions"]),
        encoding="utf-8",
    )

    (ASSETS / "projects.svg").write_text(render_projects(top_repos), encoding="utf-8")

    readme = f"""<p align="center">
  <img src="./assets/banner.svg?v={ver}" alt="{html.escape(name)} - Pixel Studio" width="100%" />
</p>

The monitor scrolls my latest commits; the shelf holds a book for each language I write.

<p align="center">
  <img src="./assets/about.svg?v={ver}" alt="About {html.escape(name)}" width="100%" />
</p>

<p align="center">
  <img src="./assets/stats.svg?v={ver}" alt="GitHub Stats" width="100%" />
</p>

<p align="center">
  <img src="./assets/projects.svg?v={ver}" alt="Projects" width="100%" />
</p>

<p align="center">
  <img src="./assets/activity.svg?v={ver}" alt="Activity" width="100%" />
</p>
"""
    (ROOT / "README.md").write_text(readme, encoding="utf-8")


if __name__ == "__main__":
    main()
