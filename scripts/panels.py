"""Modular SVG profile panel & animated hero generator for github.com/mohd-ibrahim-prog.

Generates dark and light theme SVGs using structured configuration from:
  - assets/profile.json  (identity, bio, tiered arsenal, certifications, links)
  - assets/data.json     (GitHub stats snapshot, updated live when GITHUB_TOKEN is set)
  - assets/icons.json    (CC0 Simple Icons vector paths)

Outputs:
  - dark.svg / light.svg                          (1200x640 animated holographic HUD hero)
  - assets/about-{dark,light}.svg
  - assets/arsenal-{dark,light}.svg
  - assets/certs-{dark,light}.svg
  - assets/stats-{dark,light}.svg
  - assets/repo-{1..6}-{dark,light}.svg
  - assets/footer-{dark,light}.svg

Usage:
    python scripts/panels.py [repo_root]
"""
import base64
import json
import math
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timezone
from xml.sax.saxutils import escape as xml_escape

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
ASSETS = os.path.join(ROOT, "assets")
LOGIN = "mohd-ibrahim-prog"

W = 1200
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,'Noto Sans',Helvetica,Arial,sans-serif"
EASE = "cubic-bezier(.16,1,.3,1)"

THEMES = {
    "dark": dict(
        bg0="#02050d", bg1="#081228", panel="#0a142c", tile="#0d1936",
        ink="#f1f6ff", sub="#9cb0cf", faint="#5c6e8c", frame="#1b2d52", hair="#22355c",
        cyan="#00e5ff", blue="#3b82f6", violet="#8b5cf6", green="#10f5a0", amber="#fbbf24", red="#f43f5e",
        glow=1,
        heat=["#101b36", "#0b455a", "#087f9e", "#00b8d9", "#7cf4ff"],
        tier_used="#00e5ff", tier_learning="#3b82f6", tier_explored="#a78bfa",
        shield_a="#00e5ff", shield_b="#3b82f6", shield_c="#8b5cf6",
    ),
    "light": dict(
        bg0="#f4f7fc", bg1="#eaf0fa", panel="#ffffff", tile="#f4f7fc",
        ink="#0b1326", sub="#3b4c68", faint="#7888a4", frame="#cfd8e8", hair="#dfe6f2",
        cyan="#0891b2", blue="#1d4ed8", violet="#6d28d9", green="#047857", amber="#b45309", red="#be123c",
        glow=0,
        heat=["#e7edf5", "#b6e6ef", "#56bfd3", "#0891b2", "#074b5e"],
        tier_used="#0891b2", tier_learning="#1d4ed8", tier_explored="#6d28d9",
        shield_a="#0891b2", shield_b="#1d4ed8", shield_c="#6d28d9",
    ),
}

QUERY = """
query($login:String!){ user(login:$login){
  login createdAt followers{totalCount} following{totalCount}
  pinnedItems(first:6, types:REPOSITORY){ nodes{ ... on Repository{
    name description url stargazerCount forkCount primaryLanguage{name color} } } }
  repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC){
    totalCount nodes{ name stargazerCount
      languages(first:10, orderBy:{field:SIZE,direction:DESC}){ edges{ size node{ name color } } } } }
  contributionsCollection{ contributionCalendar{ totalContributions
    weeks{ contributionDays{ date contributionCount } } } }
}}"""


# ------------------------------------------------------------------ data helpers

def esc(s):
    return xml_escape(str(s), {'"': "&quot;", "'": "&apos;"})


def load_json(path, default=None):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def fetch_live(token, fallback):
    """Fetch live GitHub stats via GraphQL API; preserve curated repo metadata if needed."""
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode("utf-8"),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "mohd-ibrahim-profile-panels",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if res.get("errors"):
        raise RuntimeError(res["errors"][0].get("message", "GraphQL error"))
    u = res["data"]["user"]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        if repo["name"].lower() == LOGIN.lower():
            continue
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            if n in ("Procfile", "Mako"):
                continue
            langs.setdefault(n, [0, e["node"]["color"] or "#8b949e"])
            langs[n][0] += e["size"]
    tot = sum(v[0] for v in langs.values()) or 1
    days = [
        [d["date"], d["contributionCount"]]
        for w in u["contributionsCollection"]["contributionCalendar"]["weeks"]
        for d in w["contributionDays"]
    ]
    # Keep existing curated pinned cards if user has fewer than 3 pinned repos on GitHub
    live_pinned = []
    old_by_name = {p["name"]: p for p in fallback.get("pinned", [])}
    for p in u["pinnedItems"]["nodes"]:
        if not p:
            continue
        old = old_by_name.get(p["name"], {})
        live_pinned.append({
            "name": p["name"],
            "description": p["description"] or old.get("description", "Repository on GitHub."),
            "stars": p["stargazerCount"],
            "forks": p["forkCount"],
            "language": (p["primaryLanguage"] or {}).get("name") or old.get("language", ""),
            "color": (p["primaryLanguage"] or {}).get("color") or old.get("color", "#8b949e"),
            "tag": old.get("tag", "REPOSITORY"),
            "status": old.get("status", "PUBLIC"),
            "tech": old.get("tech", []),
        })
    if len(live_pinned) < 3 and fallback.get("pinned"):
        # Refresh stars/forks on curated list if GitHub pins aren't set yet
        seen_names = {r["name"] for r in u["repositories"]["nodes"]}
        live_stars = {r["name"]: r["stargazerCount"] for r in u["repositories"]["nodes"]}
        pinned = []
        for item in fallback["pinned"]:
            cp = dict(item)
            if cp["name"] in seen_names:
                cp["stars"] = live_stars[cp["name"]]
            pinned.append(cp)
    else:
        pinned = live_pinned

    return {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "login": u["login"],
        "followers": u["followers"]["totalCount"],
        "following": u["following"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "joined": int(u["createdAt"][:4]),
        "contributions": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "active_days": sum(1 for _, c in days if c > 0),
        "days": days,
        "languages": [[n, round(v[0] / tot, 4), v[1]] for n, v in sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]],
        "pinned": pinned,
    }


def compute_streaks(days):
    cur = best = run = 0
    for _, c in days:
        run = run + 1 if c > 0 else 0
        if run > best:
            best = run
    seq = [c for _, c in days]
    if seq and seq[-1] == 0:
        seq = seq[:-1]
    for c in reversed(seq):
        if not c:
            break
        cur += 1
    return cur, best


def compact(n):
    if n is None:
        return "0"
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M"
    if n >= 10_000:
        return f"{n / 1000:.1f}K".replace(".0K", "K")
    return str(n)


def wrap_text(text, max_chars):
    words = (text or "").split()
    lines, cur = [], ""
    for w_ in words:
        if len(cur) + len(w_) + (1 if cur else 0) > max_chars and cur:
            lines.append(cur)
            cur = w_
        else:
            cur = (cur + " " + w_).strip()
    if cur:
        lines.append(cur)
    return lines


def lum(hexc):
    hexc = hexc.lstrip("#")
    if len(hexc) != 6:
        return 0.5
    r, g, b = (int(hexc[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    fn = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * fn(r) + 0.7152 * fn(g) + 0.0722 * fn(b)


def icon_color(t, hexc, theme_name):
    l = lum(hexc)
    if theme_name == "dark" and l < 0.07:
        return t["ink"]
    if theme_name == "light" and l > 0.62:
        return t["ink"]
    return hexc


def chip_width(name, has_icon):
    return round(len(name) * 8.4 + (42 if has_icon else 34), 1)


def image_data_uri(filename):
    path = os.path.join(ASSETS, filename)
    if not os.path.exists(path):
        return ""
    mime = "image/jpeg" if filename.lower().endswith((".jpg", ".jpeg")) else "image/webp"
    with open(path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


# ------------------------------------------------------------------ svg primitives

def T(x, y, s, size, fill, family=MONO, weight=400, extra=""):
    attr = f" {extra}" if extra else ""
    return (
        f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}"{attr}>{esc(s)}</text>'
    )


def svg_head(w, h, title, desc, use_xlink=False):
    xl = ' xmlns:xlink="http://www.w3.org/1999/xlink"' if use_xlink else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg"{xl} viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-labelledby="t d"><title id="t">{esc(title)}</title><desc id="d">{esc(desc)}</desc>'
    )


def base_style():
    return (
        "<style>"
        ".up{opacity:1;animation:in .5s ease-out both}"
        ".in{opacity:1;animation:in .5s ease-out both}"
        f".grow{{transform-box:fill-box;transform-origin:left center;animation:grow .9s {EASE} both}}"
        ".cur{animation:blink 1s steps(1,end) infinite}"
        ".pulse{animation:pulse 2.2s ease-in-out infinite}"
        "@keyframes in{from{opacity:.72}to{opacity:1}}"
        "@keyframes grow{from{transform:scaleX(.08)}to{transform:scaleX(1)}}"
        "@keyframes blink{50%{opacity:0}}"
        "@keyframes pulse{0%,100%{opacity:.45}50%{opacity:1}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        "</style>"
    )


def base_defs(t):
    return (
        "<defs>"
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["bg1"]}"/>'
        f'<stop offset="1" stop-color="{t["bg0"]}"/></linearGradient>'
        f'<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{t["cyan"]}"/>'
        f'<stop offset=".5" stop-color="{t["blue"]}"/><stop offset="1" stop-color="{t["violet"]}"/></linearGradient>'
        f'<linearGradient id="shieldg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["shield_a"]}"/>'
        f'<stop offset=".55" stop-color="{t["shield_b"]}"/><stop offset="1" stop-color="{t["shield_c"]}"/></linearGradient>'
        f'<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">'
        f'<path d="M24 0H0V24" fill="none" stroke="{t["hair"]}" stroke-width=".6"/></pattern>'
        '<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>'
        '<filter id="glow" x="-30%" y="-30%" width="160%" height="160%">'
        '<feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        "</defs>"
    )


def cyber_emblem(t, cx, cy, scale=1.0):
    """Original geometric MI cybersecurity shield monogram."""
    return (
        f'<g transform="translate({cx},{cy}) scale({scale})">'
        f'<polygon points="0,-46 40,-28 36,16 0,46 -36,16 -40,-28" fill="{t["panel"]}" stroke="url(#shieldg)" stroke-width="2.6"/>'
        f'<polygon points="0,-36 30,-22 27,12 0,36 -27,12 -30,-22" fill="none" stroke="{t["cyan"]}" stroke-opacity=".35" stroke-width="1"/>'
        f'<path d="M-19 14V-13L-7 2L5 -13V14" fill="none" stroke="{t["ink"]}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<line x1="15" y1="-13" x2="15" y2="14" stroke="{t["cyan"]}" stroke-width="4" stroke-linecap="round"/>'
        f'<circle cx="15" cy="-21" r="2.6" fill="{t["green"]}"/>'
        "</g>"
    )


def window_frame(t, w, h, title, right=""):
    o = [
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="url(#bg)"/>',
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" fill="url(#grid)" opacity="{0.45 if t["glow"] else 0.55}"/>',
        f'<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="16" fill="none" stroke="{t["frame"]}"/>',
        f'<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="16" fill="none" stroke="url(#accent)" stroke-opacity="{0.42 if t["glow"] else 0.32}"/>',
        f'<line x1="2" y1="46" x2="{w - 2}" y2="46" stroke="{t["frame"]}"/>',
    ]
    for k, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]):
        o.append(f'<circle cx="{24 + k * 16}" cy="24" r="5" fill="{c}"/>')
    o.append(T(84, 29, title, 13.5, t["green"], MONO, 600))
    if right:
        o.append(T(w - 24, 29, right, 11.5, t["faint"], MONO, 700, 'text-anchor="end" letter-spacing="1.1"'))
    # Subtle corner accent ticks
    o.append(f'<path d="M16 1h28M1 16v28M{w - 44} 1h28M{w - 1} 16v28" fill="none" stroke="{t["cyan"]}" stroke-opacity=".55" stroke-width="1.5"/>')
    return "".join(o)


# ------------------------------------------------------------------ hero banner

def build_hero(t, theme_name, profile, data):
    h = 640
    cur_streak, _ = compute_streaks(data.get("days") or [])
    embed_file = "ibrahim-hologram-embed.jpg" if theme_name == "dark" else "ibrahim-hologram-light-embed.jpg"
    bg_file = "hero-bg-dark.jpg" if theme_name == "dark" else "hero-bg-light.jpg"
    uri = image_data_uri(embed_file)
    bg_uri = image_data_uri(bg_file)

    desc = (
        f"Animated cybersecurity hero banner for {profile['name']}: holographic portrait inside rotating radar HUD rings "
        f"over an atmospheric blurred workstation background, with live GitHub stats "
        f"({data['contributions']} contributions in the last year, {data['repos']} public repos)."
    )
    o = [svg_head(W, h, f"{profile['name']} — Cybersecurity Portfolio HUD", desc, use_xlink=True)]
    o.append(
        "<defs>"
        f'<radialGradient id="hbg" cx=".26" cy=".48" r=".95"><stop offset="0" stop-color="{t["bg1"]}"/>'
        f'<stop offset="1" stop-color="{t["bg0"]}"/></radialGradient>'
        f'<radialGradient id="neb0"><stop offset="0" stop-color="{t["cyan"]}" stop-opacity="{0.28 if t["glow"] else 0.14}"/>'
        f'<stop offset="1" stop-color="{t["cyan"]}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="neb1"><stop offset="0" stop-color="{t["violet"]}" stop-opacity="{0.34 if t["glow"] else 0.14}"/>'
        f'<stop offset="1" stop-color="{t["violet"]}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="neb2"><stop offset="0" stop-color="{t["blue"]}" stop-opacity="{0.22 if t["glow"] else 0.08}"/>'
        f'<stop offset="1" stop-color="{t["blue"]}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{t["cyan"]}"/>'
        f'<stop offset=".5" stop-color="{t["violet"]}"/><stop offset="1" stop-color="{t["green"]}"/></linearGradient>'
        f'<linearGradient id="shieldg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["cyan"]}"/>'
        f'<stop offset=".55" stop-color="{t["blue"]}"/><stop offset="1" stop-color="{t["violet"]}"/></linearGradient>'
        f'<linearGradient id="beam" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{t["cyan"]}" stop-opacity="0"/>'
        f'<stop offset=".5" stop-color="{t["cyan"]}" stop-opacity="{0.44 if t["glow"] else 0.28}"/>'
        f'<stop offset="1" stop-color="{t["cyan"]}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="sweep" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{t["green"]}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{t["green"]}" stop-opacity="{0.46 if t["glow"] else 0.22}"/></linearGradient>'
        f'<linearGradient id="rainfade" x1="0" x2="1">'
        f'<stop offset="0" stop-color="#fff" stop-opacity=".85"/>'
        f'<stop offset=".42" stop-color="#fff" stop-opacity=".28"/>'
        f'<stop offset=".68" stop-color="#fff" stop-opacity=".08"/>'
        f'<stop offset="1" stop-color="#fff" stop-opacity=".42"/></linearGradient>'
        '<mask id="rainmask"><rect width="1200" height="640" fill="url(#rainfade)"/></mask>'
        f'<pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">'
        f'<path d="M28 0H0V28" fill="none" stroke="{t["hair"]}" stroke-width=".55"/></pattern>'
        '<clipPath id="portal"><circle cx="284" cy="306" r="160"/></clipPath>'
        '<clipPath id="frame"><rect x="14" y="14" width="1172" height="612" rx="18"/></clipPath>'
        '<clipPath id="tick"><rect x="156" y="572" width="1014" height="36"/></clipPath>'
        '<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="20"/></filter>'
        '<filter id="glow" x="-30%" y="-30%" width="160%" height="160%">'
        '<feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        "</defs>"
    )
    o.append(
        "<style>"
        ".up{opacity:1;animation:in .5s ease-out both}"
        ".in{opacity:1;animation:in .5s ease-out both}"
        ".spin{transform-origin:284px 306px;animation:spin 38s linear infinite}"
        ".spinr{transform-origin:284px 306px;animation:spin 24s linear infinite reverse}"
        ".radar{transform-origin:284px 306px;animation:spin 5.5s linear infinite}"
        ".scanb{animation:scanb 3.4s ease-in-out infinite}"
        ".rain{animation:rain linear infinite}"
        ".tick{animation:tick 32s linear infinite}"
        ".cur{animation:blink 1s steps(1,end) infinite}"
        ".pulse{animation:pulse 2.2s ease-in-out infinite}"
        ".ping{transform-box:fill-box;transform-origin:center;animation:ping 2.2s ease-out infinite}"
        "@keyframes in{from{opacity:.82}to{opacity:1}}"
        "@keyframes spin{to{transform:rotate(360deg)}}"
        "@keyframes scanb{0%,100%{transform:translateY(-150px)}50%{transform:translateY(150px)}}"
        "@keyframes rain{from{transform:translateY(-180px)}to{transform:translateY(760px)}}"
        "@keyframes tick{from{transform:translateX(0)}to{transform:translateX(-50%)}}"
        "@keyframes blink{50%{opacity:0}}"
        "@keyframes pulse{0%,100%{opacity:.4}50%{opacity:1}}"
        "@keyframes ping{0%{transform:scale(1);opacity:.9}80%,100%{transform:scale(2.8);opacity:0}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        "</style>"
    )

    # Outer clipped glass canvas
    o.append('<g clip-path="url(#frame)">')
    o.append(f'<rect x="14" y="14" width="1172" height="612" rx="18" fill="url(#hbg)"/>')
    # Atmospheric softly blurred real workstation background (depth of field, NO duplicate face)
    if bg_uri:
        o.append(
            f'<image x="14" y="14" width="1172" height="612" href="{bg_uri}" xlink:href="{bg_uri}" '
            f'preserveAspectRatio="xMidYMid slice" opacity="{0.68 if t["glow"] else 0.55}"/>'
        )
    # Controlled ambient nebula lighting & subtle vignette
    o.append(f'<circle cx="284" cy="306" r="300" fill="url(#neb0)"/>')
    o.append(f'<circle cx="965" cy="145" r="320" fill="url(#neb1)"/>')
    o.append(f'<circle cx="760" cy="495" r="240" fill="url(#neb2)"/>')
    o.append(f'<rect x="14" y="14" width="1172" height="612" fill="url(#grid)" opacity="{0.36 if t["glow"] else 0.45}"/>')

    # Subtle falling matrix / hex / packet rain (masked behind text for crisp readability)
    o.append('<g mask="url(#rainmask)">')
    rain_cols = [
        (58, "0x4F", 10.5, -1.0), (112, "TCP", 12.2, -5.0), (492, "SYN", 9.8, -2.5),
        (548, "443", 11.4, -6.1), (918, "ACK", 10.2, -3.4), (1046, "DNS", 9.2, -0.8),
        (1112, "LOG", 11.8, -7.2), (1158, "0xA1", 9.6, -2.1),
    ]
    for rx, tok, dur, delay in rain_cols:
        o.append(
            f'<g class="rain" style="animation-duration:{dur}s;animation-delay:{delay}s" opacity="{0.26 if t["glow"] else 0.14}">'
            + T(rx, 0, tok, 10, t["cyan"], MONO, 600)
            + T(rx, 34, "1010", 9, t["green"], MONO, 400)
            + T(rx, 68, "FF", 9, t["violet"], MONO, 400)
            + T(rx, 102, "0110", 9, t["cyan"], MONO, 400)
            + "</g>"
        )
    o.append("</g>")

    # Top glass window bar
    o.append(f'<rect x="14" y="14" width="1172" height="44" fill="{t["bg0"]}" fill-opacity="{0.42 if t["glow"] else 0.55}"/>')
    o.append(f'<line x1="14" y1="58" x2="1186" y2="58" stroke="{t["frame"]}"/>')
    for k, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]):
        o.append(f'<circle cx="{42 + k * 18}" cy="36" r="5" fill="{c}"/>')
    o.append(T(106, 40, f"{profile['prompt']}:~# ./profile --hologram", 13.5, t["green"], MONO, 600))
    # Subtle top-right live status indicator (matching ALMADADALI elegance)
    o.append(f'<circle cx="946" cy="36" r="4" fill="{t["green"]}" class="ping"/>')
    o.append(f'<circle cx="946" cy="36" r="4" fill="{t["green"]}"/>')
    o.append(T(960, 40, profile["status"], 11.5, t["sub"], MONO, 700, 'letter-spacing="1.4"'))

    # ---------------- Left: Atmospheric Holographic Portal (ONLY photo in README!) ----------------
    px, py, pr = 284, 306, 160
    o.append(f'<circle cx="{px}" cy="{py}" r="{pr + 36}" fill="{t["cyan"]}" opacity="{0.18 if t["glow"] else 0.08}" filter="url(#soft)"/>')

    # Clean outer halo rings (sleek Cyber Mind Space aesthetic — not noisy!)
    o.append(f'<circle cx="{px}" cy="{py}" r="{pr + 34}" fill="none" stroke="{t["hair"]}" stroke-width="1" stroke-opacity="0.7"/>')
    o.append(
        f'<g class="spin">'
        f'<circle cx="{px}" cy="{py}" r="{pr + 34}" fill="none" stroke="{t["cyan"]}" stroke-width="2" stroke-dasharray="90 220 65 240"/>'
        f'<circle cx="{px + pr + 34}" cy="{py}" r="4" fill="{t["red"]}"/>'
        f'<circle cx="{px - pr - 34}" cy="{py}" r="3.5" fill="{t["green"]}"/>'
        "</g>"
    )
    o.append(
        f'<g class="spinr" opacity="0.9">'
        f'<circle cx="{px}" cy="{py}" r="{pr + 20}" fill="none" stroke="{t["violet"]}" stroke-width="2" stroke-dasharray="140 160 110 210"/>'
        f'<circle cx="{px}" cy="{py - pr - 20}" r="3.5" fill="{t["cyan"]}"/>'
        "</g>"
    )
    o.append(f'<circle cx="{px}" cy="{py}" r="{pr + 9}" fill="none" stroke="{t["cyan"]}" stroke-opacity="0.35" stroke-width="1" stroke-dasharray="4 8"/>')

    # Sweeping green→cyan radar wedge (inspired directly by ALMADADALI!)
    o.append(
        f'<g class="radar">'
        f'<path d="M{px} {py} L{px} {py - pr - 2} A{pr + 2} {pr + 2} 0 0 1 {px + (pr + 2) * 0.78:.1f} {py - (pr + 2) * 0.62:.1f} Z" fill="url(#sweep)" opacity=".62"/>'
        f'<line x1="{px}" y1="{py}" x2="{px + (pr + 2) * 0.78:.1f}" y2="{py - (pr + 2) * 0.62:.1f}" stroke="{t["green"]}" stroke-width="1.4" stroke-opacity=".75"/>'
        "</g>"
    )

    # Clipped holographic portrait + subtle laser scan beam
    o.append('<g clip-path="url(#portal)">')
    o.append(f'<circle cx="{px}" cy="{py}" r="{pr}" fill="#030816"/>')
    if uri:
        o.append(
            f'<image x="{px - pr}" y="{py - pr}" width="{pr * 2}" height="{pr * 2}" '
            f'href="{uri}" xlink:href="{uri}" preserveAspectRatio="xMidYMid slice"/>'
        )
    # Moving horizontal cyan scan beam
    o.append(
        f'<g class="scanb">'
        f'<rect x="{px - pr}" y="{py - 30}" width="{pr * 2}" height="60" fill="url(#beam)"/>'
        f'<line x1="{px - pr}" y1="{py}" x2="{px + pr}" y2="{py}" stroke="#a5f3fc" stroke-width="2" filter="url(#glow)"/>'
        "</g>"
    )
    # Minimal subtle visual HUD brackets
    o.append(
        f'<g stroke="{t["cyan"]}" stroke-width="1.8" fill="none" class="pulse">'
        f'<path d="M{px - 62} {py - 102}h16M{px - 62} {py - 102}v16"/>'
        f'<path d="M{px + 62} {py - 102}h-16M{px + 62} {py - 102}v16"/>'
        f'<path d="M{px - 62} {py + 16}h16M{px - 62} {py + 16}v-16"/>'
        f'<path d="M{px + 62} {py + 16}h-16M{px + 62} {py + 16}v-16"/>'
        "</g>"
    )
    o.append("</g>")

    o.append(f'<circle cx="{px}" cy="{py}" r="{pr}" fill="none" stroke="{t["cyan"]}" stroke-width="2" stroke-opacity=".88"/>')

    # Compact sleek portal label pill
    o.append(f'<rect x="176" y="498" width="216" height="28" rx="14" fill="{t["panel"]}" fill-opacity="0.86" stroke="{t["frame"]}"/>')
    o.append(f'<circle cx="196" cy="512" r="3.5" fill="{t["green"]}" class="pulse"/>')
    o.append(T(290, 516, "HUD // VISUAL SCAN", 11, t["cyan"], MONO, 700, 'text-anchor="middle" letter-spacing="1.3"'))

    # ---------------- Right: Bold Cyber Mind Space Typography & Live Tiles ----------------
    rx = 532
    # Custom MI brand mark + portfolio eyebrow
    o.append(cyber_emblem(t, rx + 22, 106, 0.42))
    o.append(T(rx + 52, 111, "CYBERSECURITY  ·  PORTFOLIO", 12.5, t["sub"], MONO, 700, 'letter-spacing="2.4"'))

    # Huge punchy display name
    o.append(T(rx, 178, "MOHD IBRAHIM", 56, t["ink"], SANS, 900, 'letter-spacing="1.4"'))
    o.append(f'<rect x="{rx}" y="194" width="180" height="3.5" rx="1.75" fill="url(#accent)"/>')

    # Role subtitle
    o.append(T(rx, 224, "CYBERSECURITY  |  SOC OPERATIONS  |  INFORMATION TECHNOLOGY", 12, t["cyan"], MONO, 700, 'letter-spacing="1.0"'))

    # Iconic 3-line neon tri-color motto (ALMADADALI visual rhythm, Mohd Ibrahim's OWN motto!)
    o.append(
        f'<text x="{rx}" y="272" font-family="{SANS}" font-size="33" font-weight="900" fill="{t["ink"]}">'
        f'<tspan fill="{t["cyan"]}">Learn.</tspan></text>'
    )
    o.append(
        f'<text x="{rx}" y="312" font-family="{SANS}" font-size="33" font-weight="900" fill="{t["ink"]}">'
        f'<tspan fill="{t["violet"]}">Build.</tspan></text>'
    )
    o.append(
        f'<text x="{rx}" y="352" font-family="{SANS}" font-size="33" font-weight="900" fill="{t["ink"]}">'
        f'<tspan fill="{t["green"]}">Secure.</tspan></text>'
    )
    o.append(f'<rect x="{rx + 141}" y="324" width="11" height="29" rx="2" fill="{t["cyan"]}" class="cur"/>')

    # Compact verified academic & focus line
    o.append(T(rx, 392, "B.Tech IT Undergraduate @ IARE", 15.5, t["ink"], SANS, 700))
    o.append(T(rx, 416, "Focus: SOC Operations · Network Security · Threat Detection", 13.5, t["sub"], MONO, 500))

    # 4 sleek translucent glassmorphic live stat tiles (real synced GitHub data)
    hero_tiles = [
        ("s-repos", str(data.get("repos", 0)), "PUBLIC REPOS", "cyan"),
        ("s-contribs", compact(data.get("contributions", 0)), "CONTRIBS · 1Y", "green"),
        ("s-streak", f"{cur_streak}d", "CUR STREAK", "violet"),
        ("s-followers", compact(data.get("followers", 0)), "FOLLOWERS", "blue"),
    ]
    tw, th, gap = 144, 82, 12
    ty = 446
    for k, (tid, val, lab, col) in enumerate(hero_tiles):
        tx = rx + k * (tw + gap)
        c = t[col]
        o.append(
            f'<rect x="{tx}" y="{ty}" width="{tw}" height="{th}" rx="12" fill="{t["panel"]}" fill-opacity="{0.76 if t["glow"] else 0.90}" stroke="{t["frame"]}"/>'
            f'<rect x="{tx}" y="{ty}" width="{tw}" height="3" rx="1.5" fill="{c}"/>'
            f'<circle cx="{tx + tw - 16}" cy="{ty + 18}" r="3" fill="{c}" class="pulse"/>'
            + T(tx + 16, ty + 45, val, 31, t["ink"], SANS, 900, f'id="{tid}" letter-spacing="-.5"')
            + T(tx + 16, ty + 68, lab, 10.8, t["sub"], MONO, 700, 'letter-spacing="1.0"')
        )

    # Bottom glowing ticker bar
    o.append(f'<rect x="14" y="566" width="1172" height="60" fill="{t["bg0"]}" fill-opacity="{0.52 if t["glow"] else 0.65}"/>')
    o.append(f'<line x1="14" y1="566" x2="1186" y2="566" stroke="{t["frame"]}"/>')
    o.append(f'<rect x="34" y="581" width="108" height="26" rx="13" fill="{t["tile"]}" stroke="{t["frame"]}"/>')
    o.append(f'<circle cx="51" cy="594" r="3.5" fill="{t["green"]}" class="pulse"/>')
    o.append(T(95, 598, "LIVE LAB", 10.5, t["green"], MONO, 700, 'text-anchor="middle" letter-spacing="1.2"'))
    ticker_str = profile["ticker"] + profile["ticker"]
    o.append(
        f'<g clip-path="url(#tick)"><g class="tick">'
        + T(164, 598.5, ticker_str, 12.5, t["faint"], MONO, 600, 'letter-spacing="1.4"')
        + "</g></g>"
    )
    o.append("</g>")  # end frame clip

    # Outer crisp gradient border
    o.append(f'<rect x="14.5" y="14.5" width="1171" height="611" rx="18" fill="none" stroke="{t["frame"]}" stroke-width="1.2"/>')
    o.append(f'<rect x="14.5" y="14.5" width="1171" height="611" rx="18" fill="none" stroke="url(#accent)" stroke-opacity="{0.52 if t["glow"] else 0.36}" stroke-width="1.2"/>')
    o.append("</svg>")
    return "".join(o)


# ------------------------------------------------------------------ panels

def panel_about(t, profile):
    h = 508
    desc = " ".join(x for x in profile["about"] if x)
    o = [
        svg_head(W, h, f"About {profile['name']}", desc),
        base_defs(t),
        base_style(),
        window_frame(t, W, h, f"{profile['prompt']}:~$ cat about.md", "PROFILE // UTF-8"),
    ]

    # Right geometric emblem block
    o.append(f'<circle cx="1044" cy="170" r="102" fill="{t["cyan"]}" opacity="{0.13 if t["glow"] else 0.06}" filter="url(#soft)"/>')
    o.append(f'<g class="in" style="animation-delay:.2s">{cyber_emblem(t, 1044, 142, 1.05)}</g>')
    o.append(
        f'<g class="up" style="animation-delay:.35s">'
        + T(1044, 222, "B.TECH IT · IARE", 11.5, t["faint"], MONO, 700, 'text-anchor="middle" letter-spacing="2.2"')
        + T(1044, 248, "CYBERSECURITY", 18.5, t["ink"], SANS, 800, 'text-anchor="middle" letter-spacing="2.0"')
        + T(1044, 272, "SOC & NETWORKING", 12.5, t["cyan"], MONO, 600, 'text-anchor="middle" letter-spacing="1.2"')
        + "</g>"
    )

    # Left bio text (generous large sizing for easy reading on GitHub!)
    y = 84
    o.append(f'<g class="in" style="animation-delay:.1s">' + T(32, y, "# whoami", 14.5, t["faint"], MONO, 600) + "</g>")
    y += 40
    o.append(f'<g class="up" style="animation-delay:.18s">' + T(32, y, profile["name"], 37, t["ink"], SANS, 900, 'letter-spacing="-.4"') + "</g>")
    o.append(f'<rect class="grow" style="animation-delay:.45s" x="32" y="{y + 13}" width="124" height="3.5" rx="1.75" fill="url(#accent)"/>')
    y += 46
    for k, line in enumerate(profile["about"]):
        if line:
            o.append(f'<g class="up" style="animation-delay:{0.3 + k * 0.06:.2f}s">' + T(32, y, line, 17, t["sub"], SANS) + "</g>")
        y += 26 if line else 12

    # Three pillar cards (taller for crisp 16px bullet text)
    bx, by, bw, bh, gap = 24, 318, 376, 166, 12
    for k, p in enumerate(profile["pillars"]):
        x = bx + k * (bw + gap)
        c = t[p["accent"]]
        o.append(
            f'<g class="up" style="animation-delay:{0.7 + k * 0.1:.2f}s">'
            f'<rect x="{x}" y="{by}" width="{bw}" height="{bh}" rx="12" fill="{t["tile"]}" stroke="{t["hair"]}"/>'
            f'<rect x="{x}" y="{by + 16}" width="3.5" height="24" rx="1.75" fill="{c}"/>'
            + T(x + 18, by + 34, f"{p['code']} / {p['title']}", 14, c, MONO, 700, 'letter-spacing="1.4"')
        )
        for j, it in enumerate(p["items"]):
            o.append(T(x + 18, by + 68 + j * 26, "▸", 14, c, MONO, 700) + T(x + 36, by + 68 + j * 26, it, 16, t["ink"], SANS))
        o.append("</g>")

    o.append("</svg>")
    return "".join(o)


def panel_arsenal(t, theme_name, profile, icons):
    groups = profile["arsenal"]
    inner_w = 564
    layouts = []
    total_tools = 0
    for g in groups:
        rows, x, y = [], 0, 0
        for item in g["items"]:
            name, tier = item["name"], item["tier"]
            cw = chip_width(name, name in icons)
            if x + cw > inner_w - 36 and x > 0:
                x, y = 0, y + 40
            rows.append((name, tier, x, y, cw))
            x += cw + 8
            total_tools += 1
        layouts.append((g["title"], g["accent"], rows, y + 34))

    # 3 rows x 2 columns
    row_h = [
        max(layouts[0][3], layouts[1][3]) + 68,
        max(layouts[2][3], layouts[3][3]) + 68,
        max(layouts[4][3], layouts[5][3]) + 68,
    ]
    legend_y = 68
    cards_y0 = 114
    h = cards_y0 + sum(row_h) + 2 * 12 + 24

    desc = "Technical arsenal honestly categorized into Used, Learning, and Explored tiers across OS, Networking, Security, Programming, Cloud, and Development."
    o = [
        svg_head(W, h, "Technical Arsenal", desc),
        base_defs(t),
        base_style(),
        window_frame(t, W, h, f"{profile['prompt']}:~$ cat arsenal.yml", f"{total_tools} TECHNOLOGIES · TIERED"),
    ]

    # Honest proficiency tier legend strip
    o.append(f'<rect x="24" y="{legend_y - 10}" width="{W - 48}" height="36" rx="10" fill="{t["tile"]}" stroke="{t["hair"]}"/>')
    o.append(T(42, legend_y + 12.5, "PROFICIENCY KEY:", 12, t["faint"], MONO, 700, 'letter-spacing="1.2"'))
    lx = 218
    tier_col_map = {
        "used": t["tier_used"],
        "learning": t["tier_learning"],
        "explored": t["tier_explored"],
    }
    for leg in profile["arsenal_legend"]:
        tc = tier_col_map[leg["key"]]
        o.append(
            f'<circle cx="{lx}" cy="{legend_y + 8}" r="4.8" fill="{tc}"/>'
            + T(lx + 12, legend_y + 12.5, leg["label"], 12, tc, MONO, 700, 'letter-spacing="1.0"')
            + T(lx + 12 + len(leg["label"]) * 8.6 + 10, legend_y + 12.5, f"({leg['desc']})", 12, t["sub"], SANS)
        )
        lx += 318

    # Render 2x3 category cards
    for k, (title, accent, rows, _) in enumerate(layouts):
        r_idx = k // 2
        c_idx = k % 2
        gx = 24 + c_idx * (inner_w + 24)
        gy = cards_y0 + sum(row_h[:r_idx]) + r_idx * 12
        bh = row_h[r_idx]
        c = t[accent]
        o.append(
            f'<g class="up" style="animation-delay:{0.08 + k * 0.08:.2f}s">'
            f'<rect x="{gx}" y="{gy}" width="{inner_w}" height="{bh}" rx="12" fill="{t["tile"]}" stroke="{t["hair"]}"/>'
            f'<rect x="{gx}" y="{gy + 15}" width="3.5" height="22" rx="1.75" fill="{c}"/>'
            + T(gx + 18, gy + 31, title, 13.5, c, MONO, 700, 'letter-spacing="1.4"')
            + T(gx + inner_w - 18, gy + 31, f"{len(rows):02d}", 13.5, t["faint"], MONO, 700, 'text-anchor="end"')
        )
        for name, tier, x, y, cw in rows:
            px, py = gx + 18 + x, gy + 48 + y
            tc = tier_col_map.get(tier, c)
            o.append(
                f'<rect x="{px:.1f}" y="{py}" width="{cw:.1f}" height="32" rx="16" '
                f'fill="{t["panel"]}" stroke="{tc}" stroke-opacity="0.45"/>'
            )
            if name in icons:
                ic = icons[name]
                o.append(
                    f'<path transform="translate({px + 10:.1f},{py + 9}) scale(.5833)" d="{ic["p"]}" '
                    f'fill="{icon_color(t, ic["h"], theme_name)}"/>'
                    + T(round(px + 30, 1), py + 21, name, 13.5, t["ink"], MONO, 500)
                )
            else:
                o.append(
                    f'<circle cx="{px + 14:.1f}" cy="{py + 16}" r="3.6" fill="{tc}"/>'
                    + T(round(px + 25, 1), py + 21, name, 13.5, t["ink"], MONO, 500)
                )
        o.append("</g>")

    o.append("</svg>")
    return "".join(o)


def panel_certs(t, profile):
    certs = profile.get("certifications", [])
    cols = 2
    rows_n = math.ceil(len(certs) / cols)
    cw, ch, gap = 570, 112, 12
    h = 68 + rows_n * ch + (rows_n - 1) * gap + 24

    desc = "Certifications, simulations, and learning milestones with honest completion statuses."
    o = [
        svg_head(W, h, "Certifications & Achievements", desc),
        base_defs(t),
        base_style(),
        window_frame(t, W, h, f"{profile['prompt']}:~$ cat credentials.json", f"{len(certs)} ENTRIES"),
    ]
    for k, cert in enumerate(certs):
        x = 24 + (k % cols) * (cw + gap)
        y = 68 + (k // cols) * (ch + gap)
        c = t[cert["accent"]]
        badge_w = max(106, len(cert["status"]) * 8.6 + 24)
        o.append(
            f'<g class="up" style="animation-delay:{0.1 + k * 0.08:.2f}s">'
            f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="12" fill="{t["tile"]}" stroke="{t["hair"]}"/>'
            f'<rect x="{x}" y="{y + 18}" width="3.5" height="{ch - 36}" rx="1.75" fill="{c}"/>'
            + T(x + 20, y + 38, cert["title"], 17, t["ink"], SANS, 700)
            + T(x + 20, y + 66, cert["issuer"], 13.5, t["sub"], MONO, 500)
            + T(x + 20, y + 90, cert.get("note", ""), 12, t["faint"], SANS)
            + f'<rect x="{x + cw - badge_w - 18:.1f}" y="{y + 42}" width="{badge_w:.1f}" height="26" rx="13" '
              f'fill="{c}" fill-opacity="{0.16 if t["glow"] else 0.12}" stroke="{c}" stroke-opacity="0.55"/>'
            + T(round(x + cw - badge_w / 2 - 18, 1), y + 59, cert["status"], 10.5, c, MONO, 700, 'text-anchor="middle" letter-spacing="1.0"')
            + "</g>"
        )
    o.append("</svg>")
    return "".join(o)


def panel_stats(t, profile, data):
    h = 508
    days = data.get("days") or []
    cur, best = compute_streaks(days) if days else (0, 0)
    active_days = data.get("active_days") or sum(1 for _, c in days if c > 0)

    tiles = [
        (compact(data.get("contributions", 0)), "CONTRIBUTIONS · 1Y", "cyan"),
        (str(active_days), "ACTIVE DAYS · 1Y", "green"),
        (f"{cur}d", "CURRENT STREAK", "blue"),
        (f"{best}d", "LONGEST STREAK", "violet"),
        (str(data.get("repos", 0)), "PUBLIC REPOS", "cyan"),
        (compact(data.get("followers", 0)), "FOLLOWERS", "amber"),
        (compact(data.get("stars", 0)), "TOTAL STARS", "amber"),
        (str(data.get("joined", "2026")), "MEMBER SINCE", "green"),
    ]
    desc = "; ".join(f"{v} {lab.lower()}" for v, lab, _ in tiles)
    o = [
        svg_head(W, h, f"{profile['name']} GitHub Statistics", desc),
        base_defs(t),
        base_style(),
        window_frame(t, W, h, f"{profile['prompt']}:~$ ./stats --live", f"SYNCED {data.get('updated', '')} · GITHUB"),
    ]

    tw_, th, gap, x0, y0 = 279, 96, 12, 24, 66
    for k, (val, lab, col) in enumerate(tiles):
        x = x0 + (k % 4) * (tw_ + gap)
        y = y0 + (k // 4) * (th + gap)
        c = t[col]
        o.append(
            f'<g class="up" style="animation-delay:{0.08 + k * 0.06:.2f}s">'
            f'<rect x="{x}" y="{y}" width="{tw_}" height="{th}" rx="11" fill="{t["tile"]}" stroke="{t["hair"]}"/>'
            f'<rect x="{x}" y="{y}" width="{tw_}" height="3" rx="1.5" fill="{c}"/>'
            f'<circle cx="{x + tw_ - 18}" cy="{y + 20}" r="3.5" fill="{c}"/>'
            + T(x + 20, y + 55, val, 38, t["ink"], SANS, 900, 'letter-spacing="-.8"')
            + T(x + 20, y + 79, lab, 11.5, t["sub"], MONO, 700, 'letter-spacing="1.2"')
            + "</g>"
        )

    # Contribution heatmap (12 months)
    hy = y0 + 2 * th + gap + 36
    o.append(T(24, hy, "CONTRIBUTION CALENDAR · LAST 12 MONTHS", 12, t["faint"], MONO, 700, 'letter-spacing="1.4"'))
    cell, cg = 12, 3
    gx, gy = 24, hy + 18
    if days:
        mx = max(c for _, c in days) or 1
        first = date.fromisoformat(days[0][0])
        off = (first.weekday() + 1) % 7
        months_drawn = set()
        for i, (ds, cnt) in enumerate(days):
            idx = i + off
            col, row = idx // 7, idx % 7
            if col >= 53:
                continue
            lvl = 0 if cnt == 0 else min(4, 1 + int(3 * cnt / mx + 0.45) if cnt < mx else 4)
            x, y = gx + col * (cell + cg), gy + row * (cell + cg)
            o.append(
                f'<rect class="in" style="animation-delay:{0.3 + col * 0.01:.2f}s" x="{x}" y="{y}" '
                f'width="{cell}" height="{cell}" rx="2.5" fill="{t["heat"][lvl]}"/>'
            )
            dd = date.fromisoformat(ds)
            if dd.day <= 7 and row == 0 and (dd.year, dd.month) not in months_drawn:
                months_drawn.add((dd.year, dd.month))
                o.append(T(x, gy + 7 * (cell + cg) + 16, dd.strftime("%b").upper(), 9, t["faint"], MONO, 600))
    else:
        for col in range(53):
            for row in range(7):
                o.append(
                    f'<rect x="{gx + col * (cell + cg)}" y="{gy + row * (cell + cg)}" width="{cell}" '
                    f'height="{cell}" rx="2.5" fill="{t["heat"][0]}"/>'
                )

    # Heatmap legend
    lgx = gx + 53 * (cell + cg) - 122
    lgy = gy + 7 * (cell + cg) + 34
    o.append(T(lgx - 36, lgy + 9, "Less", 9.5, t["faint"], MONO, 500))
    for i, hc in enumerate(t["heat"]):
        o.append(f'<rect x="{lgx + i * 15}" y="{lgy}" width="11" height="11" rx="2" fill="{hc}"/>')
    o.append(T(lgx + 80, lgy + 9, "More", 9.5, t["faint"], MONO, 500))

    # Top Languages panel
    lx, lw = 846, 330
    o.append(T(lx, hy, "TOP LANGUAGES (PUBLIC REPOS)", 12, t["faint"], MONO, 700, 'letter-spacing="1.2"'))
    langs = data.get("languages") or []
    if langs:
        tot_share = sum(s for _, s, _ in langs) or 1.0
        o.append(f'<clipPath id="lbar"><rect x="{lx}" y="{gy}" width="{lw}" height="12" rx="6"/></clipPath><g clip-path="url(#lbar)">')
        bx = lx
        for k, (n, share, col) in enumerate(langs):
            wv = lw * (share / tot_share)
            o.append(
                f'<rect x="{bx:.1f}" '
                f'y="{gy}" width="{wv + 0.6:.1f}" height="12" fill="{col}"/>'
            )
            bx += wv
        o.append("</g>")
        for k, (n, share, col) in enumerate(langs[:6]):
            x = lx + (k % 2) * 168
            y = gy + 44 + (k // 2) * 28
            o.append(
                f'<g class="in" style="animation-delay:{0.6 + k * 0.07:.2f}s">'
                f'<circle cx="{x + 5}" cy="{y - 4}" r="5" fill="{col}"/>'
                + T(x + 16, y, n, 14, t["ink"], SANS, 600)
                + T(x + 158, y, f"{share * 100:.1f}%", 13, t["sub"], MONO, 500, 'text-anchor="end"')
                + "</g>"
            )
    else:
        o.append(f'<rect x="{lx}" y="{gy}" width="{lw}" height="12" rx="6" fill="{t["heat"][0]}"/>')
        o.append(T(lx, gy + 42, "No language data yet.", 12.5, t["faint"]))

    o.append("</svg>")
    return "".join(o)


def panel_repo_card(t, r, k):
    w, h = 586, 236
    accent_col = [t["cyan"], t["blue"], t["green"], t["violet"]][k % 4]
    desc_lines = wrap_text(r.get("description") or "Repository on GitHub.", 62)[:3]
    o = [
        svg_head(w, h, f"{r['name']}", f"{r['name']}: {r.get('description', '')}"),
        base_defs(t),
        base_style(),
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="14" fill="url(#bg)"/>',
        f'<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="14" fill="none" stroke="{t["frame"]}"/>',
        f'<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="14" fill="none" stroke="url(#accent)" stroke-opacity="{0.36 if t["glow"] else 0.25}"/>',
        f'<rect x="1" y="22" width="3.5" height="44" rx="1.75" fill="{accent_col}"/>',
    ]

    o.append(
        f'<g class="in">'
        + T(24, 34, f"~/repos/{k + 1:02d}  ·  {r.get('tag', 'PROJECT')}", 11.5, accent_col, MONO, 700, 'letter-spacing="1.0"')
        + T(w - 24, 34, r.get("status", "PUBLIC"), 11, t["green"], MONO, 700, 'text-anchor="end" letter-spacing="1.2"')
        + "</g>"
    )
    o.append(f'<g class="up" style="animation-delay:.08s">' + T(24, 68, r["name"], 24, t["ink"], SANS, 800, 'letter-spacing="-.3"') + "</g>")
    for j, line in enumerate(desc_lines):
        o.append(f'<g class="up" style="animation-delay:{0.16 + j * 0.06:.2f}s">' + T(24, 98 + j * 21, line, 15, t["sub"], SANS) + "</g>")

    # Tech pills row (if provided)
    tx = 24
    for tech in (r.get("tech") or [])[:4]:
        pw = len(tech) * 7.8 + 20
        o.append(
            f'<rect x="{tx}" y="162" width="{pw:.1f}" height="24" rx="12" fill="{t["tile"]}" stroke="{t["hair"]}"/>'
            + T(round(tx + pw / 2, 1), 178, tech, 11.2, t["sub"], MONO, 600, 'text-anchor="middle"')
        )
        tx += pw + 7

    fy = h - 18
    o.append(f'<line x1="24" y1="{fy - 22}" x2="{w - 24}" y2="{fy - 22}" stroke="{t["hair"]}"/>')
    x = 24
    if r.get("language"):
        o.append(
            f'<circle cx="{x + 5}" cy="{fy - 4.5}" r="5" fill="{r.get("color", accent_col)}"/>'
            + T(x + 16, fy, r["language"], 13, t["ink"], SANS, 600)
        )
        x += 36 + len(r["language"]) * 8.2
    o.append(T(x, fy, f"★ {r.get('stars', 0)}", 12.5, t["amber"], MONO, 700))
    o.append(T(x + 56, fy, f"⑂ {r.get('forks', 0)}", 12.5, t["sub"], MONO, 700))
    o.append(T(w - 24, fy, "INSPECT →", 11.5, t["cyan"], MONO, 700, 'text-anchor="end" letter-spacing="1.4"'))
    o.append("</svg>")
    return "".join(o)


def panel_snake(t, profile, data):
    """Custom animated GitHub contribution snake panel (100% real data, GitHub SVG-safe CSS animation)."""
    h = 312
    days = data.get("days") or []
    cur, best = compute_streaks(days) if days else (0, 0)
    active_days = data.get("active_days") or sum(1 for _, c in days if c > 0)
    total_c = data.get("contributions", sum(c for _, c in days))

    cols, rows = 53, 7
    cell, gap = 16, 5
    step = cell + gap
    grid_w = cols * step - gap
    gx = (W - grid_w) // 2
    gy = 76

    desc = (
        f"Animated neon contribution snake gliding across {profile['name']}'s real 12-month GitHub "
        f"contribution graph ({total_c} contributions, {active_days} active days, {cur}-day current streak)."
    )
    o = [svg_head(W, h, "Animated Contribution Snake", desc)]
    o.append(
        "<defs>"
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["bg1"]}"/>'
        f'<stop offset="1" stop-color="{t["bg0"]}"/></linearGradient>'
        f'<linearGradient id="accent" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{t["cyan"]}"/>'
        f'<stop offset=".5" stop-color="{t["violet"]}"/><stop offset="1" stop-color="{t["green"]}"/></linearGradient>'
        f'<linearGradient id="snakeg" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0" stop-color="{t["cyan"]}"/>'
        f'<stop offset=".5" stop-color="{t["green"]}"/>'
        f'<stop offset="1" stop-color="{t["violet"]}"/></linearGradient>'
        f'<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">'
        f'<path d="M24 0H0V24" fill="none" stroke="{t["hair"]}" stroke-width=".6"/></pattern>'
        '<filter id="sglow" x="-20%" y="-20%" width="140%" height="140%">'
        '<feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        "</defs>"
    )

    # Serpentine path weaving smoothly across all 7 rows of the 53-col grid
    pts = []
    total_len = 0.0
    for r in range(rows):
        yc = gy + r * step + cell / 2.0
        x_start = gx + cell / 2.0
        x_end = gx + (cols - 1) * step + cell / 2.0
        if r % 2 == 0:
            p0, p1 = (x_start, yc), (x_end, yc)
        else:
            p0, p1 = (x_end, yc), (x_start, yc)
        if not pts:
            pts.append(f"M {p0[0]:.1f} {p0[1]:.1f}")
        else:
            total_len += step
            pts.append(f"L {p0[0]:.1f} {p0[1]:.1f}")
        total_len += abs(p1[0] - p0[0])
        pts.append(f"L {p1[0]:.1f} {p1[1]:.1f}")
    snake_d = " ".join(pts)
    snake_len = int(round(total_len))
    body_len = 135
    head_len = 18

    o.append(
        "<style>"
        f".snk-glow{{stroke-dasharray:{body_len} {snake_len};animation:snk-move 16s linear infinite}}"
        f".snk-body{{stroke-dasharray:{body_len} {snake_len};animation:snk-move 16s linear infinite}}"
        f".snk-head{{stroke-dasharray:{head_len} {snake_len + body_len - head_len};animation:snk-head 16s linear infinite}}"
        f"@keyframes snk-move{{from{{stroke-dashoffset:{body_len}}}to{{stroke-dashoffset:{-snake_len}}}}}"
        f"@keyframes snk-head{{from{{stroke-dashoffset:{head_len}}}to{{stroke-dashoffset:{-(snake_len + body_len - head_len)}}}}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        "</style>"
    )

    o.append(window_frame(t, W, h, f"{profile['prompt']}:~$ ./contrib-snake --animate", f"{total_c} CONTRIBS · {cur}d STREAK"))

    # Render real 53x7 contribution cells
    if days:
        mx = max(c for _, c in days) or 1
        first = date.fromisoformat(days[0][0])
        off = (first.weekday() + 1) % 7
        # Draw empty grid base first so missing edge cells still look sharp
        cell_lvls = {}
        for i, (ds, cnt) in enumerate(days):
            idx = i + off
            c_i, r_i = idx // 7, idx % 7
            if c_i < cols:
                lvl = 0 if cnt == 0 else min(4, 1 + int(3 * cnt / mx + 0.45) if cnt < mx else 4)
                cell_lvls[(c_i, r_i)] = lvl
        for c_i in range(cols):
            for r_i in range(rows):
                lvl = cell_lvls.get((c_i, r_i), 0)
                x = gx + c_i * step
                y = gy + r_i * step
                o.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3.5" fill="{t["heat"][lvl]}"/>')
    else:
        for c_i in range(cols):
            for r_i in range(rows):
                o.append(f'<rect x="{gx + c_i * step}" y="{gy + r_i * step}" width="{cell}" height="{cell}" rx="3.5" fill="{t["heat"][0]}"/>')

    # Animated neon glowing snake gliding over the contribution calendar
    o.append(
        f'<path d="{snake_d}" fill="none" stroke="url(#snakeg)" stroke-width="14" stroke-linecap="round" '
        f'stroke-linejoin="round" opacity="{0.42 if t["glow"] else 0.25}" filter="url(#sglow)" class="snk-glow"/>'
    )
    o.append(
        f'<path d="{snake_d}" fill="none" stroke="url(#snakeg)" stroke-width="9" stroke-linecap="round" '
        f'stroke-linejoin="round" class="snk-body"/>'
    )
    o.append(
        f'<path d="{snake_d}" fill="none" stroke="{t["green"] if t["glow"] else t["blue"]}" stroke-width="11" '
        f'stroke-linecap="round" stroke-linejoin="round" filter="url(#sglow)" class="snk-head"/>'
    )

    # Integrated streak & contribution footer strip
    fy = gy + rows * step + 28
    o.append(f'<line x1="{gx}" y1="{fy - 16}" x2="{gx + grid_w}" y2="{fy - 16}" stroke="{t["hair"]}"/>')
    chips = [
        ("CONTRIBS · 1Y", compact(total_c), t["cyan"]),
        ("ACTIVE DAYS", str(active_days), t["green"]),
        ("CURRENT STREAK", f"{cur}d", t["violet"]),
        ("LONGEST STREAK", f"{best}d", t["blue"]),
    ]
    cx = gx
    for lab, val, col in chips:
        o.append(
            f'<circle cx="{cx + 5}" cy="{fy + 8}" r="4" fill="{col}"/>'
            + T(cx + 16, fy + 12, f"{lab}:", 11.5, t["sub"], MONO, 700, 'letter-spacing="0.8"')
            + T(cx + 16 + len(lab) * 8.0 + 14, fy + 12, val, 13.5, t["ink"], MONO, 700)
        )
        cx += 215

    # Compact legend on right
    lgx = gx + grid_w - 132
    o.append(T(lgx - 36, fy + 12, "Less", 9.5, t["faint"], MONO, 500))
    for i, hc in enumerate(t["heat"]):
        o.append(f'<rect x="{lgx + i * 16}" y="{fy + 2}" width="12" height="12" rx="2.5" fill="{hc}"/>')
    o.append(T(lgx + 84, fy + 12, "More", 9.5, t["faint"], MONO, 500))

    o.append("</svg>")
    return "".join(o)


def panel_footer(t, profile):
    h = 216
    o = [
        svg_head(W, h, "LEARN. BUILD. SECURE.", f"{profile['motto']} — {profile['name']}"),
        base_defs(t),
        base_style(),
        window_frame(t, W, h, f"{profile['prompt']}:~$ exit", "SESSION CLOSED · STAY SECURE"),
    ]
    o.append(f'<circle cx="132" cy="132" r="68" fill="{t["cyan"]}" opacity="{0.14 if t["glow"] else 0.06}" filter="url(#soft)"/>')
    o.append(f'<g class="in" style="animation-delay:.1s">{cyber_emblem(t, 132, 132, 0.92)}</g>')

    colors = [t["cyan"], t["blue"], t["green"]]
    x = 236
    for k, word in enumerate(profile["tagline"]):
        o.append(
            f'<g class="up" style="animation-delay:{0.2 + k * 0.12:.2f}s">'
            + T(x, 108 + k * 34, word, 30, colors[k % len(colors)], SANS, 900, 'letter-spacing="2.0"')
            + "</g>"
        )

    o.append(f'<line x1="510" y1="74" x2="510" y2="180" stroke="{t["hair"]}"/>')
    o.append(
        f'<g class="in" style="animation-delay:.55s">'
        + T(548, 104, profile["motto"], 19, t["ink"], SANS, 700)
        + T(548, 136, "Mohd Ibrahim  ·  B.Tech Information Technology @ IARE", 14, t["sub"], MONO, 500)
        + T(548, 164, "github.com/mohd-ibrahim-prog", 14, t["cyan"], MONO, 600)
        + "</g>"
    )
    o.append("</svg>")
    return "".join(o)


# ------------------------------------------------------------------ sync README

def sync_readme_repos(data):
    rp = os.path.join(ROOT, "README.md")
    if not os.path.exists(rp):
        return
    with open(rp, encoding="utf-8") as fh:
        readme = fh.read()
    pinned = (data.get("pinned") or [])[:6]
    cards = "\n".join(
        f'<a href="https://github.com/{LOGIN}/{r["name"]}"><picture>'
        f'<source media="(prefers-color-scheme: dark)" srcset="./assets/repo-{k + 1}-dark.svg">'
        f'<img src="./assets/repo-{k + 1}-light.svg" width="49%" alt="{esc(r["name"])} — {esc(r.get("description", ""))}">'
        f'</picture></a>'
        for k, r in enumerate(pinned)
    )
    new = re.sub(
        r"(<!-- REPOS:START[^>]*-->\n).*?(\n<!-- REPOS:END -->)",
        lambda m: m.group(1) + cards + m.group(2),
        readme,
        flags=re.S,
    )
    if new != readme:
        with open(rp, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("Synced README.md repo cards")


# ------------------------------------------------------------------ main

def main():
    os.makedirs(ASSETS, exist_ok=True)
    profile = load_json(os.path.join(ASSETS, "profile.json"))
    if not profile:
        raise FileNotFoundError("assets/profile.json is required")
    icons = load_json(os.path.join(ASSETS, "icons.json"), {})
    snap_path = os.path.join(ASSETS, "data.json")
    data = load_json(snap_path, {"updated": "pending", "followers": 0, "repos": 0, "stars": 0, "joined": 2026, "contributions": 0, "days": [], "languages": [], "pinned": []})

    token = os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            data = fetch_live(token, data)
            with open(snap_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            print(f"Live GitHub sync OK: {data['repos']} repos, {data['contributions']} contribs, {data['followers']} followers")
        except Exception as exc:
            print(f"GitHub API fallback to snapshot ({type(exc).__name__}: {exc})")

    for name, t in THEMES.items():
        # Hero banner in repo root
        hero_svg = build_hero(t, name, profile, data)
        with open(os.path.join(ROOT, f"{name}.svg"), "w", encoding="utf-8") as fh:
            fh.write(hero_svg)

        # Modular panels in assets/
        panels = {
            "about": panel_about(t, profile),
            "arsenal": panel_arsenal(t, name, profile, icons),
            "certs": panel_certs(t, profile),
            "stats": panel_stats(t, profile, data),
            "snake": panel_snake(t, profile, data),
            "footer": panel_footer(t, profile),
        }
        for k, repo in enumerate((data.get("pinned") or [])[:6]):
            panels[f"repo-{k + 1}"] = panel_repo_card(t, repo, k)

        for key, content in panels.items():
            out_p = os.path.join(ASSETS, f"{key}-{name}.svg")
            with open(out_p, "w", encoding="utf-8") as fh:
                fh.write(content)

    # Clean up unused repo cards if fewer than 6 pinned
    for k in range(len((data.get("pinned") or [])[:6]) + 1, 7):
        for name in THEMES:
            stale = os.path.join(ASSETS, f"repo-{k}-{name}.svg")
            if os.path.exists(stale):
                os.remove(stale)

    sync_readme_repos(data)
    print(f"Generated dark/light hero + panels in {ROOT}")


if __name__ == "__main__":
    main()
