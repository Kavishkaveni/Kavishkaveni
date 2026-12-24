"""Builds the animated SVG cards for the GitHub profile README.

Run by .github/workflows/profile-cards.yml every day. Needs GITHUB_TOKEN.
Local run without a token: python profile/scripts/generate.py --empty
"""
import argparse
import base64
import datetime as dt
import html
import json
import math
import os
import random
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "profile"
ICONS = json.loads((PROFILE / "scripts" / "icons.json").read_text(encoding="utf-8"))

SANS = "'Segoe UI Variable Display','Segoe UI',Inter,-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"
MONO = "'JetBrains Mono','Cascadia Code',Consolas,'SFMono-Regular',Menlo,'DejaVu Sans Mono',monospace"
BG = "#0f1115"
LINE = "#262a31"
TEXT = "#f0efe9"
MUTED = "#8b919a"
DIM = "#5b616b"
ORANGE = "#ff8a3d"
YELLOW = "#ffd166"
GREEN = "#7ee2a8"
PINK = "#ff9eb5"
PURPLE = "#b9a6ff"
BLUE = "#6cb6ff"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def fmt(n):
    if n is None:
        return "—"
    if n >= 10000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return f"{n:,}"


def fetch(username, token):
    body = json.dumps({"query": QUERY, "variables": {"login": username}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read())
    if data.get("errors"):
        raise SystemExit(f"GitHub API error: {data['errors']}")
    u = data["data"]["user"]
    repos = [n for n in u["repositories"]["nodes"] if n["name"].lower() != username.lower()]
    langs = {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            prev = langs.get(name, [e["node"]["color"] or "#8b949e", 0])
            prev[1] += e["size"]
            langs[name] = prev
    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"])
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return {
        "followers": u["followers"]["totalCount"],
        "public_repos": len(repos),
        "stars": sum(r["stargazerCount"] for r in repos),
        "repo_stars": {r["name"]: r["stargazerCount"] for r in repos},
        "contrib_year": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "contributed_to": u["repositoriesContributedTo"]["totalCount"],
        "created_at": u["createdAt"],
        "days": days,
        "languages": sorted(((k, v[0], v[1]) for k, v in langs.items()), key=lambda x: -x[2]),
    }


def demo_data():
    rnd = random.Random(7)
    today = dt.date(2026, 12, 24)
    start = today - dt.timedelta(days=370)
    days = []
    for i in range(371):
        d = start + dt.timedelta(days=i)
        busy = 0.15 if i < 200 else 0.55
        c = rnd.choice([1, 1, 2, 3, 4, 6, 9]) if rnd.random() < busy else 0
        days.append((d.isoformat(), c))
    return {
        "followers": 12, "public_repos": 6, "stars": 9,
        "repo_stars": {"mini-banking-api": 3, "fraud-detection-api": 4},
        "contrib_year": sum(c for _, c in days), "commits": 214, "prs": 6, "issues": 3,
        "contributed_to": 4, "created_at": "2025-07-01T00:00:00Z", "days": days,
        "languages": [("Python", "#3572A5", 520000), ("C#", "#178600", 310000),
                      ("Dart", "#00B4AB", 240000), ("Rust", "#dea584", 150000),
                      ("TypeScript", "#3178c6", 90000), ("HTML", "#e34c26", 40000),
                      ("Dockerfile", "#384d54", 8000)],
    }


# ---------- shared pieces ----------

def svg_open(w, h, title, extra_css=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{esc(title)}">\n<title>{esc(title)}</title>\n'
        f"<style>\n.s{{font-family:{SANS}}}.m{{font-family:{MONO}}}\n{extra_css}\n</style>\n"
    )


def frame(w, h, title=None, tag=None):
    out = f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="18" fill="{BG}" stroke="{LINE}"/>\n'
    if title:
        out += f'<text x="28" y="44" class="s" font-size="19" font-weight="700" fill="{TEXT}">{esc(title)}</text>\n'
    if tag:
        out += (f'<text x="{w - 28}" y="42" class="m" font-size="10" letter-spacing="1.5" '
                f'text-anchor="end" fill="{DIM}">{esc(tag)}</text>\n')
    return out


def icon(name, size, x, y, color=None):
    ic = ICONS[name]
    fill = color or "#" + ic["hex"]
    k = size / 24
    return (f'<g transform="translate({x - size / 2:.2f},{y - size / 2:.2f}) scale({k:.4f})">'
            f'<path d="{ic["path"]}" fill="{fill}"/></g>')


def light_hex(name):
    h = ICONS[name]["hex"]
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    if 0.299 * r + 0.587 * g + 0.114 * b < 70:
        return "#e8e6e1"
    return "#" + h


def wrap(text, width_px, size):
    per = max(8, int(width_px / (size * 0.53)))
    lines, cur = [], ""
    for word in text.split():
        if len(cur) + len(word) + 1 > per and cur:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines


# ---------- 01 header ----------

def card_header(cfg, st):
    W, H = 1000, 400
    cx, cy = 235, 200
    rnd = random.Random(11)
    css = """
.tw{animation:tw 3.2s ease-in-out infinite alternate}
@keyframes tw{0%{opacity:.15}100%{opacity:1}}
.cur{animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.rise{animation:rise .9s ease-out both}
@keyframes rise{0%{opacity:0;transform:translateY(12px)}100%{opacity:1;transform:none}}
.glow{animation:glow 4s ease-in-out infinite alternate}
@keyframes glow{0%{opacity:.35}100%{opacity:.8}}
"""
    out = svg_open(W, H, f"{cfg['name']} header", css)
    out += f"""<defs>
<radialGradient id="hg" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="{ORANGE}" stop-opacity=".35"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></radialGradient>
<linearGradient id="arc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ORANGE}"/><stop offset=".55" stop-color="{YELLOW}"/><stop offset="1" stop-color="{GREEN}"/></linearGradient>
<linearGradient id="av" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a2f38"/><stop offset="1" stop-color="#15181d"/></linearGradient>
<clipPath id="avc"><circle cx="{cx}" cy="{cy}" r="72"/></clipPath>
</defs>
"""
    out += frame(W, H)
    out += f'<circle class="glow" cx="{cx}" cy="{cy}" r="190" fill="url(#hg)"/>\n'
    palette = ["#ece9e2"] * 6 + [ORANGE, ORANGE, YELLOW, GREEN, PURPLE, PINK]
    for _ in range(170):
        a = rnd.random() * math.tau
        r = 82 + abs(rnd.gauss(0, 1)) * 52 + rnd.random() * 20
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        if not (20 < x < 455 and 20 < y < 380):
            continue
        s = rnd.choice([3, 3.5, 4, 5, 6])
        out += (f'<rect class="tw" x="{x:.1f}" y="{y:.1f}" width="{s}" height="{s}" rx="1" '
                f'fill="{rnd.choice(palette)}" style="animation-delay:-{rnd.random() * 3.2:.2f}s"/>\n')
    out += (f'<g><circle cx="{cx}" cy="{cy}" r="112" fill="none" stroke="url(#arc)" stroke-width="3" '
            f'stroke-linecap="round" stroke-dasharray="420 284"/>'
            f'<animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="14s" repeatCount="indefinite"/></g>\n')
    out += (f'<g><circle cx="{cx}" cy="{cy}" r="126" fill="none" stroke="{GREEN}" stroke-opacity=".75" stroke-width="7" '
            f'stroke-dasharray="2 13"/><circle cx="{cx}" cy="{cy}" r="126" fill="none" stroke="{YELLOW}" stroke-width="7" '
            f'stroke-dasharray="2 70" stroke-dashoffset="20"/>'
            f'<animateTransform attributeName="transform" type="rotate" from="360 {cx} {cy}" to="0 {cx} {cy}" dur="40s" repeatCount="indefinite"/></g>\n')
    avatar = None
    if cfg.get("avatar"):
        base = ROOT / cfg["avatar"]
        for cand in (base, base.with_suffix(".jpg"), base.with_suffix(".jpeg"), base.with_suffix(".png")):
            if cand.is_file():
                avatar = cand
                break
    if avatar:
        mime = "image/png" if avatar.suffix.lower() == ".png" else "image/jpeg"
        b64 = base64.b64encode(avatar.read_bytes()).decode()
        out += (f'<circle cx="{cx}" cy="{cy}" r="76" fill="{BG}" stroke="{ORANGE}" stroke-opacity=".6" stroke-width="2"/>'
                f'<image href="data:{mime};base64,{b64}" x="{cx - 72}" y="{cy - 72}" width="144" height="144" '
                f'preserveAspectRatio="xMidYMid slice" clip-path="url(#avc)"/>\n')
    else:
        out += (f'<circle cx="{cx}" cy="{cy}" r="72" fill="url(#av)" stroke="{ORANGE}" stroke-opacity=".6" stroke-width="2"/>'
                f'<text x="{cx}" y="{cy + 22}" text-anchor="middle" class="s" font-size="64" font-weight="800" '
                f'fill="{TEXT}">{esc(cfg["name"][0])}</text>\n')
    orbit = cfg.get("orbit_icons", [])
    R = 160
    path = f"M{cx},{cy - R} a{R},{R} 0 1,1 0,{2 * R} a{R},{R} 0 1,1 0,-{2 * R}"
    for i, name in enumerate(orbit):
        begin = -i * 36 / max(1, len(orbit))
        out += (f'<g opacity="0"><set attributeName="opacity" to="1" begin="0s"/><circle r="17" fill="#181b21" stroke="#30353e"/>{icon(name, 18, 0, 0, light_hex(name))}'
                f'<animateMotion dur="36s" repeatCount="indefinite" begin="{begin:.2f}s" path="{path}"/></g>\n')

    x0 = 485
    out += (f'<g class="rise"><text x="{x0}" y="92" class="m" font-size="13" fill="{MUTED}">~/github '
            f'<tspan fill="{GREEN}">$</tspan> whoami</text></g>\n')
    name_size = 40 if len(cfg["name"]) <= 20 else 34
    out += (f'<g class="rise" style="animation-delay:.15s"><text x="{x0}" y="142" class="s" font-size="{name_size}" '
            f'font-weight="800" fill="{TEXT}" letter-spacing="-.5">{esc(cfg["name"])}</text></g>\n')
    out += typing_lines(cfg["roles"], x0, 186, 19, YELLOW)
    info = [("pin", cfg.get("location")), ("work", cfg.get("work")), ("bolt", cfg.get("learning"))]
    y = 226
    for kind, text in info:
        if not text:
            continue
        out += f'<g class="rise" style="animation-delay:.35s">{mini_icon(kind, x0 + 7, y - 5)}'
        out += f'<text x="{x0 + 24}" y="{y}" class="s" font-size="14" fill="#c9ccd1">{esc(text)}</text></g>\n'
        y += 27
    out += f'<line x1="{x0}" y1="{y + 2}" x2="{W - 40}" y2="{y + 2}" stroke="{LINE}"/>\n'
    nums = [("followers", st and st["followers"]), ("public repos", st and st["public_repos"]),
            ("stars", st and st["stars"]), ("contributions / yr", st and st["contrib_year"])]
    nx = x0
    for i, (label, val) in enumerate(nums):
        out += (f'<g class="rise" style="animation-delay:{.5 + i * .12:.2f}s">'
                f'<text x="{nx}" y="{y + 46}" class="s" font-size="28" font-weight="800" fill="{TEXT}">{fmt(val)}</text>'
                f'<text x="{nx}" y="{y + 64}" class="m" font-size="10" fill="{DIM}">{label}</text></g>\n')
        nx += 105 if i < 2 else 90
    return out + "</svg>\n"


def mini_icon(kind, x, y):
    if kind == "pin":
        return (f'<path transform="translate({x - 6},{y - 8})" d="M6 0a6 6 0 0 0-6 6c0 4.5 6 10 6 10s6-5.5 6-10a6 6 0 0 0-6-6zm0 8.2A2.2 2.2 0 1 1 6 3.8a2.2 2.2 0 0 1 0 4.4z" fill="{ORANGE}"/>')
    if kind == "work":
        return (f'<g transform="translate({x - 7},{y - 6})" fill="none" stroke="{YELLOW}" stroke-width="1.6">'
                f'<rect x="0" y="3" width="14" height="10" rx="2"/><path d="M4.5 3V1h5v2"/></g>')
    return f'<path transform="translate({x - 5},{y - 8})" d="M6 0 0 9h4l-1 7 7-10H6z" fill="{GREEN}"/>'


def typing_lines(lines, x, y, size, color):
    cw = size * 0.6
    per = 4.0
    total = per * len(lines)
    step = 0.055
    out = ""
    cursor = {0.0: 0.0}
    for i, text in enumerate(lines):
        n = len(text)
        t0 = i * per
        pts = [(0.0, 0.0)]
        for k in range(1, n + 1):
            pts.append((t0 + k * step, k * cw))
        t_erase = t0 + per - 0.6
        for k in range(n - 1, -1, -1):
            pts.append((t_erase + (n - k) * 0.012, k * cw))
        clean = []
        for t, v in pts:
            if clean and t <= clean[-1][0]:
                continue
            clean.append((t, v))
        for t, v in clean[1:]:
            cursor[round(t, 3)] = v
        kt = ";".join(f"{t / total:.4f}" for t, _ in clean)
        vals = ";".join(f"{v:.1f}" for _, v in clean)
        base_w = n * cw if i == 0 else 0
        out += (f'<clipPath id="ty{i}"><rect x="{x}" y="{y - size}" height="{size + 8}" width="{base_w:.1f}">'
                f'<animate attributeName="width" dur="{total}s" repeatCount="indefinite" calcMode="discrete" '
                f'keyTimes="{kt}" values="{vals}"/></rect></clipPath>\n'
                f'<text x="{x}" y="{y}" class="m" font-size="{size}" fill="{color}" textLength="{n * cw:.1f}" '
                f'lengthAdjust="spacingAndGlyphs" clip-path="url(#ty{i})">{esc(text)}</text>\n')
    keys = sorted(cursor)
    kt = ";".join(f"{t / total:.4f}" for t in keys)
    vals = ";".join(f"{x + cursor[t] + 2:.1f}" for t in keys)
    out += (f'<rect class="cur" x="{x + len(lines[0]) * cw + 2:.1f}" y="{y - size + 2}" width="{size * 0.55:.1f}" height="{size + 3}" fill="{ORANGE}">'
            f'<animate attributeName="x" dur="{total}s" repeatCount="indefinite" calcMode="discrete" '
            f'keyTimes="{kt}" values="{vals}"/></rect>\n')
    return out


# ---------- 02 about (chat) ----------

def card_about(cfg, st):
    W = 1000
    msgs = cfg["about"]
    size = 14.5
    bubbles = []
    y = 104
    for who, text in msgs:
        lines = wrap(text, 520, size)
        w = max(len(l) for l in lines) * size * 0.53 + 34
        h = len(lines) * 21 + 20
        bubbles.append((who, lines, w, h, y))
        y += h + 12
    H = y + 26
    n = len(bubbles)
    cycle = 3.0 + n * 1.6 + 6
    css = f".hd{{animation:pulse 2s ease-in-out infinite}}@keyframes pulse{{50%{{opacity:.35}}}}\n"
    for i in range(n):
        a = (1.0 + i * 1.6) / cycle * 100
        b = a + 4
        css += (f".b{i}{{animation:b{i} {cycle:.1f}s ease-out infinite}}"
                f"@keyframes b{i}{{0%,{a:.1f}%{{opacity:0;transform:translateY(10px)}}"
                f"{b:.1f}%,94%{{opacity:1;transform:none}}100%{{opacity:0}}}}\n")
    out = svg_open(W, H, "About me", css)
    out += frame(W, H)
    out += (f'<circle cx="52" cy="50" r="20" fill="#20242b" stroke="{ORANGE}" stroke-opacity=".7"/>'
            f'<text x="52" y="57" text-anchor="middle" class="s" font-size="18" font-weight="800" fill="{TEXT}">{esc(cfg["name"][0])}</text>'
            f'<circle class="hd" cx="67" cy="64" r="5" fill="{GREEN}" stroke="{BG}" stroke-width="2"/>'
            f'<text x="84" y="47" class="s" font-size="15" font-weight="700" fill="{TEXT}">{esc(cfg["name"])}</text>'
            f'<text x="84" y="66" class="m" font-size="11" fill="{GREEN}">online · probably shipping a microservice</text>'
            f'<text x="{W - 28}" y="52" text-anchor="end" class="m" font-size="10" letter-spacing="1.5" fill="{DIM}">ABOUT ME</text>'
            f'<line x1="20" y1="84" x2="{W - 20}" y2="84" stroke="{LINE}"/>\n')
    for i, (who, lines, w, h, by) in enumerate(bubbles):
        if who == "them":
            bx, fill, tc = W - 36 - w, ORANGE, "#1a1208"
        else:
            bx, fill, tc = 36, "#1d2128", "#e6e4de"
        out += f'<g class="b{i}"><rect x="{bx:.1f}" y="{by}" width="{w:.1f}" height="{h}" rx="16" fill="{fill}"/>'
        for j, line in enumerate(lines):
            out += (f'<text x="{bx + 17:.1f}" y="{by + 25 + j * 21}" class="s" font-size="{size}" '
                    f'font-weight="{600 if who == "them" else 400}" fill="{tc}">{esc(line)}</text>')
        out += "</g>\n"
    return out + "</svg>\n"


# ---------- 03 tech stack ----------

def card_stack(cfg, st):
    W = 1000
    rows = cfg["stack"]
    row_h = 168
    H = 70 + row_h * len(rows) + 10
    total = sum(len(r["icons"]) for r in rows)
    out = svg_open(W, H, "Tech stack", ".lab{letter-spacing:2px}")
    out += """<defs>
<radialGradient id="marble" cx="38%" cy="32%" r="70%"><stop offset="0" stop-color="#ffffff"/><stop offset=".6" stop-color="#ebe7df"/><stop offset="1" stop-color="#b9b3a8"/></radialGradient>
"""
    for i, r in enumerate(rows):
        out += (f'<radialGradient id="rg{i}"><stop offset="0" stop-color="{r["color"]}" stop-opacity=".35"/>'
                f'<stop offset="1" stop-color="{r["color"]}" stop-opacity="0"/></radialGradient>\n')
    out += "</defs>\n"
    out += frame(W, H, "Tech Stack", f"{total} TOOLS · ALWAYS SPINNING")
    rx, ry = 400, 42
    for i, r in enumerate(rows):
        c = 70 + row_h * i + 92
        out += (f'<text x="{W / 2}" y="{c - 62}" text-anchor="middle" class="m lab" font-size="11" '
                f'fill="{r["color"]}">{esc(r["label"])}</text>\n')
        out += f'<ellipse cx="{W / 2}" cy="{c}" rx="150" ry="16" fill="url(#rg{i})"/>\n'
        out += (f'<ellipse cx="{W / 2}" cy="{c}" rx="{rx}" ry="{ry}" fill="none" stroke="{r["color"]}" '
                f'stroke-opacity=".35" stroke-dasharray="2 6"/>\n')
        path = f"M{W / 2},{c - ry} A{rx},{ry} 0 1,1 {W / 2},{c + ry} A{rx},{ry} 0 1,1 {W / 2},{c - ry}"
        names = r["icons"]
        dur = 38 + i * 6
        for k, name in enumerate(names):
            begin = -k * dur / len(names)
            out += (f'<g opacity="0"><set attributeName="opacity" to="1" begin="0s"/><g><ellipse cx="0" cy="27" rx="18" ry="4" fill="#000" opacity=".45"/>'
                    f'<circle r="24" fill="url(#marble)"/>{icon(name, 26, 0, 0)}'
                    f'<animateTransform attributeName="transform" type="scale" values=".55;1.08;.55" keyTimes="0;.5;1" '
                    f'dur="{dur}s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values=".55;1;.55" keyTimes="0;.5;1" dur="{dur}s" '
                    f'begin="{begin:.2f}s" repeatCount="indefinite"/></g>'
                    f'<animateMotion dur="{dur}s" begin="{begin:.2f}s" repeatCount="indefinite" path="{path}"/></g>\n')
        legend = "  ·  ".join(ICONS[n]["title"] for n in names)
        out += (f'<text x="{W / 2}" y="{c + 74}" text-anchor="middle" class="m" font-size="10.5" '
                f'fill="{DIM}">{esc(legend)}</text>\n')
    return out + "</svg>\n"


# ---------- 04 stats ----------

def rank_of(st):
    def exp_cdf(x):
        return 1 - 2 ** -x

    def log_cdf(x):
        return x / (1 + x)

    parts = [(2, exp_cdf(st["commits"] / 250)), (3, exp_cdf(st["prs"] / 50)),
             (1, exp_cdf(st["issues"] / 25)), (4, log_cdf(st["stars"] / 50)),
             (1, log_cdf(st["followers"] / 10))]
    score = 1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts)
    levels = ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]
    for t, lv in zip([1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100], levels):
        if score * 100 <= t:
            return lv, score * 100
    return "C", 100


def card_stats(cfg, st):
    W, H = 495, 320
    first = cfg["name"].split()[0]
    out = svg_open(W, H, "GitHub stats",
                   ".fi{animation:fi .6s ease-out both}@keyframes fi{0%{opacity:0}100%{opacity:1}}")
    out += """<defs><radialGradient id="coin" cx="40%" cy="35%" r="70%"><stop offset="0" stop-color="#ffe9a8"/><stop offset=".55" stop-color="#f6c04e"/><stop offset="1" stop-color="#d98a1c"/></radialGradient></defs>\n"""
    out += frame(W, H, f"{first}'s GitHub Stats")
    items = [("Stars", st and st["stars"], YELLOW, "#a3802c", "#6d5620"),
             ("Commits", st and st["commits"], ORANGE, "#a0501f", "#6b3514"),
             ("PRs", st and st["prs"], GREEN, "#4f8f63", "#355f43"),
             ("Issues", st and st["issues"], PINK, "#a05a6b", "#6e3e4a"),
             ("Contrib.", st and st["contributed_to"], PURPLE, "#6f63a0", "#4b436d")]
    base = 262
    mx = max([v or 0 for _, v, *_ in items] + [1])
    x = 36
    out += f'<path d="M24 {base} L300 {base} L318 {base - 12} L42 {base - 12}Z" fill="#171a20"/>\n'
    for i, (label, v, top, front, side) in enumerate(items):
        hgt = 10 if not v else 14 + 136 * math.sqrt(v / mx)
        bw, d = 34, 11
        out += f'<g transform="translate({x},{base})"><g>'
        out += (f'<rect x="0" y="{-hgt:.1f}" width="{bw}" height="{hgt:.1f}" fill="{front}"/>'
                f'<path d="M{bw} {-hgt:.1f} l{d} -{d} v{hgt:.1f} l-{d} {d}Z" fill="{side}"/>'
                f'<path d="M0 {-hgt:.1f} l{d} -{d} h{bw} l-{d} {d}Z" fill="{top}"/>')
        dl = .2 + i * .15
        dur = dl + 1.1
        out += (f'<animateTransform attributeName="transform" type="scale" values="1 0;1 0;1 1.04;1 1" '
                f'keyTimes="0;{dl / dur:.3f};{(dl + .85) / dur:.3f};1" dur="{dur:.2f}s" fill="freeze"/></g>')
        out += (f'<text class="fi s" style="animation-delay:{1 + i * .15:.2f}s" x="{bw / 2 + 5}" y="{-hgt - 18:.1f}" '
                f'text-anchor="middle" font-size="14" font-weight="800" fill="{TEXT}">{fmt(v)}</text>')
        out += (f'<text x="{bw / 2}" y="22" text-anchor="middle" class="m" font-size="10" fill="{MUTED}">{label}</text></g>\n')
        x += 54
    cx, cy = 400, 150
    lv, pct = rank_of(st) if st else ("?", None)
    out += f'<ellipse cx="{cx}" cy="{cy + 78}" rx="44" ry="8" fill="#000" opacity=".5"/>\n'
    out += (f'<g transform="translate({cx},{cy})"><g><circle r="56" fill="url(#coin)"/>'
            f'<circle r="45" fill="none" stroke="#a8670f" stroke-opacity=".55" stroke-width="2"/>'
            f'<text y="{13 if len(lv) == 1 else 11}" text-anchor="middle" class="s" font-size="{40 if len(lv) == 1 else 32}" font-weight="800" fill="#2b1a05">{lv}</text>'
            f'<animateTransform attributeName="transform" type="scale" values="1 1;1 1;.06 1;1 1" keyTimes="0;.8;.9;1" '
            f'dur="6s" repeatCount="indefinite"/></g></g>\n')
    out += (f'<text x="{cx}" y="{cy + 102}" text-anchor="middle" class="m" font-size="10" letter-spacing="2" '
            f'fill="{DIM}">GITHUB RANK</text>\n')
    if pct is not None:
        out += (f'<text x="{cx}" y="{cy + 118}" text-anchor="middle" class="m" font-size="10" '
                f'fill="{MUTED}">top {max(1, round(pct))}%</text>\n')
    return out + "</svg>\n"


# ---------- 05 languages ----------

def card_languages(cfg, st):
    W, H = 495, 320
    langs = (st or {}).get("languages") or []
    total = sum(b for *_, b in langs) or 1
    top = langs[:7]
    out = svg_open(W, H, "Most used languages",
                   ".fi{animation:fi .6s ease-out both}@keyframes fi{0%{opacity:0;transform:translateX(8px)}100%{opacity:1;transform:none}}"
                   "")
    out += frame(W, H, "Most Used Languages")
    cx, cy, r, sw = 150, 178, 74, 38
    circ = 2 * math.pi * r
    if not top:
        out += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#22262d" stroke-width="{sw}"/>'
        out += (f'<text x="{cx}" y="{cy + 5}" text-anchor="middle" class="s" font-size="14" fill="{MUTED}">soon</text>'
                f'<text x="300" y="{cy}" class="m" font-size="11" fill="{MUTED}">Refreshes after the first run</text>')
        return out + "</svg>\n"
    segs = []
    acc = 0.0
    for name, color, b in top:
        frac = b / total
        segs.append((name, color, frac, acc))
        acc += frac
    if acc < 0.999:
        segs.append(("Other", "#4a4f57", 1 - acc, acc))

    def ring(dy, dark):
        g = f'<g transform="rotate(-90 {cx} {cy + dy})">'
        for i, (name, color, frac, start) in enumerate(segs):
            ln = max(frac * circ - 1.5, 0.5)
            col = shade(color, 0.55) if dark else color
            g += (f'<circle cx="{cx}" cy="{cy + dy}" r="{r}" fill="none" stroke="{col}" stroke-width="{sw}" '
                  f'stroke-dasharray="{ln:.2f} {circ:.2f}" stroke-dashoffset="{-start * circ:.2f}">'
                  f'<animate attributeName="stroke-dasharray" values="0 {circ:.2f};0 {circ:.2f};{ln:.2f} {circ:.2f}" '
                  f'keyTimes="0;{(.2 + start * 1.4) / (.9 + start * 1.4):.3f};1" dur="{.9 + start * 1.4:.2f}s" fill="freeze"/></circle>')
        return g + "</g>"

    out += f'<g transform="translate(0,{cy}) scale(1,.62) translate(0,-{cy})">'
    out += ring(22, True) + ring(0, False)
    out += "</g>\n"
    out += f'<ellipse cx="{cx}" cy="{cy}" rx="{r - sw / 2 - 1}" ry="{(r - sw / 2 - 1) * .62:.1f}" fill="#0b0d10"/>\n'
    out += (f'<text x="{cx}" y="{cy + 6}" text-anchor="middle" class="s" font-size="17" font-weight="800" '
            f'fill="{TEXT}">{len(langs)} lang{"s" if len(langs) != 1 else ""}</text>\n')
    y = 92
    for i, (name, color, b) in enumerate(top):
        out += (f'<g class="fi" style="animation-delay:{.4 + i * .12:.2f}s"><rect x="290" y="{y - 10}" width="11" height="11" rx="2" fill="{color}"/>'
                f'<text x="310" y="{y}" class="s" font-size="13" font-weight="600" fill="#dcdad4">{esc(name)}</text>'
                f'<text x="{W - 30}" y="{y}" text-anchor="end" class="m" font-size="11" fill="{MUTED}">{b / total * 100:.1f}%</text></g>\n')
        y += 28
    return out + "</svg>\n"


def shade(hexcol, k):
    h = hexcol.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (int(r * k), int(g * k), int(b * k))


# ---------- 06 streak ----------

def streaks(days):
    today = dt.date.fromisoformat(days[-1][0]) if days else None
    cur, best, run, best_end = 0, 0, 0, None
    for d, c in days:
        run = run + 1 if c else 0
        if run > best:
            best, best_end = run, d
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1
    while i >= 0 and days[i][1] > 0:
        cur += 1
        i -= 1
    best_start = None
    if best_end:
        best_start = (dt.date.fromisoformat(best_end) - dt.timedelta(days=best - 1)).isoformat()
    return cur, best, best_start, best_end, today


def short(d):
    return dt.date.fromisoformat(d).strftime("%b %d, %Y") if d else ""


def card_streak(cfg, st):
    W, H = 1000, 210
    css = (".fl{animation:fl 1.4s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:center bottom}"
           "@keyframes fl{0%{transform:scale(1,1)}100%{transform:scale(.9,1.08)}}"
           ".fi{animation:fi .8s ease-out both}@keyframes fi{0%{opacity:0;transform:translateY(10px)}100%{opacity:1;transform:none}}")
    out = svg_open(W, H, "Contribution streak", css)
    out += frame(W, H)
    days = (st or {}).get("days") or []
    cur, best, bs, be, today = streaks(days) if days else (None, None, None, None, None)
    total = st and st["contrib_year"]
    sub1 = f"{short(days[0][0])} – Present" if days else "last 12 months"
    out += (f'<g class="fi"><text x="180" y="112" text-anchor="middle" class="s" font-size="44" font-weight="800" fill="{TEXT}">{fmt(total)}</text>'
            f'<text x="180" y="142" text-anchor="middle" class="s" font-size="15" font-weight="700" fill="#dcdad4">Total Contributions</text>'
            f'<text x="180" y="163" text-anchor="middle" class="m" font-size="10" fill="{DIM}">{esc(sub1)}</text></g>\n')
    out += f'<line x1="335" y1="40" x2="335" y2="170" stroke="{LINE}"/><line x1="665" y1="40" x2="665" y2="170" stroke="{LINE}"/>\n'
    r, ry = 42, 104
    circ = 2 * math.pi * r
    frac = min(1.0, (cur or 0) / 30)
    out += f'<circle cx="500" cy="{ry}" r="{r}" fill="none" stroke="#22262d" stroke-width="6"/>\n'
    out += (f'<circle cx="500" cy="{ry}" r="{r}" fill="none" stroke="{ORANGE}" stroke-width="6" stroke-linecap="round" '
            f'transform="rotate(-90 500 {ry})" stroke-dasharray="{frac * circ:.1f} {circ:.1f}">'
            f'<animate attributeName="stroke-dasharray" values="0 {circ:.1f};{frac * circ:.1f} {circ:.1f}" dur="1.4s" fill="freeze"/></circle>\n'
            f'<circle cx="500" cy="{ry - r}" r="17" fill="{BG}"/>\n')
    out += (f'<g transform="translate(0,-29)"><g class="fl"><path d="M500 46c-9 11-16 18-16 29a16 16 0 0 0 32 0c0-6-3-11-6-15-1 5-4 8-7 8 2-8 0-15-3-22z" fill="{ORANGE}"/>'
            f'<path d="M500 66c-4 5-7 8-7 13a7 7 0 0 0 14 0c0-4-3-8-7-13z" fill="{YELLOW}"/></g></g>\n')
    out += (f'<text x="500" y="{ry + 13}" text-anchor="middle" class="s" font-size="36" font-weight="800" fill="{TEXT}">{fmt(cur)}</text>'
            f'<text x="500" y="176" text-anchor="middle" class="s" font-size="15" font-weight="700" fill="{ORANGE}">Current Streak</text>\n')
    tip = "start one today" if cur == 0 else ("days in a row" if cur else "")
    out += f'<text x="500" y="194" text-anchor="middle" class="m" font-size="10" fill="{DIM}">{tip}</text>\n'
    sub3 = f"{short(bs)} – {short(be)}" if best else "in the last 12 months"
    out += (f'<g class="fi" style="animation-delay:.3s"><text x="820" y="112" text-anchor="middle" class="s" font-size="44" font-weight="800" fill="{TEXT}">{fmt(best)}</text>'
            f'<text x="820" y="142" text-anchor="middle" class="s" font-size="15" font-weight="700" fill="#dcdad4">Longest Streak</text>'
            f'<text x="820" y="163" text-anchor="middle" class="m" font-size="10" fill="{DIM}">{esc(sub3)}</text></g>\n')
    return out + "</svg>\n"


# ---------- 07 contribution graph ----------

LEVEL_COLORS = ["#1b1f25", "#2b4a2e", "#3f7a45", "#7ed69a", YELLOW, ORANGE]


def levels_for(days):
    vals = sorted(c for _, c in days if c > 0)
    if not vals:
        return lambda c: 0
    q = [vals[int(len(vals) * f) - 1 if int(len(vals) * f) > 0 else 0] for f in (.25, .5, .75, .92)]

    def lv(c):
        if c <= 0:
            return 0
        for i, t in enumerate(q):
            if c <= t:
                return i + 1
        return 5
    return lv


def card_graph(cfg, st):
    W, H = 1000, 290
    days = (st or {}).get("days") or []
    if not days:
        start = dt.date.today() - dt.timedelta(days=364)
        start -= dt.timedelta(days=(start.weekday() + 1) % 7)
        days = [((start + dt.timedelta(days=i)).isoformat(), 0) for i in range(371)]
    lv = levels_for(days)
    cell, gap = 12.8, 3.6
    first = dt.date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7
    ncols = (len(days) + offset + 6) // 7
    x0, y0 = (W - ncols * (cell + gap)) / 2 + 14, 100
    css = (".c{animation:drop .7s cubic-bezier(.2,.9,.3,1.2) both}"
           "@keyframes drop{0%{opacity:0;transform:translateY(-90px)}100%{opacity:1;transform:none}}"
           ".scan{animation:scan 7s linear infinite}@keyframes scan{0%{transform:translateX(0)}100%{transform:translateX(" + f"{ncols * (cell + gap):.0f}" + "px)}}")
    total = st and st["contrib_year"]
    title = f"{fmt(total)} contributions in the last year" if st else "Contributions in the last year"
    out = svg_open(W, H, "Contribution graph", css)
    out += f"""<defs><linearGradient id="sc" x1="0" x2="1"><stop offset="0" stop-color="{YELLOW}" stop-opacity="0"/><stop offset="1" stop-color="{YELLOW}" stop-opacity=".22"/></linearGradient>
<clipPath id="gc"><rect x="{x0 - 4}" y="{y0 - 4}" width="{ncols * (cell + gap) + 4:.0f}" height="{7 * (cell + gap) + 4:.0f}"/></clipPath></defs>\n"""
    out += frame(W, H, title, "CONTRIBUTION RAIN")
    last_month = None
    for i, (d, c) in enumerate(days):
        k = i + offset
        col, row = divmod(k, 7)
        x = x0 + col * (cell + gap)
        y = y0 + row * (cell + gap)
        date = dt.date.fromisoformat(d)
        if row == 0 or i == 0:
            if date.month != last_month and col < ncols - 2 and (date.day <= 7 or i == 0 and date.day < 20):
                out += (f'<text x="{x:.1f}" y="{y0 - 14}" class="m" font-size="10" fill="{MUTED}">{date.strftime("%b")}</text>\n')
                last_month = date.month
        delay = col * 0.035 + row * 0.02
        out += (f'<rect class="c" style="animation-delay:{delay:.2f}s" x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" '
                f'rx="3" fill="{LEVEL_COLORS[lv(c)]}"><title>{d}: {c}</title></rect>\n')
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out += (f'<text x="{x0 - 10}" y="{y0 + row * (cell + gap) + 10:.1f}" text-anchor="end" class="m" '
                f'font-size="9.5" fill="{DIM}">{name}</text>\n')
    out += (f'<g clip-path="url(#gc)"><rect class="scan" x="{x0 - 60}" y="{y0 - 4}" width="60" '
            f'height="{7 * (cell + gap) + 4:.0f}" fill="url(#sc)"/></g>\n')
    ly = y0 + 7 * (cell + gap) + 30
    out += (f'<text x="28" y="{ly + 10}" class="m" font-size="10" fill="{DIM}">every square is a day, '
            f'and the brighter it glows, the busier that day was</text>\n')
    lx = W - 190
    out += f'<text x="{lx - 8}" y="{ly + 10}" text-anchor="end" class="m" font-size="10" fill="{DIM}">Less</text>'
    for i, col in enumerate(LEVEL_COLORS):
        out += f'<rect x="{lx + i * 17}" y="{ly}" width="12" height="12" rx="3" fill="{col}"/>'
    out += f'<text x="{lx + 6 * 17 + 4}" y="{ly + 10}" class="m" font-size="10" fill="{DIM}">More</text>\n'
    return out + "</svg>\n"


# ---------- 08 activity ----------

def card_activity(cfg, st):
    W, H = 1000, 330
    days = ((st or {}).get("days") or [])[-60:]
    if not days:
        today = dt.date.today()
        days = [((today - dt.timedelta(days=59 - i)).isoformat(), 0) for i in range(60)]
    css = (".ln{animation:draw 2.4s ease-out .3s both}"
           "@keyframes draw{0%{stroke-dasharray:1 1;stroke-dashoffset:1}100%{stroke-dasharray:1 1;stroke-dashoffset:0}}"
           ".ar{animation:fa 1.4s ease-out 1.2s both}@keyframes fa{0%{opacity:0}100%{opacity:1}}"
           ".pk{animation:fa .6s ease-out 2.4s both}")
    out = svg_open(W, H, "Contribution activity", css)
    out += f"""<defs><linearGradient id="af" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ORANGE}" stop-opacity=".75"/><stop offset="1" stop-color="{ORANGE}" stop-opacity=".05"/></linearGradient>
<linearGradient id="ab" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{YELLOW}" stop-opacity=".45"/><stop offset="1" stop-color="{YELLOW}" stop-opacity=".02"/></linearGradient></defs>\n"""
    out += frame(W, H, "Contribution Activity", "LAST 60 DAYS")
    left, right, top, bottom = 60, 940, 112, 272
    mx = max([c for _, c in days] + [1])
    ticks = sorted({0, max(1, round(mx / 4)), max(1, round(mx / 2)), round(mx * 3 / 4), mx})
    for t in ticks:
        y = bottom - t / mx * (bottom - top)
        out += (f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="#22262d" stroke-dasharray="2 5"/>'
                f'<text x="{right + 14}" y="{y + 4:.1f}" class="m" font-size="10" fill="{DIM}">{t}</text>\n')
    step = (right - left) / (len(days) - 1)
    pts = [(left + i * step, bottom - c / mx * (bottom - top)) for i, (_, c) in enumerate(days)]
    line = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = line + f" L{right},{bottom} L{left},{bottom}Z"
    dx, dy = 10, -7
    back = "M" + " L".join(f"{x + dx:.1f},{y + dy:.1f}" for x, y in pts) + f" L{right + dx},{bottom + dy} L{left + dx},{bottom + dy}Z"
    out += f'<path d="M{left},{bottom} L{right},{bottom} L{right + dx},{bottom + dy} L{left + dx},{bottom + dy}Z" fill="#191c22"/>\n'
    out += f'<path class="ar" d="{back}" fill="url(#ab)"/>\n'
    out += f'<path class="ar" d="{area}" fill="url(#af)"/>\n'
    out += f'<path class="ln" pathLength="1" d="{line}" fill="none" stroke="{YELLOW}" stroke-width="2.2" stroke-linejoin="round"/>\n'
    for i, (d, _) in enumerate(days):
        if i % 7 == 0:
            out += (f'<text x="{pts[i][0]:.1f}" y="{bottom + 24}" text-anchor="middle" class="m" font-size="10" '
                    f'fill="{DIM}">{dt.date.fromisoformat(d).strftime("%d %b")}</text>\n')
    pi = max(range(len(days)), key=lambda i: days[i][1])
    if days[pi][1] > 0:
        px, py = pts[pi]
        out += (f'<g class="pk"><line x1="{px:.1f}" y1="{py - 8:.1f}" x2="{px:.1f}" y2="{py - 26:.1f}" stroke="{TEXT}"/>'
                f'<rect x="{px - 38:.1f}" y="{py - 50:.1f}" width="76" height="24" rx="6" fill="{TEXT}"/>'
                f'<text x="{px:.1f}" y="{py - 34:.1f}" text-anchor="middle" class="m" font-size="11" fill="#111">peak · {days[pi][1]}</text>'
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{ORANGE}" stroke="{TEXT}" stroke-width="2"/></g>\n')
    else:
        out += (f'<text x="{(left + right) / 2}" y="{(top + bottom) / 2}" text-anchor="middle" class="s" font-size="14" '
                f'fill="{MUTED}">Your next commit draws the first peak</text>\n')
    return out + "</svg>\n"


# ---------- 09 trophies ----------

TIERS = ["C", "B", "A", "AA", "AAA", "S", "SS", "SSS"]
TROPHY_SPECS = [
    ("Commits", "commits", [1, 10, 50, 100, 200, 500, 1000, 2000]),
    ("Stars", "stars", [1, 5, 10, 30, 50, 100, 200, 500]),
    ("Pull Requests", "prs", [1, 5, 10, 20, 50, 100, 200, 500]),
    ("Repositories", "public_repos", [1, 5, 10, 20, 30, 50, 80, 100]),
    ("Followers", "followers", [1, 5, 10, 20, 50, 100, 200, 500]),
    ("On GitHub", "years", [0, 1, 2, 3, 4, 5, 7, 10]),
]


def tier(value, th):
    idx = -1
    for i, t in enumerate(th):
        if value >= t:
            idx = i
    nxt = th[idx + 1] if idx + 1 < len(th) else None
    prev = th[idx] if idx >= 0 else 0
    prog = 1.0 if nxt is None else (value - prev) / max(1e-9, nxt - prev)
    return idx, max(0.04, min(1, prog))


def card_trophies(cfg, st):
    W, H = 1000, 330
    css = (".sh{animation:sh 4.5s ease-in-out infinite}@keyframes sh{0%,55%{transform:translateX(-70px)}85%,100%{transform:translateX(80px)}}"
           ".bm{animation:bm 3s ease-in-out infinite alternate}@keyframes bm{0%{opacity:.35}100%{opacity:.9}}"
           ".pg{animation:pg 1.4s ease-out both;transform-box:fill-box;transform-origin:left center}@keyframes pg{0%{transform:scaleX(0)}100%{transform:scaleX(1)}}")
    out = svg_open(W, H, "Trophy cabinet", css)
    out += """<defs>
<linearGradient id="gold" x1="0" x2="1"><stop offset="0" stop-color="#b98516"/><stop offset=".45" stop-color="#ffe08a"/><stop offset="1" stop-color="#c38b16"/></linearGradient>
<linearGradient id="silver" x1="0" x2="1"><stop offset="0" stop-color="#8d9096"/><stop offset=".45" stop-color="#f4f5f7"/><stop offset="1" stop-color="#9a9da3"/></linearGradient>
<linearGradient id="bronze" x1="0" x2="1"><stop offset="0" stop-color="#8a4f2c"/><stop offset=".45" stop-color="#f1b48c"/><stop offset="1" stop-color="#94562f"/></linearGradient>
<linearGradient id="locked" x1="0" x2="1"><stop offset="0" stop-color="#2a2e35"/><stop offset=".5" stop-color="#3a3f47"/><stop offset="1" stop-color="#2a2e35"/></linearGradient>
<linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3c4" stop-opacity=".22"/><stop offset="1" stop-color="#fff3c4" stop-opacity="0"/></linearGradient>
<linearGradient id="shine" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".7"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
</defs>
"""
    out += frame(W, H, "Trophy Cabinet", "AUTO-RANKED DAILY")
    years = 0
    if st:
        created = dt.datetime.fromisoformat(st["created_at"].replace("Z", "+00:00")).date()
        years = (dt.date.today() - created).days / 365.25
        specs = TROPHY_SPECS
    if st:
        earned = [s for s in TROPHY_SPECS if tier(years if s[1] == "years" else st[s[1]], s[2])[0] >= 0]
        specs = earned or TROPHY_SPECS
    n = len(specs)
    gapx = (W - 80) / n
    for i, (label, key, th) in enumerate(specs):
        cx = 40 + gapx * i + gapx / 2
        val = years if key == "years" else (st[key] if st else 0)
        idx, prog = tier(val, th) if st else (-1, 0.04)
        if key == "years" and st:
            shown = f"{int(years)} yr{'s' if int(years) != 1 else ''}" if years >= 1 else f"{max(1, int(years * 12))} mo"
        else:
            shown = fmt(val) if st else "—"
        if idx < 0:
            grad, letter, lc = "locked", "?", "#6b7079"
        elif idx >= 5:
            grad, letter, lc = "gold", TIERS[idx], "#6b4a08"
        elif idx >= 2:
            grad, letter, lc = "silver", TIERS[idx], "#55585e"
        else:
            grad, letter, lc = "bronze", TIERS[idx], "#5b2f15"
        out += f'<g transform="translate({cx:.1f},0)">'
        out += f'<path class="bm" style="animation-delay:{i * .4:.1f}s" d="M-20 70 L20 70 L46 220 L-46 220Z" fill="url(#beam)"/>'
        cup = ("M-38 92 H38 C38 140 22 160 0 164 C-22 160 -38 140 -38 92Z")
        out += f'<clipPath id="cup{i}"><path d="{cup}"/></clipPath>'
        out += (f'<path d="M-36 102 C-58 100 -58 134 -26 140" fill="none" stroke="url(#{grad})" stroke-width="7"/>'
                f'<path d="M36 102 C58 100 58 134 26 140" fill="none" stroke="url(#{grad})" stroke-width="7"/>'
                f'<path d="{cup}" fill="url(#{grad})"/>'
                f'<ellipse cx="0" cy="92" rx="38" ry="7" fill="url(#{grad})" stroke="#00000033"/>'
                f'<ellipse cx="0" cy="92" rx="30" ry="4.5" fill="#00000040"/>'
                f'<rect x="-6" y="163" width="12" height="20" fill="url(#{grad})"/>'
                f'<path d="M-26 196 L26 196 L20 182 L-20 182Z" fill="url(#{grad})"/>'
                f'<text y="{132 if len(letter) < 3 else 130}" text-anchor="middle" class="s" font-size="{20 if len(letter) < 3 else 16}" '
                f'font-weight="800" fill="{lc}" fill-opacity=".85">{letter}</text>')
        if idx >= 0:
            out += (f'<g clip-path="url(#cup{i})"><g transform="skewX(-15)"><rect class="sh" style="animation-delay:{i * .5:.1f}s" x="-10" y="86" '
                    f'width="26" height="82" fill="url(#shine)"/></g></g>')
        out += (f'<path d="M-56 206 L56 206 L62 198 L-50 198Z" fill="#23272e"/>'
                f'<rect x="-56" y="206" width="112" height="50" rx="2" fill="#191c22"/>'
                f'<text y="227" text-anchor="middle" class="s" font-size="13" font-weight="700" fill="{TEXT}">{label}</text>'
                f'<text y="246" text-anchor="middle" class="m" font-size="11" fill="{YELLOW if idx >= 0 else DIM}">{shown}</text>')
        out += (f'<rect x="-34" y="272" width="68" height="4" rx="2" fill="#23272e"/>'
                f'<rect class="pg" style="animation-delay:{.3 + i * .12:.2f}s" x="-34" y="272" '
                f'width="{68 * prog:.1f}" height="4" rx="2" fill="{YELLOW if idx >= 5 else ("#d8dade" if idx >= 2 else ("#e39a6b" if idx >= 0 else "#3a3f47"))}"/>')
        out += "</g>\n"
    out += (f'<text x="{W / 2}" y="312" text-anchor="middle" class="m" font-size="10" fill="{DIM}">'
            f'C · B · A · AA · AAA · S · SS · SSS, and the bar shows the way to the next rank</text>\n')
    return out + "</svg>\n"


# ---------- 10 projects ----------

def card_project(cfg, st, p, index):
    W, H = 495, 250
    c1, c2 = p["colors"]
    ink = "#1b1712"
    css = (".bl{animation:bl 9s ease-in-out infinite alternate}@keyframes bl{0%{transform:translate(0,0)}100%{transform:translate(-40px,26px)}}"
           ".ar{animation:ar 1.8s ease-in-out infinite}@keyframes ar{50%{transform:translate(3px,-3px)}}"
           ".sh{animation:sh 6s ease-in-out infinite}@keyframes sh{0%,70%{transform:translateX(-200px)}100%{transform:translateX(700px)}}"
           ".ic{animation:ic .6s ease-out both}@keyframes ic{0%{opacity:0;transform:translateY(8px)}100%{opacity:1;transform:none}}")
    out = svg_open(W, H, f"{p['title']} project", css)
    out += f"""<defs><linearGradient id="pg{index}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<linearGradient id="ps{index}" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".28"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="pc{index}"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="18"/></clipPath></defs>\n"""
    out += f'<g clip-path="url(#pc{index})"><rect width="{W}" height="{H}" fill="url(#pg{index})"/>'
    out += f'<circle class="bl" cx="{W - 60}" cy="30" r="110" fill="#fff" fill-opacity=".16"/>'
    out += f'<circle class="bl" style="animation-delay:-4s" cx="200" cy="{H + 30}" r="70" fill="#000" fill-opacity=".06"/>'
    out += f'<g transform="skewX(-20)"><rect class="sh" x="0" y="0" width="90" height="{H}" fill="url(#ps{index})"/></g></g>\n'
    out += (f'<g transform="translate(28,30)" fill="none" stroke="{ink}" stroke-width="1.8">'
            f'<path d="M2 2h11a3 3 0 0 1 3 3v15H5a3 3 0 0 1-3-3z"/><path d="M2 17a3 3 0 0 1 3-3h11"/></g>')
    tw = len(p["title"]) * 11.2
    out += (f'<text x="58" y="49" class="s" font-size="20" font-weight="800" fill="{ink}">{esc(p["title"])}</text>'
            f'<rect x="{66 + tw:.0f}" y="34" width="52" height="20" rx="10" fill="none" stroke="{ink}" stroke-opacity=".55"/>'
            f'<text x="{92 + tw:.0f}" y="48" text-anchor="middle" class="m" font-size="10" fill="{ink}">Public</text>\n')
    out += (f'<g class="ar"><circle cx="{W - 44}" cy="44" r="17" fill="{ink}"/>'
            f'<path d="M{W - 50} 50 L{W - 38} 38 M{W - 47} 38 H{W - 38} V47" stroke="{c1}" stroke-width="2.2" fill="none" stroke-linecap="round"/></g>\n')
    for j, line in enumerate(wrap(p["description"], W - 70, 14.5)[:4]):
        out += f'<text x="28" y="{92 + j * 22}" class="s" font-size="14.5" fill="#2b241c">{esc(line)}</text>\n'
    stars = ((st or {}).get("repo_stars") or {}).get(p["repo"])
    lw = len(p["language"]) * 8 + 40
    out += (f'<rect x="24" y="{H - 52}" width="{lw}" height="26" rx="13" fill="{ink}"/>'
            f'<circle cx="40" cy="{H - 39}" r="5" fill="{p["language_color"]}"/>'
            f'<text x="52" y="{H - 35}" class="m" font-size="11.5" fill="#f3efe7">{esc(p["language"])}</text>')
    if stars is not None:
        out += f'<text x="{24 + lw + 12}" y="{H - 34}" class="m" font-size="12" fill="{ink}">★ {stars}</text>'
    icons = p["icons"][:5]
    for k, name in enumerate(icons):
        x = W - 40 - (len(icons) - 1 - k) * 36
        out += (f'<g class="ic" style="animation-delay:{.3 + k * .1:.1f}s"><rect x="{x - 15}" y="{H - 54}" width="30" height="30" rx="8" fill="{ink}"/>'
                f'{icon(name, 16, x, H - 39, light_hex(name))}</g>')
    return out + "\n</svg>\n"


# ---------- 11 footer ----------

def card_footer(cfg, st):
    W, H = 1000, 120
    css = ".wv{animation:wv 6s linear infinite}@keyframes wv{100%{transform:translateX(-200px)}}"
    out = svg_open(W, H, "Thanks for visiting", css)
    waves = ""
    for k, (col, amp, yy, op) in enumerate([(ORANGE, 10, 62, .9), (YELLOW, 7, 70, .6), (GREEN, 5, 78, .45)]):
        d = f"M-200 {yy}"
        for x in range(-200, W + 400, 50):
            d += f" Q{x + 25} {yy - amp if (x // 50) % 2 == 0 else yy + amp} {x + 50} {yy}"
        waves += f'<path class="wv" style="animation-duration:{6 + k * 2}s" d="{d}" fill="none" stroke="{col}" stroke-opacity="{op}" stroke-width="2"/>'
    out += f'<g opacity=".8">{waves}</g>'
    out += (f'<text x="{W / 2}" y="40" text-anchor="middle" class="m" font-size="13" fill="{MUTED}">'
            f'thanks for stopping by, have a great day <tspan fill="{ORANGE}">♥</tspan></text>'
            f'<text x="{W / 2}" y="110" text-anchor="middle" class="m" font-size="10" fill="{DIM}">cards refresh every day with GitHub Actions</text>\n')
    return out + "</svg>\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--empty", action="store_true", help="build with no stats (placeholders)")
    ap.add_argument("--demo", action="store_true", help="build with sample numbers for a preview")
    ap.add_argument("--out", default=str(PROFILE / "cards"))
    args = ap.parse_args()
    cfg = json.loads((PROFILE / "config.json").read_text(encoding="utf-8"))
    if args.demo:
        st = demo_data()
    elif args.empty:
        st = None
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("GITHUB_TOKEN is not set")
        st = fetch(os.environ.get("PROFILE_USER", cfg["username"]), token)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cards = {
        "01-header.svg": card_header(cfg, st),
        "02-about.svg": card_about(cfg, st),
        "03-tech-stack.svg": card_stack(cfg, st),
        "04-stats.svg": card_stats(cfg, st),
        "05-languages.svg": card_languages(cfg, st),
        "06-streak.svg": card_streak(cfg, st),
        "07-contributions.svg": card_graph(cfg, st),
        "08-activity.svg": card_activity(cfg, st),
        "09-trophies.svg": card_trophies(cfg, st),
        "11-footer.svg": card_footer(cfg, st),
    }
    for i, p in enumerate(cfg["projects"]):
        cards[f"10-project-{p['repo']}.svg"] = card_project(cfg, st, p, i)
    for name, svg in cards.items():
        (out / name).write_text(svg, encoding="utf-8")
    print(f"wrote {len(cards)} cards to {out}")


if __name__ == "__main__":
    main()
