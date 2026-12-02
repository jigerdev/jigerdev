#!/usr/bin/env python3
"""Render animated SVG profile cards into profile/cards/.

Usage: GITHUB_TOKEN=... python profile/render.py      (STATIC=1 renders final frames)
"""
import base64, io, json, math, os, random, re, sys, urllib.request
from html import unescape
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cards"
STATIC = os.environ.get("STATIC") == "1"
USER = os.environ.get("PROFILE_USER", "jigerdev")

# ---------------------------------------------------------------- profile
PROFILE = {
    "name": "Yunus Emre",
    "roles": ["Full-stack Developer", "NestJS + Next.js Builder",
              "WordPress & WooCommerce Engineer", "AI Agent Tinkerer"],
    "location": "İstanbul, TR",
    "work": "Magnero Agency",
    "learning": "Learning AI agents & MCP",
    "status": "open to collab",
    "chat": [
        ("hey! who's behind this profile?", "Yunus, a full-stack developer based in İstanbul."),
        ("what do you build?", "SaaS dashboards, B2B commerce platforms and WordPress products."),
        ("favourite stack?", "NestJS + Next.js for apps, PHP when WordPress calls."),
        ("what are you into lately?", "AI agents and MCP servers, so the boring parts write themselves."),
    ],
    "stack": [
        ("FRONTEND", ["typescript", "javascript", "react", "nextdotjs", "vuedotjs", "nuxt",
                      "tailwindcss", "html5", "css", "sass", "vite", "astro"]),
        ("BACKEND", ["nestjs", "nodedotjs", "php", "laravel", "wordpress", "woocommerce",
                     "express", "graphql", "prisma", "mysql", "postgresql", "redis"]),
        ("TOOLING & CLOUD", ["docker", "linux", "nginx", "cloudflare", "git", "githubactions",
                             "vercel", "bun", "pnpm", "figma", "claude", "ubuntu"]),
    ],
    "projects": [  # private repos link to the profile; no client names
        {"name": "B2B Fashion Wholesale", "private": True, "lang": ("TypeScript", "#3178C6"),
         "desc": "Wholesale platform with dealer pricing, instant search and background order jobs.",
         "tech": ["nextdotjs", "postgresql", "redis", "prisma"], "link": "https://github.com/jigerdev"},
        {"name": "Bekçi Security", "private": True, "lang": ("PHP", "#4F5D95"),
         "desc": "WordPress Multisite security platform: outbound-only agent and a Laravel control plane.",
         "tech": ["wordpress", "php", "laravel", "postgresql"], "link": "https://github.com/jigerdev"},
        {"name": "Stock & BOM Suite", "private": True, "lang": ("TypeScript", "#3178C6"),
         "desc": "Cloud stock, pre-accounting and recipe (BOM) management for small manufacturers.",
         "tech": ["prisma", "nextdotjs", "tailwindcss", "typescript"], "link": "https://github.com/jigerdev"},
        {"name": "Wordpresstools", "private": False, "lang": ("PHP", "#4F5D95"),
         "desc": "Claude Code toolkit for WordPress: 23 expert agents, SEO, security and Figma-to-theme skills.",
         "tech": ["claude", "wordpress", "php", "figma"], "link": "https://github.com/jigerdev/Wordpresstools"},
    ],
    "links": [
        ("Website", "globe", "https://yemre.com.tr"), ("Blog", "blog", "https://yemre.com.tr/blog/"),
        ("Tools", "tools", "https://yemre.com.tr/araclar/"), ("GitHub", "github", "https://github.com/jigerdev"),
        ("LinkedIn", "linkedin", "https://www.linkedin.com/in/yunusemresi"),
        ("Instagram", "instagram", "https://www.instagram.com/yunusemrebalcn"),
    ],
    "footer": "Thanks for stopping by — let's build something that scales.",
    "orbit": ["typescript", "nestjs", "nextdotjs", "react", "php", "wordpress", "docker", "claude"],
}

# ---------------------------------------------------------------- palette
BG, BORDER, TEXT, MUTED = "#0F1012", "#26292E", "#F3EEE6", "#A29C94"
# accents from yemre.com.tr (brand blue #066CAC and its light tints); GREEN only for "online" dots
BLUE, SKY, ICE, DEEP = "#3AA2E6", "#60BCE8", "#B1E3FF", "#066CAC"
GREEN, BLUSH = "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#0B3A5C", "#066CAC", "#2E97D8", "#60BCE8", "#B1E3FF"]
ICONS = json.loads((ROOT / "icons.json").read_text())
ICONS["blog"] = {"title": "Blog", "hex": "B1E3FF", "evenodd": True,
                 "path": "M5 2h10l5 5v15H5zM14 3.6V8h4.4zM8 11h9v1.8H8zM8 14.6h9v1.8H8zM8 18.2h6v1.8H8z"}
ICONS["tools"] = {"title": "Tools", "hex": "3AA2E6",
                  "path": "M21.5 6.6a5.4 5.4 0 0 1-7.1 5.1l-8.2 8.2a2.2 2.2 0 0 1-3.1-3.1l8.2-8.2A5.4 5.4 0 0 1 16.4 1.5l-3.2 3.2 1.4 3.4 3.4 1.4z"}


# ---------------------------------------------------------------- fonts
class Font:
    """One family = latin + latin-ext woff files, joined in CSS by unicode-range."""

    def __init__(self, family, files):
        self.family = family
        self.parts = [TTFont(ROOT / "fonts" / f) for f in files]
        self.files = files
        self.cmaps = [p.getBestCmap() for p in self.parts]
        self.upm = self.parts[0]["head"].unitsPerEm

    def _part(self, ch):
        for i, cmap in enumerate(self.cmaps):
            if ord(ch) in cmap:
                return i
        raise ValueError(f"{self.family}: missing glyph {ch!r}")

    def width(self, text, size):
        w = 0
        for ch in text:
            i = self._part(ch)
            w += self.parts[i]["hmtx"][self.cmaps[i][ord(ch)]][0]
        return w * size / self.upm

    def face_css(self, chars):
        css = []
        for i, f in enumerate(self.files):
            mine = "".join(sorted(c for c in chars if self._part(c) == i))
            if not mine:
                continue
            font = TTFont(ROOT / "fonts" / f)
            opts = Options()
            opts.flavor = "woff"
            opts.layout_features = ["kern"]
            sub = Subsetter(opts)
            sub.populate(text=mine)
            sub.subset(font)
            buf = io.BytesIO()
            font.save(buf)
            b64 = base64.b64encode(buf.getvalue()).decode()
            rng = ",".join(f"U+{ord(c):X}" for c in mine)
            css.append(f"@font-face{{font-family:{self.family};src:url(data:font/woff;base64,{b64}) format('woff');unicode-range:{rng}}}")
        return "".join(css)


FONTS = {
    "b5": Font("B5", ["bricolage-grotesque-latin-500-normal.woff", "bricolage-grotesque-latin-ext-500-normal.woff"]),
    "b7": Font("B7", ["bricolage-grotesque-latin-700-normal.woff", "bricolage-grotesque-latin-ext-700-normal.woff"]),
    "b8": Font("B8", ["bricolage-grotesque-latin-800-normal.woff", "bricolage-grotesque-latin-ext-800-normal.woff"]),
    "mono": Font("FM", ["fragment-mono-latin-400-normal.woff", "fragment-mono-latin-ext-400-normal.woff"]),
}


class Card:
    def __init__(self, name, w, h):
        self.name, self.w, self.h = name, w, h
        self.used = {k: set() for k in FONTS}
        self.css, self.defs, self.body = [], [], []

    def text(self, x, y, s, font="b5", size=16, fill=TEXT, anchor="start", extra=""):
        self.used[font].update(s)
        return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONTS[font].family}" font-size="{size}" '
                f'fill="{fill}" text-anchor="{anchor}" {extra}>{escape(s)}</text>')

    def width(self, s, font="b5", size=16):
        return FONTS[font].width(s, size)

    def svg(self):
        faces = "".join(FONTS[k].face_css(c) for k, c in self.used.items() if c)
        motion = "" if STATIC else "".join(self.css)
        style = (f"{faces}{motion}"
                 "@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}")
        return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                f'width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img">'
                f"<style>{style}</style><defs>{''.join(self.defs)}</defs>"
                f'<rect x="0.5" y="0.5" width="{self.w - 1}" height="{self.h - 1}" rx="18" fill="{BG}" stroke="{BORDER}"/>'
                f"{''.join(self.body)}</svg>")

    def save(self):
        (OUT / f"{self.name}.svg").write_text(self.svg())
        print(f"  {self.name}.svg  {(OUT / f'{self.name}.svg').stat().st_size // 1024} KB")


def icon(slug, x, y, size, fill=None):
    """simple-icons 24x24 path centred on (x, y)."""
    ic = ICONS[slug]
    s = size / 24
    rule = ' fill-rule="evenodd"' if ic.get("evenodd") else ""
    return (f'<path transform="translate({x - size / 2:.1f},{y - size / 2:.1f}) scale({s:.3f})" '
            f'd="{ic["path"]}" fill="{fill or "#" + ic["hex"]}"{rule}/>')


def readable(hexcolor, min_lum=0.12, max_lum=0.75):
    """Keep brand colours visible on cream/dark: darken very light, lighten very dark."""
    r, g, b = (int(hexcolor.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255
    k = max_lum / lum if lum > max_lum else 1
    return "#%02X%02X%02X" % tuple(int(c * k) for c in (r, g, b))


def on_dark(hexcolor):
    """Near-black brand colours (Next.js, GitHub, X...) become cream on charcoal cards."""
    r, g, b = (int(hexcolor.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return TEXT if (0.299 * r + 0.587 * g + 0.114 * b) / 255 < .22 else "#" + hexcolor.lstrip("#")


def fmt(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


# ---------------------------------------------------------------- data
def gql(query, token):
    req = urllib.request.Request("https://api.github.com/graphql",
                                 data=json.dumps({"query": query}).encode(),
                                 headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if "errors" in res:
        raise RuntimeError(res["errors"])
    return res["data"]


def fetch_data():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("! GITHUB_TOKEN missing: rendering SAMPLE data")
        return sample_data()
    try:
        u = gql(f"""{{user(login:"{USER}"){{
          name avatarUrl createdAt followers{{totalCount}}
          pullRequests{{totalCount}} issues{{totalCount}}
          repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){{totalCount}}
          repositories(first:100,ownerAffiliations:OWNER,isFork:false){{totalCount nodes{{stargazerCount
            languages(first:10,orderBy:{{field:SIZE,direction:DESC}}){{edges{{size node{{name color}}}}}}}}}}
          contributionsCollection{{contributionCalendar{{totalContributions
            weeks{{contributionDays{{date contributionCount}}}}}}}}
        }}}}""", token)["user"]
        created = datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
        # all-time commits: one contributionsCollection per year
        years = range(created.year, date.today().year + 1)
        q = " ".join(f'y{y}:contributionsCollection(from:"{max(created, datetime(y, 1, 1, tzinfo=timezone.utc)).isoformat()}",'
                     f'to:"{datetime(y, 12, 31, 23, 59, 59, tzinfo=timezone.utc).isoformat()}")'
                     "{totalCommitContributions restrictedContributionsCount contributionCalendar{totalContributions}}"
                     for y in years)
        yrs = gql(f'{{user(login:"{USER}"){{{q}}}}}', token)["user"]
        langs = {}
        for repo in u["repositories"]["nodes"]:
            for e in repo["languages"]["edges"]:
                n = e["node"]["name"]
                langs.setdefault(n, [0, e["node"]["color"] or MUTED])[0] += e["size"]
        days = [(d["date"], d["contributionCount"])
                for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
        return {
            "sample": False,
            "name": u["name"], "avatar": u["avatarUrl"], "created": created.date().isoformat(),
            "followers": u["followers"]["totalCount"], "repos": u["repositories"]["totalCount"],
            "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
            "prs": u["pullRequests"]["totalCount"], "issues": u["issues"]["totalCount"],
            "contributed": u["repositoriesContributedTo"]["totalCount"],
            "commits": sum(v["totalCommitContributions"] + v["restrictedContributionsCount"] for v in yrs.values()),
            "total_all": sum(v["contributionCalendar"]["totalContributions"] for v in yrs.values()),
            "year_total": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
            "days": days,
            "langs": sorted(((k, v[0], v[1]) for k, v in langs.items()), key=lambda t: -t[1]),
            "achievements": fetch_achievements(),
        }
    except Exception as e:  # network/API failure must not break the daily job
        print(f"! GitHub API failed ({e}): rendering SAMPLE data")
        return sample_data()


def fetch_achievements():
    """Scrape github.com/<user>?tab=achievements: [(slug, title, tier_label or None)]; None on failure."""
    try:
        req = urllib.request.Request(f"https://github.com/{USER}?tab=achievements", headers={"User-Agent": "Mozilla/5.0 profile-cards"})
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", "replace")
    except Exception as e:
        print(f"! achievements scrape failed ({e})")
        return None
    out, seen = [], set()
    marks = list(re.finditer(r'alt="Achievement: ([^"]+)"', html))
    for i, m in enumerate(marks):
        title = unescape(m.group(1))
        if title in seen:
            continue
        seen.add(title)
        end = marks[i + 1].start() if i + 1 < len(marks) else m.end() + 1500
        tier = re.search(r"achievement-tier-label--\w+[^>]*>\s*(x\d)", html[m.end():end])
        out.append((re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-"), title, tier.group(1) if tier else None))
    return out


def sample_data():
    rnd = random.Random(7)
    start = date.today() - timedelta(days=364 + (date.today().weekday() + 1) % 7)
    days = [((start + timedelta(i)).isoformat(), max(0, int(rnd.gauss(6, 6)))) for i in range((date.today() - start).days + 1)]
    return {"sample": True, "name": PROFILE["name"], "avatar": None, "created": "2026-02-12",
            "followers": 42, "repos": 13, "stars": 27, "prs": 64, "issues": 18, "contributed": 18,
            "commits": 2100, "total_all": sum(c for _, c in days), "year_total": sum(c for _, c in days),
            "days": days, "langs": [("TypeScript", 900, "#3178c6"), ("PHP", 600, "#4F5D95"),
                                    ("Vue", 200, "#41b883"), ("JavaScript", 150, "#f1e05a")],
            "achievements": None}


def load_avatar(url):
    if url:
        try:
            sep = "&" if "?" in url else "?"
            with urllib.request.urlopen(f"{url}{sep}s=400", timeout=30) as r:
                return Image.open(io.BytesIO(r.read())).convert("RGB")
        except Exception as e:
            print(f"! avatar download failed ({e}), using placeholder")
    return Image.new("RGB", (400, 400), "#2E3136")


def heat(n, mx):
    if n == 0:
        return HEAT[0]
    return HEAT[min(5, 1 + int(4.999 * n / max(mx, 1)))]


# ---------------------------------------------------------------- glass helpers
def cutout(img, size=300):
    """Person cut out of a white studio background: flood-fill near-white from the borders."""
    w, h = img.size
    img = img.crop((int(w * .09), 0, int(w * .91), int(h * .82))).resize((size, size), Image.LANCZOS)
    r, g, b = img.split()
    mask = ImageChops.darker(ImageChops.darker(r, g), b).point(lambda v: 255 if v > 228 else 0)
    for i in range(0, size, 3):
        for pt in ((i, 0), (i, size - 1), (0, i), (size - 1, i)):
            if mask.getpixel(pt) == 255:
                ImageDraw.floodfill(mask, pt, 128)
    alpha = mask.point(lambda v: 0 if v == 128 else 255).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
    fade = Image.linear_gradient("L").resize((size, size)).point(lambda v: min(255, v * 9))  # hair touches the photo edge
    return img, ImageChops.multiply(alpha, fade)


def glass_defs(c):
    """Shared filters/gradients for Liquid-Glass style panels."""
    c.defs.append(
        '<filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="55"/></filter>'
        '<filter id="frost" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="18"/>'
        '<feColorMatrix type="saturate" values="1.5"/>'
        '<feComponentTransfer><feFuncR type="linear" slope="1.25" intercept=".03"/><feFuncG type="linear" slope="1.25" intercept=".03"/>'
        '<feFuncB type="linear" slope="1.25" intercept=".03"/></feComponentTransfer></filter>'
        '<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" seed="3"/>'
        '<feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .5 0"/></filter>'
        '<filter id="shadow" x="-20%" y="-20%" width="140%" height="160%"><feGaussianBlur stdDeviation="16"/></filter>'
        '<filter id="rimblur"><feGaussianBlur stdDeviation="1.6"/></filter>'
        '<linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".35" stop-color="#fff" stop-opacity=".08"/>'
        '<stop offset=".7" stop-color="#fff" stop-opacity=".04"/><stop offset="1" stop-color="#fff" stop-opacity=".28"/></linearGradient>'
        '<linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#fff" stop-opacity=".10"/><stop offset=".45" stop-color="#fff" stop-opacity=".02"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')


def glass(c, gid, x, y, w, h, r, inner=False):
    """A frosted panel: blurred copy of the backdrop + tint + sheen + specular rim + grain."""
    c.defs.append(f'<clipPath id="{gid}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"/></clipPath>')
    out = []
    if not inner:
        out.append(f'<rect x="{x + 10}" y="{y + 18}" width="{w - 20}" height="{h - 10}" rx="{r}" fill="#000" opacity=".5" filter="url(#shadow)"/>')
        out.append(f'<g clip-path="url(#{gid})"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{BG}"/>'
                   f'<use href="#blobs" filter="url(#frost)"/></g>')
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="#fff" fill-opacity="{.035 if inner else .045}"/>'
               f'<rect x="{x}" y="{y}" width="{w}" height="{h * .6:.0f}" rx="{r}" fill="url(#sheen)"/>')
    if not inner:
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" filter="url(#grain)" opacity=".05" clip-path="url(#{gid})"/>')
        out.append(f'<rect x="{x + 1.5}" y="{y + 1.5}" width="{w - 3}" height="{h - 3}" rx="{r - 1.5}" fill="none" stroke="#fff" '
                   f'stroke-opacity=".18" stroke-width="2" filter="url(#rimblur)" clip-path="url(#{gid})"/>')
    out.append(f'<rect x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" rx="{r}" fill="none" stroke="url(#rim)" stroke-width="1"/>')
    return "".join(out)


def wallpaper(c):
    """Drifting graphite lights behind the glass (one faint warm glow for depth), scaled to the card."""
    W, H = c.w, c.h
    blobs = [(.13, .30, 210, "#FFFFFF", .13), (.53, .15, 220, "#9AA0A8", .16), (.78, .87, 240, "#FFFFFF", .09),
             (.28, .96, 190, "#6C7078", .18), (.93, .15, 160, DEEP, .16)]
    c.defs.append(f'<clipPath id="card"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="18"/></clipPath><g id="blobs">' +
                  "".join(f'<circle class="b{i + 1}" cx="{fx * W:.0f}" cy="{fy * H:.0f}" r="{r}" fill="{col}" opacity="{o}" filter="url(#soft)"/>'
                          for i, (fx, fy, r, col, o) in enumerate(blobs)) + "</g>")
    c.css.append(
        ".b1{animation:d1 22s ease-in-out infinite alternate}.b2{animation:d2 26s ease-in-out infinite alternate}"
        ".b3{animation:d3 30s ease-in-out infinite alternate}.b4{animation:d2 24s ease-in-out infinite alternate-reverse}"
        ".b5{animation:d1 28s ease-in-out infinite alternate-reverse}"
        "@keyframes d1{to{transform:translate(120px,60px)}}@keyframes d2{to{transform:translate(-140px,40px)}}"
        "@keyframes d3{to{transform:translate(-90px,-80px)}}")
    c.body.append(f'<g clip-path="url(#card)"><use href="#blobs"/><rect width="{W}" height="{H}" fill="{BG}" opacity=".35"/></g>')


def portrait(d):
    if "_portrait" not in d:
        d["_portrait"] = cutout(load_avatar(d["avatar"]))
    return d["_portrait"]


def webp_b64(img, alpha, size=None):
    cut = img.convert("RGBA")
    cut.putalpha(alpha)
    if size:
        cut = cut.resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    cut.save(buf, "WEBP", quality=86, method=6)
    return base64.b64encode(buf.getvalue()).decode()


def wrap(text, font, size, maxw):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and FONTS[font].width(trial, size) > maxw:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


def bubble(x, y, w, h, r, tail):
    """Rounded rect whose bottom-left (tail='l') or bottom-right (tail='r') corner is tight, like a chat bubble."""
    bl, br = (6, r) if tail == "l" else (r, 6)
    return (f"M{x + r} {y}H{x + w - r}A{r} {r} 0 0 1 {x + w} {y + r}V{y + h - br}A{br} {br} 0 0 1 {x + w - br} {y + h}"
            f"H{x + bl}A{bl} {bl} 0 0 1 {x} {y + h - bl}V{y + r}A{r} {r} 0 0 1 {x + r} {y}Z")


# ---------------------------------------------------------------- 1 header
def card_header(d):
    c = Card("header", 1280, 460)
    glass_defs(c)
    wallpaper(c)
    body = c.body

    # ---------------- left panel: portrait window + dock
    LX, LY, LW, LH = 32, 32, 360, 396
    body.append(glass(c, "gl", LX, LY, LW, LH, 36))
    WX, WY, WW, WH = LX + 16, LY + 16, LW - 32, 290  # portrait window
    c.defs.append(f'<clipPath id="win"><rect x="{WX}" y="{WY}" width="{WW}" height="{WH}" rx="24"/></clipPath>'
                  f'<radialGradient id="warm" cx=".5" cy=".38" r=".75"><stop offset="0" stop-color="#3C3E43"/>'
                  f'<stop offset=".5" stop-color="#222327"/><stop offset="1" stop-color="#131417"/></radialGradient>'
                  '<linearGradient id="shine" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".22"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    img, alpha = portrait(d)
    photo = webp_b64(img, alpha)
    S = 336
    px, py = WX + WW / 2 - S / 2, WY + 18

    n = 30
    ts = S / n
    small_rgb, small_a = img.resize((n, n), Image.BOX), alpha.resize((n, n), Image.BOX)
    rnd = random.Random(1)
    tiles = []
    for gy in range(n):
        for gx in range(n):
            tx, ty = px + gx * ts, py + gy * ts
            if small_a.getpixel((gx, gy)) < 190 or not (WX <= tx and tx + ts <= WX + WW and ty + ts <= WY + WH):
                continue
            ang, dist = rnd.uniform(0, 2 * math.pi), rnd.uniform(140, 360)
            tiles.append(f'<rect class="t" x="{tx:.1f}" y="{ty:.1f}" width="{ts - .9:.1f}" height="{ts - .9:.1f}" rx="2.2" '
                         f'fill="#%02x%02x%02x" ' % small_rgb.getpixel((gx, gy)) +
                         f'style="--dx:{math.cos(ang) * dist:.0f}px;--dy:{math.sin(ang) * dist:.0f}px;'
                         f'--r:{rnd.randint(-200, 200)}deg;animation-delay:{rnd.uniform(0, 1.1):.2f}s"/>')
    c.css.append(
        ".t{transform-box:fill-box;transform-origin:center;animation:tile 14s cubic-bezier(.2,.7,.2,1) infinite}"
        "@keyframes tile{0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3);opacity:0}"
        "20%,78%{transform:none;opacity:1}34%{opacity:1}42%,70%{opacity:0}"
        "96%,100%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3);opacity:0}}"
        # var() keeps opacity off the compositor so frozen-frame previews match real playback
        ".ph{--on:1;animation:ph 14s infinite}@keyframes ph{0%,34%{opacity:0}42%,70%{opacity:var(--on)}76%,100%{opacity:0}}"
        f".shine{{animation:shine 14s ease-in-out infinite}}@keyframes shine{{0%,46%{{transform:translateX(-{WW + 120}px) skewX(-18deg)}}"
        f"62%,100%{{transform:translateX({WW + 120}px) skewX(-18deg)}}}}")
    body.append(f'<g clip-path="url(#win)"><rect x="{WX}" y="{WY}" width="{WW}" height="{WH}" fill="url(#warm)"/>'
                f'<g class="ph"><image href="data:image/webp;base64,{photo}" x="{px:.1f}" y="{py:.1f}" width="{S}" height="{S}"/></g>'
                f'{"".join(tiles)}'
                f'<rect class="shine" x="{WX + WW / 2 - 50}" y="{WY - 20}" width="100" height="{WH + 40}" fill="url(#shine)"/>'
                f'<rect x="{WX}" y="{WY + WH - 70}" width="{WW}" height="70" fill="url(#fadeb)"/></g>'
                f'<rect x="{WX + .5}" y="{WY + .5}" width="{WW - 1}" height="{WH - 1}" rx="24" fill="none" stroke="#fff" stroke-opacity=".10"/>')
    c.defs.append('<linearGradient id="fadeb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#121316" stop-opacity="0"/>'
                  '<stop offset="1" stop-color="#121316" stop-opacity=".55"/></linearGradient>')
    # status pill floating inside the portrait window
    st = PROFILE["status"]
    sw = c.width(st, "mono", 12) + 36
    sx, sy = WX + 14, WY + WH - 42
    body.append(glass(c, "gst", sx, sy, sw, 28, 14, inner=True) +
                f'<circle class="dot" cx="{sx + 15}" cy="{sy + 14}" r="4" fill="{GREEN}"/>'
                f'<circle cx="{sx + 15}" cy="{sy + 14}" r="3.6" fill="{GREEN}"/>' + c.text(sx + 26, sy + 18.2, st, "mono", 12, TEXT))
    c.css.append(".dot{animation:pulse 2s ease-out infinite}@keyframes pulse{0%{r:4;opacity:.8}100%{r:11;opacity:0}}")

    # dock: 8 tools, a magnify wave travels across like a hovering cursor
    DY, DH = WY + WH + 14, 52
    body.append(glass(c, "gdock", WX, DY, WW, DH, 20, inner=True))
    k = len(PROFILE["orbit"])
    gap = WW / k
    for i, slug in enumerate(PROFILE["orbit"]):
        x, y = WX + gap * (i + .5), DY + DH / 2
        body.append(f'<g class="dk" style="animation-delay:{i * .18:.2f}s">'
                    f'<rect x="{x - 15}" y="{y - 15}" width="30" height="30" rx="9" fill="#fff" fill-opacity=".07" stroke="#fff" stroke-opacity=".10"/>'
                    f'{icon(slug, x, y, 16, TEXT)}</g>')
    c.css.append(".dk{transform-box:fill-box;transform-origin:50% 100%;animation:dk 6s cubic-bezier(.3,.7,.3,1) infinite}"
                 "@keyframes dk{0%,14%,100%{transform:none}7%{transform:translateY(-5px) scale(1.18)}}")

    # ---------------- right panel
    RX, RY, RW, RH = 412, 32, 836, 396
    body.append(glass(c, "gr", RX, RY, RW, RH, 36))
    X = RX + 40
    body.append(c.text(X, RY + 52, "~/github", "mono", 15, SKY) +
                c.text(X + c.width("~/github ", "mono", 15), RY + 52, "$ whoami", "mono", 15, MUTED))
    # live clock-ish chip on the right: account age
    yrs = (date.today() - date.fromisoformat(d["created"])).days / 365.25
    age = f"on GitHub · {yrs:.1f} yrs" if yrs >= 1 else f"on GitHub · {int(yrs * 12)} mo"
    aw = c.width(age, "mono", 12) + 28
    body.append(glass(c, "gage", RX + RW - 40 - aw, RY + 32, aw, 28, 14, inner=True) +
                c.text(RX + RW - 40 - aw / 2, RY + 50.5, age, "mono", 12, MUTED, "middle"))
    body.append(c.text(X - 3, RY + 128, d["name"] or PROFILE["name"], "b8", 76, TEXT, extra='letter-spacing="-2"'))

    # typewriter: monospace, so each char is a fixed step
    cw = c.width("M", "mono", 21)
    ty, roles = RY + 172, PROFILE["roles"]
    body.append(c.text(X, ty, ">", "mono", 21, BLUE))
    tx = X + cw * 2
    T, slot = 16, 1 / len(roles)
    for i, role in enumerate(roles):
        if STATIC and i:
            break
        kk, a0 = len(role), i * slot
        keys = [(0, 0, 0), (a0 * 100, 0, 1)]
        keys += [((a0 + slot * .4 * j / kk) * 100, j, 1) for j in range(1, kk + 1)]
        keys += [((a0 + slot * .8) * 100, kk, 1), ((a0 + slot * .95) * 100, 0, 1), ((a0 + slot) * 100, 0, 0), (100, 0, 0)]
        clip = "".join(f"{p:.2f}%{{transform:scaleX({j / kk:.4f})}}" for p, j, _ in keys)
        cur = "".join(f"{p:.2f}%{{transform:translateX({j * cw:.1f}px);opacity:{o}}}" for p, j, o in keys)
        c.css.append(f".m{i}{{transform-box:fill-box;transform-origin:left;animation:m{i} {T}s steps(1,end) infinite}}"
                     f"@keyframes m{i}{{{clip}}}.c{i}{{animation:c{i} {T}s steps(1,end) infinite}}@keyframes c{i}{{{cur}}}")
        c.defs.append(f'<clipPath id="tw{i}"><rect class="m{i}" x="{tx}" y="{ty - 24}" width="{kk * cw + 1:.1f}" height="32"/></clipPath>')
        body.append(f'<g clip-path="url(#tw{i})">' + c.text(tx, ty, role, "mono", 21, TEXT) + "</g>")
        body.append(f'<g class="c{i}"><rect class="blink" x="{tx + (kk * cw if STATIC else 0) + 2:.1f}" y="{ty - 18}" '
                    f'width="{cw - 3:.1f}" height="23" rx="2" fill="{BLUE}"/></g>')
    c.css.append(".blink{animation:blink .9s steps(2) infinite}@keyframes blink{50%{fill-opacity:0}}")

    # glass chips with drawn icons
    def pin(x, y, col):
        return (f'<path transform="translate({x},{y})" d="M7 0C3.6 0 1 2.7 1 6.1c0 4.5 6 9.6 6 9.6s6-5.1 6-9.6C13 2.7 10.4 0 7 0z" '
                f'fill="none" stroke="{col}" stroke-width="1.7"/><circle cx="{x + 7}" cy="{y + 6}" r="2.1" fill="{col}"/>')

    def case(x, y, col):
        return (f'<rect x="{x}" y="{y + 3.5}" width="14" height="11" rx="2.5" fill="none" stroke="{col}" stroke-width="1.7"/>'
                f'<path d="M{x + 4.5} {y + 3.5}V{y + 1}h5V{y + 3.5}M{x} {y + 8.5}h14" fill="none" stroke="{col}" stroke-width="1.7"/>')

    def book(x, y, col):
        return (f'<path transform="translate({x},{y})" d="M0 2c2.8-1.4 4.6-1.4 7 0v13c-2.4-1.4-4.2-1.4-7 0zM14 2c-2.8-1.4-4.6-1.4-7 0v13c2.4-1.4 4.2-1.4 7 0z" '
                f'fill="none" stroke="{col}" stroke-width="1.5" stroke-linejoin="round"/>')

    cx_ = X
    for j, (draw, col, label) in enumerate([(pin, SKY, PROFILE["location"]), (case, ICE, PROFILE["work"]),
                                            (book, BLUE, PROFILE["learning"])]):
        w = c.width(label, "b5", 15) + 52
        body.append(glass(c, f"gch{j}", cx_, RY + 196, w, 36, 18, inner=True) + draw(cx_ + 15, RY + 206, col) +
                    c.text(cx_ + 38, RY + 219, label, "b5", 15, TEXT))
        cx_ += w + 10

    # stat tiles; the last one carries a 52-week sparkline
    star = (d["stars"], "stars") if d["stars"] else (d["contributed"], "contributed to")  # a "0" reads as empty
    stats = [(d["followers"], "followers"), star, (d["repos"], "repositories")]
    TY, TH, inner_w = RY + 256, 108, RW - 80
    tw = (inner_w - 3 * 12 - 300) / 3
    for j, (v, label) in enumerate(stats):
        x = X + j * (tw + 12)
        body.append(glass(c, f"gt{j}", x, TY, tw, TH, 22, inner=True) +
                    c.text(x + 20, TY + 58, fmt(v), "b7", 40, TEXT, extra='letter-spacing="-1"') +
                    c.text(x + 20, TY + 84, label, "mono", 12, MUTED))
    x = X + 3 * (tw + 12)
    body.append(glass(c, "gt3", x, TY, 300, TH, 22, inner=True) +
                c.text(x + 20, TY + 58, fmt(d["year_total"]), "b7", 40, TEXT, extra='letter-spacing="-1"') +
                c.text(x + 20, TY + 84, "contributions", "mono", 12, MUTED) + c.text(x + 20, TY + 98, "last 12 months", "mono", 10.5, "#6E6A64"))
    weeks = [sum(v for _, v in d["days"][i:i + 7]) for i in range(0, len(d["days"]), 7)][-52:]
    mx = max(weeks) if weeks and max(weeks) else 1
    bx0, bw_, base = x + 138, 2.6, TY + TH - 22
    for i, v in enumerate(weeks):
        bh = 3 + 56 * v / mx
        body.append(f'<rect class="sp" x="{bx0 + i * 3.0:.1f}" y="{base - bh:.1f}" width="{bw_}" height="{bh:.1f}" rx="1.3" '
                    f'fill="{heat(v, mx) if v else "#34373D"}" style="animation-delay:{i * .025:.3f}s"/>')
    c.css.append(".sp{transform-box:fill-box;transform-origin:bottom;animation:sp 1.2s cubic-bezier(.2,.8,.2,1) both}"
                 "@keyframes sp{from{transform:scaleY(0)}}")
    if d["sample"]:
        body.append(c.text(RX + RW - 40, RY + RH - 14, "SAMPLE DATA", "mono", 11, BLUSH, "end"))
    return c


# ---------------------------------------------------------------- 2 about chat
def card_about(d):
    msgs = [(t, side) for q, a in PROFILE["chat"] for t, side in ((q, "l"), (a, "r"))]
    PAD, FS, LH, MAXW = 22, 17, 24, 660
    layout, y = [], 140
    for t, side in msgs:
        lines = wrap(t, "b5", FS, MAXW)
        w = max(FONTS["b5"].width(l, FS) for l in lines) + 2 * PAD
        h = 22 + LH * len(lines)
        layout.append((lines, side, w, h, y))
        y += h + 14
    H = y + 40
    c = Card("about", 1280, H)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    GX, GY, GW, GH = 32, 32, 1216, H - 64
    body.append(glass(c, "gw", GX, GY, GW, GH, 36))

    # header: mini avatar, name, online dot
    img, alpha = portrait(d)
    c.defs.append('<clipPath id="mini"><circle cx="84" cy="80" r="24"/></clipPath>'
                  '<linearGradient id="ans" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#168AD2"/>'
                  '<stop offset="1" stop-color="#066CAC"/></linearGradient>')
    body.append(f'<circle cx="84" cy="80" r="24" fill="#2A2B2F"/>'
                f'<image href="data:image/webp;base64,{webp_b64(img, alpha, 96)}" x="56" y="54" width="56" height="56" clip-path="url(#mini)"/>'
                f'<circle cx="84" cy="80" r="24" fill="none" stroke="#fff" stroke-opacity=".14"/>'
                f'<circle cx="102" cy="98" r="6.5" fill="#16171A"/><circle cx="102" cy="98" r="4.5" fill="{GREEN}"/>')
    body.append(c.text(124, 76, PROFILE["name"], "b7", 19, TEXT) +
                c.text(124, 98, "online · usually replies in a commit", "mono", 12.5, MUTED))
    body.append(f'<line x1="{GX + 24}" y1="112" x2="{GX + GW - 24}" y2="112" stroke="#fff" stroke-opacity=".07"/>')
    # header actions (decorative)
    for k, xx in enumerate((1180, 1144)):
        body.append(f'<circle cx="{xx}" cy="80" r="15" fill="#fff" fill-opacity=".05" stroke="#fff" stroke-opacity=".08"/>')
    body.append(f'<path d="M1173 80h14M1180 73v14" stroke="{MUTED}" stroke-width="1.6" stroke-linecap="round"/>'
                f'<circle cx="1144" cy="80" r="5.5" fill="none" stroke="{MUTED}" stroke-width="1.6"/>'
                f'<path d="M1148 84l4 4" stroke="{MUTED}" stroke-width="1.6" stroke-linecap="round"/>')

    T = 22.0
    LX0, RX1 = GX + 32, GX + GW - 32
    c.css.append(".dt{animation:dt 1s ease-in-out infinite}@keyframes dt{0%,60%,100%{transform:none;opacity:.45}30%{transform:translateY(-4px);opacity:1}}")
    for i, (lines, side, w, h, y) in enumerate(layout):
        x = LX0 if side == "l" else RX1 - w
        t0 = 1.4 + i * 2.15          # bubble appears
        p0, pt = t0 / T * 100, (t0 - 1.0) / T * 100
        # typing indicator in place of the bubble
        tx = x if side == "l" else RX1 - 70
        c.css.append(f".ty{i}{{opacity:0;animation:ty{i} {T}s infinite}}"
                     f"@keyframes ty{i}{{0%,{pt:.2f}%{{opacity:0}}{pt + .8:.2f}%,{p0 - .4:.2f}%{{opacity:1}}{p0:.2f}%,100%{{opacity:0}}}}"
                     f".bb{i}{{transform-box:fill-box;transform-origin:{'0% 100%' if side == 'l' else '100% 100%'};animation:bb{i} {T}s infinite}}"
                     f"@keyframes bb{i}{{0%,{p0:.2f}%{{opacity:0;transform:translateY(10px) scale(.92)}}"
                     f"{p0 + 1.6:.2f}%,92%{{opacity:1;transform:none}}97%,100%{{opacity:0;transform:none}}}}")
        if not STATIC:
            dots = "".join(f'<circle class="dt" cx="{tx + 22 + k * 13}" cy="{y + 23}" r="4" fill="{MUTED if side == "l" else "#D7EFFF"}" '
                           f'style="animation-delay:{k * .15:.2f}s"/>' for k in range(3))
            fill = 'fill="#fff" fill-opacity=".07" stroke="#fff" stroke-opacity=".10"' if side == "l" else 'fill="url(#ans)"'
            body.append(f'<g class="ty{i}"><path d="{bubble(tx, y, 70, 46, 20, side)}" {fill}/>{dots}</g>')
        if side == "l":
            shape = (f'<path d="{bubble(x, y, w, h, 20, "l")}" fill="#fff" fill-opacity=".065"/>'
                     f'<path d="{bubble(x + .5, y + .5, w - 1, h - 1, 20, "l")}" fill="none" stroke="url(#rim)"/>')
            col = TEXT
        else:
            shape = (f'<path d="{bubble(x, y, w, h, 20, "r")}" fill="url(#ans)"/>'
                     f'<path d="{bubble(x, y, w, h * .55, 20, "r")}" fill="url(#sheen)"/>')
            col = "#F5FBFF"
        txt = "".join(c.text(x + PAD, y + 28 + k * LH, l, "b5", FS, col) for k, l in enumerate(lines))
        body.append(f'<g class="bb{i}">{shape}{txt}</g>')
    return c


# ---------------------------------------------------------------- 3 tech stack
def card_stack(d):
    c = Card("stack", 1280, 470)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    GX, GY, GW, GH = 32, 32, 1216, 406
    body.append(glass(c, "gs", GX, GY, GW, GH, 36))
    body.append(c.text(GX + 40, GY + 50, "Tech Stack", "b7", 26, TEXT) +
                c.text(GX + GW - 40, GY + 48, f"{sum(len(t) for _, t in PROFILE['stack'])} tools · daily drivers", "mono", 12.5, MUTED, "end"))
    c.defs.append('<radialGradient id="orb" cx=".36" cy=".3" r=".75"><stop offset="0" stop-color="#55585F"/>'
                  '<stop offset=".45" stop-color="#26282C"/><stop offset="1" stop-color="#0D0E10"/></radialGradient>'
                  '<radialGradient id="spec" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".85"/>'
                  '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
                  '<radialGradient id="drop" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#000" stop-opacity=".6"/>'
                  '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>')
    BR = 25  # ball radius at scale 1
    titles = [SKY, BLUE, ICE]
    N, T = 48, 36
    for ri, (title, slugs) in enumerate(PROFILE["stack"]):
        cx, cy, rx, ry = GX + 203 + ri * 405, GY + 226, 158, 72
        direction = 1 if ri % 2 == 0 else -1
        body.append(c.text(cx, GY + 96, title, "mono", 12.5, titles[ri], "middle", extra='letter-spacing="2"'))
        # balls: one definition each, used in the back and front layers
        for slug in slugs:
            hexc = ICONS[slug]["hex"]
            c.defs.append(f'<radialGradient id="gl-{slug}" cx=".5" cy=".85" r=".6"><stop offset="0" stop-color="#{hexc}" stop-opacity=".55"/>'
                          f'<stop offset="1" stop-color="#{hexc}" stop-opacity="0"/></radialGradient>'
                          f'<g id="ball-{slug}"><ellipse cx="0" cy="{BR + 9}" rx="{BR * .9}" ry="5" fill="url(#drop)"/>'
                          f'<circle r="{BR}" fill="url(#orb)"/><circle r="{BR}" fill="url(#gl-{slug})"/>'
                          f'{icon(slug, 0, 0, 22, on_dark(hexc))}'
                          f'<ellipse cx="-7" cy="-11" rx="9" ry="5.5" fill="url(#spec)" opacity=".55"/>'
                          f'<circle r="{BR - .5}" fill="none" stroke="#fff" stroke-opacity=".16"/></g>')
        frames, start = [], None
        for k in range(N + 1):
            th = direction * 2 * math.pi * k / N
            x, y = cx + rx * math.sin(th), cy + ry * math.cos(th)  # k=0 at the front centre
            depth = (math.cos(th) + 1) / 2                         # 1 front, 0 back
            sc, op = .58 + .5 * depth, .35 + .65 * depth
            frames.append(f"{100 * k / N:.3f}%{{transform:translate({x:.1f}px,{y:.1f}px) scale({sc:.3f});opacity:{op:.2f}}}")
        c.css.append(f".r{ri}{{animation:r{ri} {T}s linear infinite}}@keyframes r{ri}{{{''.join(frames)}}}")
        c.defs.append(f'<clipPath id="bk{ri}"><rect x="{cx - 260}" y="0" width="520" height="{cy}"/></clipPath>'
                      f'<clipPath id="fr{ri}"><rect x="{cx - 260}" y="{cy}" width="520" height="400"/></clipPath>')

        def layer(clip):
            items = []
            for i, slug in enumerate(slugs):
                ph = i / len(slugs)
                th = direction * 2 * math.pi * ph
                depth = (math.cos(th) + 1) / 2
                sx, sy = cx + rx * math.sin(th), cy + ry * math.cos(th)
                items.append(f'<g class="r{ri}" style="animation-delay:-{ph * T:.2f}s" opacity="{.35 + .65 * depth:.2f}" '
                             f'transform="translate({sx:.1f},{sy:.1f}) scale({.58 + .5 * depth:.3f})"><use href="#ball-{slug}"/></g>')
            return f'<g clip-path="url(#{clip})">{"".join(items)}</g>'

        body.append(layer(f"bk{ri}"))
        body.append(f'<ellipse cx="{cx}" cy="{cy + 6}" rx="{rx + 6}" ry="{ry + 4}" fill="none" stroke="#fff" stroke-opacity=".10" stroke-width="1"/>'
                    f'<ellipse cx="{cx}" cy="{cy + 6}" rx="{rx - 30}" ry="{ry - 14}" fill="{titles[ri]}" opacity=".035"/>')
        body.append(layer(f"fr{ri}"))
    return c


# ---------------------------------------------------------------- 4a stats (half card)
def rank_of(d):
    """github-readme-stats style percentile: exponential CDF for activity, log-normal for audience."""
    exp_cdf = lambda x: 1 - 2 ** -x
    log_cdf = lambda x: x / (1 + x)
    parts = [(2, exp_cdf(d["commits"] / 250)), (3, exp_cdf(d["prs"] / 50)), (1, exp_cdf(d["issues"] / 25)),
             (1, 0), (4, log_cdf(d["stars"] / 50)), (1, log_cdf(d["followers"] / 10))]  # (1, 0): reviews not fetched
    pct = (1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts)) * 100
    for lvl, cut in zip(["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"], [1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]):
        if pct <= cut:
            return lvl, pct
    return "C", pct


def half(name, d):
    c = Card(name, 630, 340)
    glass_defs(c)
    wallpaper(c)
    c.body.append(glass(c, "gh", 24, 24, 582, 292, 32))
    return c


def card_stats(d):
    c = half("stats", d)
    body = c.body
    body.append(c.text(56, 72, "GitHub Stats", "b7", 22, TEXT) + c.text(56, 94, "all-time · log scale", "mono", 11.5, MUTED))
    cand = [("Commits", d["commits"]), ("PRs", d["prs"]), ("Issues", d["issues"]), ("Stars", d["stars"]),
            ("Repos", d["repos"]), ("Contrib", d["contributed"])]
    bars = [b for b in cand if b[1] > 0][:6]
    top = max(v for _, v in bars)
    BW, DP, GAP, floor_y, x0 = 30, 15, 30, 262, 64
    # isometric floor grid
    grid = []
    for k in range(7):
        grid.append(f'<path d="M{x0 - 14 + k * 50} {floor_y + 22}l{DP * 1.6:.0f} -{DP:.0f}" stroke="#fff" stroke-opacity=".06"/>')
    grid.append(f'<path d="M{x0 - 14} {floor_y + 22}H{x0 + 300}M{x0 + 10} {floor_y + 7}H{x0 + 324}" stroke="#fff" stroke-opacity=".07"/>')
    body.append("".join(grid))
    T = 10
    for i, (label, v) in enumerate(bars):
        x = x0 + i * (BW + GAP)
        h = 18 + 96 * math.log10(v + 1) / math.log10(top + 1)
        y = floor_y - h
        dx, dy = DP * .9, DP * .55
        faces = (f'<path d="M{x} {y}h{BW}v{h}h-{BW}z" fill="url(#bf)"/>'
                 f'<path d="M{x + BW} {y}l{dx} -{dy}v{h}l-{dx} {dy}z" fill="{DEEP}"/>'
                 f'<path d="M{x} {y}l{dx} -{dy}h{BW}l-{dx} {dy}z" fill="{ICE if i == 0 else SKY}"/>'
                 f'<path d="M{x} {y}h{BW}" stroke="#fff" stroke-opacity=".5"/>')
        p0 = 3 + i * 2.5
        c.css.append(f".g{i}{{transform-box:fill-box;transform-origin:50% 100%;animation:g{i} {T}s cubic-bezier(.2,.9,.25,1.15) infinite}}"
                     f"@keyframes g{i}{{0%,{p0:.1f}%{{transform:scaleY(0)}}{p0 + 9:.1f}%,92%{{transform:none}}98%,100%{{transform:scaleY(0)}}}}"
                     f".v{i}{{animation:v{i} {T}s ease-out infinite}}"
                     f"@keyframes v{i}{{0%,{p0 + 7:.1f}%{{opacity:0;transform:translateY(8px)}}{p0 + 11:.1f}%,92%{{opacity:1;transform:none}}96%,100%{{opacity:0}}}}")
        body.append(f'<g class="g{i}">{faces}</g>' + f'<g class="v{i}">' +
                    c.text(x + BW / 2 + dx / 2, y - dy - 10, fmt(v), "b7", 15, TEXT, "middle") + "</g>" +
                    c.text(x + BW / 2, floor_y + 40, label, "mono", 11, MUTED, "middle"))
    c.defs.append(f'<linearGradient id="bf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLUE}"/>'
                  f'<stop offset="1" stop-color="#0A4E7C"/></linearGradient>')

    # rank coin: brand-blue metal, spins edge-on every 6s
    lvl, pct = rank_of(d)
    cx, cy, R = 476, 176, 64
    c.defs.append(f'<radialGradient id="coin" cx=".35" cy=".3" r=".85"><stop offset="0" stop-color="{ICE}"/>'
                  f'<stop offset=".35" stop-color="{SKY}"/><stop offset=".75" stop-color="{DEEP}"/><stop offset="1" stop-color="#043E63"/></radialGradient>'
                  f'<linearGradient id="edge" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#043E63"/>'
                  f'<stop offset=".5" stop-color="{SKY}"/><stop offset="1" stop-color="#043E63"/></linearGradient>'
                  f'<clipPath id="coinc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>')
    c.css.append(".coin{transform-box:fill-box;transform-origin:center;animation:flip 6s ease-in-out infinite}"
                 "@keyframes flip{0%,78%{transform:scaleX(1)}86%{transform:scaleX(.06)}94%,100%{transform:scaleX(1)}}"
                 ".edge{transform-box:fill-box;transform-origin:center;opacity:0;animation:edge 6s ease-in-out infinite}"
                 "@keyframes edge{0%,80%,92%,100%{opacity:0}86%{opacity:1}}"
                 f".csh{{animation:csh 6s ease-in-out infinite}}@keyframes csh{{0%,30%{{transform:translateX(-{2 * R + 40}px)}}50%,100%{{transform:translateX({2 * R + 40}px)}}}}")
    body.append(f'<ellipse cx="{cx}" cy="{cy + R + 14}" rx="{R * .75}" ry="7" fill="#000" opacity=".45" filter="url(#rimblur)"/>')
    body.append(f'<g class="coin"><circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#coin)"/>'
                f'<circle cx="{cx}" cy="{cy}" r="{R - 9}" fill="none" stroke="#043E63" stroke-opacity=".55" stroke-width="2"/>'
                f'<circle cx="{cx}" cy="{cy}" r="{R - 11}" fill="none" stroke="#fff" stroke-opacity=".35"/>'
                + c.text(cx, cy - 22, "RANK", "mono", 10.5, "#043E63", "middle", extra='letter-spacing="3"')
                + c.text(cx + 1.2, cy + 25.2, lvl, "b8", 50, "#fff", "middle", extra='opacity=".45"')
                + c.text(cx, cy + 24, lvl, "b8", 50, "#06395B", "middle")
                + f'<g clip-path="url(#coinc)"><rect class="csh" x="{cx - 20}" y="{cy - R}" width="40" height="{2 * R}" fill="#fff" opacity=".35" transform="skewX(-20)"/></g></g>'
                f'<rect class="edge" x="{cx - 5}" y="{cy - R}" width="10" height="{2 * R}" rx="5" fill="url(#edge)"/>')
    body.append(c.text(cx, cy + R + 52, f"top {pct:.0f}%", "mono", 12, MUTED, "middle"))
    return c


# ---------------------------------------------------------------- 4b languages (half card)
def card_langs(d):
    c = half("langs", d)
    body = c.body
    body.append(c.text(56, 72, "Most Used Languages", "b7", 22, TEXT) + c.text(56, 94, "by bytes across owned repos", "mono", 11.5, MUTED))
    total = sum(b for _, b, _ in d["langs"]) or 1
    langs = [(n, b / total) for n, b, _ in d["langs"][:5]]
    rest = 1 - sum(f for _, f in langs)
    if rest > .005:
        langs.append(("Other", rest))
    cols = [ICE, SKY, BLUE, DEEP, "#3E6680", "#6F7A82"]
    cx, cy, R, r, K, TH = 190, 200, 120, 62, .5, 24

    def pt(a, rad, dy=0):
        return f"{cx + rad * math.cos(a):.1f} {cy + rad * K * math.sin(a) + dy:.1f}"

    def arc(a1, a2, rad, sweep, dy=0):
        large = 1 if a2 - a1 > math.pi else 0
        return f"A{rad} {rad * K:.1f} 0 {large} {sweep} {pt(a2 if sweep else a1, rad, dy)}"

    def clip_range(a1, a2, lo, hi):
        b1, b2 = max(a1, lo), min(a2, hi)
        return (b1, b2) if b2 > b1 + 1e-4 else None

    def darker(hexc, k):
        r_, g_, b_ = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
        return "#%02X%02X%02X" % (int(r_ * k), int(g_ * k), int(b_ * k))

    slices, a = [], -math.pi / 2
    for i, (n, f) in enumerate(langs):
        a1, a2 = a, a + f * 2 * math.pi
        a = a2
        col = cols[i % len(cols)]
        parts = []
        for lo, hi in ((-math.pi / 2, 0), (math.pi, 3 * math.pi / 2)):   # inner wall, back half (seen through the hole)
            rg = clip_range(a1, a2, lo, hi)
            if rg:
                b1, b2 = rg
                parts.append(f'<path d="M{pt(b1, r)} {arc(b1, b2, r, 1)} L{pt(b2, r, TH)} {arc(b1, b2, r, 0, TH)} Z" fill="{darker(col, .45)}"/>')
        rg = clip_range(a1, a2, 0, math.pi)                                   # outer wall, front half
        if rg:
            b1, b2 = rg
            parts.append(f'<path d="M{pt(b1, R)} {arc(b1, b2, R, 1)} L{pt(b2, R, TH)} {arc(b1, b2, R, 0, TH)} Z" fill="{darker(col, .62)}"/>')
        parts.append(f'<path d="M{pt(a1, R)} {arc(a1, a2, R, 1)} L{pt(a2, r)} {arc(a1, a2, r, 0)} Z" fill="{col}" '
                     f'stroke="#0F1012" stroke-opacity=".5" stroke-width="1"/>')
        slices.append((i, "".join(parts)))
    body.append(f'<ellipse cx="{cx}" cy="{cy + TH + 18}" rx="{R * .9}" ry="14" fill="#000" opacity=".35" filter="url(#rimblur)"/>')
    T = 12
    for i, svg in slices[1:] + slices[:1]:   # top language drawn last so its lift sits above the others
        p0 = 2 + i * 3
        mid = -math.pi / 2 + langs[0][1] * math.pi  # top language pops outward along its bisector
        ox, oy = 9 * math.cos(mid), 9 * K * math.sin(mid) - 5
        lift = f"35%{{transform:none}}45%,65%{{transform:translate({ox:.1f}px,{oy:.1f}px)}}75%{{transform:none}}" if i == 0 else ""
        c.css.append(f".s{i}{{animation:s{i} {T}s cubic-bezier(.2,.9,.3,1.1) infinite}}"
                     f"@keyframes s{i}{{0%,{p0}%{{transform:translateY(-60px);opacity:0}}{p0 + 8}%{{transform:none;opacity:1}}"
                     f"{lift}94%{{transform:none;opacity:1}}100%{{transform:none;opacity:0}}}}")
        body.append(f'<g class="s{i}">{svg}</g>')

    # legend
    lx, ly = 352, 132
    for i, (n, f) in enumerate(langs):
        y = ly + i * 30
        body.append(f'<rect x="{lx}" y="{y - 10}" width="12" height="12" rx="3.5" fill="{cols[i % len(cols)]}"/>'
                    + c.text(lx + 22, y, n, "b5", 15, TEXT) + c.text(lx + 210, y, f"{f * 100:.1f}%", "mono", 13, MUTED, "end")
                    + f'<rect x="{lx + 22}" y="{y + 8}" width="188" height="3" rx="1.5" fill="#fff" fill-opacity=".07"/>'
                    + f'<rect x="{lx + 22}" y="{y + 8}" width="{max(3, 188 * f):.1f}" height="3" rx="1.5" fill="{cols[i % len(cols)]}"/>')
    return c


# ---------------------------------------------------------------- 5 streak
def streaks(days):
    """(current, cur_start, cur_end, longest, long_start, long_end); today may still be 0 without breaking the streak."""
    best, run, start = (0, None, None), 0, None
    for dt, n in days:
        if n:
            run, start = run + 1, start if run else dt
            if run > best[0]:
                best = (run, start, dt)
        else:
            run = 0
    i = len(days) - 1
    if i >= 0 and days[i][1] == 0:
        i -= 1
    end, cur = (days[i][0] if i >= 0 else None), 0
    while i >= 0 and days[i][1]:
        cur, i = cur + 1, i - 1
    cur_start = days[i + 1][0] if cur else None
    return cur, cur_start, end if cur else None, *best


def nice(dt):
    return datetime.fromisoformat(dt).strftime("%b %-d, %Y") if dt else "–"


def card_streak(d):
    c = Card("streak", 1280, 320)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    body.append(glass(c, "gk", 32, 32, 1216, 256, 36))
    cur, cs, ce, best, bs, be = streaks(d["days"])
    cols = [(32 + 1216 / 6), 640, (32 + 1216 * 5 / 6)]
    for x in (32 + 1216 / 3, 32 + 1216 * 2 / 3):
        body.append(f'<line x1="{x:.0f}" y1="76" x2="{x:.0f}" y2="244" stroke="#fff" stroke-opacity=".08"/>')
    c.css.append(".pop{animation:pop 9s cubic-bezier(.2,.9,.3,1.2) infinite}"
                 "@keyframes pop{0%{opacity:0;transform:translateY(10px)}8%,94%{opacity:1;transform:none}100%{opacity:0}}")

    def side(x, value, label, rng, delay):
        return (f'<g class="pop" style="animation-delay:{delay}s">'
                + c.text(x, 160, fmt(value) if value >= 10000 else f"{value:,}", "b8", 56, TEXT, "middle", extra='letter-spacing="-1.5"')
                + c.text(x, 196, label, "b5", 16, SKY, "middle")
                + c.text(x, 222, rng, "mono", 12, MUTED, "middle") + "</g>")

    body.append(side(cols[0], d["total_all"], "Total Contributions", f"{nice(d['created'])} – Present", 0))
    body.append(side(cols[2], best, "Longest Streak", f"{nice(bs)} – {nice(be)}", .3))

    # current streak: progress ring (vs longest) + blue flame
    cx, cy, R = cols[1], 120, 46
    L = 2 * math.pi * R
    prog = cur / best if best else 0
    c.defs.append(f'<linearGradient id="pr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ICE}"/>'
                  f'<stop offset="1" stop-color="{DEEP}"/></linearGradient>'
                  f'<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{DEEP}"/>'
                  f'<stop offset=".55" stop-color="{SKY}"/><stop offset="1" stop-color="{ICE}"/></linearGradient>')
    c.css.append(f".ring2{{animation:ring2 9s cubic-bezier(.3,.8,.3,1) infinite}}"
                 f"@keyframes ring2{{0%{{stroke-dashoffset:{L:.1f}}}18%,94%{{stroke-dashoffset:{L * (1 - prog):.1f}}}100%{{stroke-dashoffset:{L:.1f}}}}}"
                 ".flame{transform-box:fill-box;transform-origin:50% 100%;animation:flk 1.6s ease-in-out infinite alternate}"
                 "@keyframes flk{0%{transform:scale(1,1) skewX(0)}50%{transform:scale(.96,1.08) skewX(-3deg)}100%{transform:scale(1.03,.97) skewX(2deg)}}"
                 ".core{transform-box:fill-box;transform-origin:50% 100%;animation:flk 1.1s ease-in-out infinite alternate-reverse}")
    body.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="#fff" stroke-opacity=".08" stroke-width="7"/>'
                f'<circle class="ring2" cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="url(#pr)" stroke-width="7" stroke-linecap="round" '
                f'stroke-dasharray="{L:.1f}" stroke-dashoffset="{L * (1 - prog):.1f}" transform="rotate(-90 {cx} {cy})"/>')
    fx, fy = cx, cy - R  # flame sits on top of the ring
    body.append(f'<circle cx="{fx}" cy="{fy}" r="20" fill="#16181B" stroke="#fff" stroke-opacity=".10"/>'
                f'<g transform="translate({fx - 9},{fy - 13})"><path class="flame" d="M9 0C10 6 18 9 18 17a9 9 0 0 1-18 0c0-4 2-6 4-8 0 3 1 5 3 5C5 9 7 4 9 0z" fill="url(#fl)"/></g>'
                f'<g transform="translate({fx - 4},{fy - 1})"><path class="core" d="M4 0c1 3 4 4 4 8a4 4 0 0 1-8 0c0-2 1-3 2-4 0 1 1 2 2 2C3 4 3 2 4 0z" fill="#fff" opacity=".9"/></g>')
    body.append(c.text(cx, cy + 13, str(cur), "b8", 38, TEXT, "middle"))
    body.append(c.text(cx, 196, "Current Streak", "b5", 16, SKY, "middle")
                + c.text(cx, 222, f"{nice(cs)} – {nice(ce)}" if cur else "start one today", "mono", 12, MUTED, "middle"))
    return c


# ---------------------------------------------------------------- 6 contribution tetris
def card_tetris(d):
    c = Card("tetris", 1280, 380)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    body.append(glass(c, "gtt", 32, 32, 1216, 316, 36))
    days = d["days"]
    first = date.fromisoformat(days[0][0])
    sunday = first - timedelta(days=(first.weekday() + 1) % 7)
    nz = sorted(n for _, n in days if n)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]

    def level(n):
        return 0 if n == 0 else 1 + sum(n > t for t in q)  # GitHub-style quartiles

    CS, G = 15, 4
    STEP = CS + G
    x0, y0 = 156, 146
    ncols = (date.fromisoformat(days[-1][0]) - sunday).days // 7 + 1
    total = sum(n for _, n in days)
    busiest = max(days, key=lambda t: t[1])
    body.append(c.text(72, 76, "Contribution Tetris", "b7", 22, TEXT) +
                c.text(1208, 76, f"{total:,} contributions in the last year", "mono", 12.5, MUTED, "end"))

    T = 16.0
    col_t = lambda j: .4 + j * 9.0 / max(ncols - 1, 1)  # column j lands at this second
    cells, mask, slots = [], [], []
    for dt, n in days:
        dd = date.fromisoformat(dt)
        j, r = (dd - sunday).days // 7, (dd.weekday() + 1) % 7
        x, y = x0 + j * STEP, y0 + r * STEP
        slots.append(f'<rect x="{x}" y="{y}" width="{CS}" height="{CS}" rx="3.5" fill="#fff" fill-opacity=".045"/>')
        if not n:
            continue
        mask.append(f'<rect x="{x}" y="{y}" width="{CS}" height="{CS}" rx="3.5" fill="#fff"/>')
        cells.append(f'<rect class="k{j}" x="{x}" y="{y}" width="{CS}" height="{CS}" rx="3.5" fill="{HEAT[[0, 2, 3, 4, 5][level(n)]]}" '
                     f'style="animation-delay:{(6 - r) * .035:.3f}s"><title>{n} on {dt}</title></rect>')
    for j in range(ncols):
        t0 = col_t(j)
        pd, ld = t0 / T * 100, (t0 + .38) / T * 100
        cl = 82 + j * .08  # the clear sweeps left to right
        c.css.append(f".k{j}{{transform-box:fill-box;transform-origin:center;animation:k{j} {T}s infinite}}"
                     f"@keyframes k{j}{{0%,{pd:.2f}%{{transform:translateY(-{y0 - 96}px);opacity:0;animation-timing-function:cubic-bezier(.5,0,1,.6)}}"
                     f"{pd + .3:.2f}%{{opacity:1}}{ld:.2f}%{{transform:none;animation-timing-function:ease-out}}"
                     f"{ld + .8:.2f}%{{transform:translateY(-4px)}}{ld + 1.6:.2f}%,{cl:.2f}%{{transform:none;opacity:1}}"
                     f"{cl + 2:.2f}%{{transform:scale(1.35);opacity:1}}{cl + 4.5:.2f}%,100%{{transform:scale(0);opacity:0}}}}")
    body.append("".join(slots))
    body.append(f'<g>{"".join(cells)}</g>')
    # light sweep through the filled squares only
    gw = ncols * STEP
    c.defs.append(f'<mask id="cm" maskUnits="userSpaceOnUse">{"".join(mask)}</mask>'
                  '<linearGradient id="sw" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.css.append(f".sw{{animation:sw {T}s ease-in-out infinite}}@keyframes sw{{0%,60%{{transform:translateX(-160px)}}78%,100%{{transform:translateX({gw + 160}px)}}}}")
    body.append(f'<g mask="url(#cm)"><rect class="sw" x="{x0 - 80}" y="{y0}" width="120" height="{7 * STEP}" fill="url(#sw)" transform="skewX(-20)"/></g>')

    # gantry crane: rail, trolley, cable, claw with a block, riding in sync with the drops
    ry = 100
    body.append(f'<rect x="{x0 - 24}" y="{ry - 3}" width="{gw + 40}" height="6" rx="3" fill="#2A2D33"/>'
                f'<rect x="{x0 - 24}" y="{ry - 3}" width="{gw + 40}" height="2" rx="1" fill="#fff" fill-opacity=".12"/>'
                + "".join(f'<rect x="{x0 - 24 + k * 40}" y="{ry + 3}" width="2" height="4" fill="#3A3E45"/>' for k in range(int((gw + 40) / 40) + 1))
                + f'<rect x="{x0 - 30}" y="{ry - 10}" width="8" height="20" rx="3" fill="#3A3E45"/><rect x="{x0 + gw + 14}" y="{ry - 10}" width="8" height="20" rx="3" fill="#3A3E45"/>')
    xs = x0 + CS / 2
    frames = [f"0%{{transform:translateX(0)}}{col_t(0) / T * 100:.2f}%{{transform:translateX(0)}}",
              f"{col_t(ncols - 1) / T * 100:.2f}%{{transform:translateX({(ncols - 1) * STEP}px)}}",
              f"80%{{transform:translateX({(ncols - 1) * STEP}px)}}", "96%,100%{transform:translateX(0)}"]
    c.css.append(f".tr{{animation:tr {T}s linear infinite}}@keyframes tr{{{''.join(frames)}}}"
                 f".blk{{animation:blk {T}s steps(1,end) infinite}}@keyframes blk{{0%{{opacity:1}}{(col_t(ncols - 1) + .2) / T * 100:.2f}%{{opacity:0}}96%{{opacity:1}}}}"
                 ".cab{transform-box:fill-box;transform-origin:top;animation:cab .53s ease-in-out infinite alternate}@keyframes cab{to{transform:scaleY(1.25)}}")
    body.append(f'<g class="tr">'
                f'<rect x="{xs - 15}" y="{ry - 11}" width="30" height="14" rx="4" fill="{SKY}"/><rect x="{xs - 15}" y="{ry - 11}" width="30" height="5" rx="3" fill="#fff" fill-opacity=".35"/>'
                f'<circle cx="{xs - 8}" cy="{ry + 3}" r="3" fill="#16181B" stroke="{ICE}"/><circle cx="{xs + 8}" cy="{ry + 3}" r="3" fill="#16181B" stroke="{ICE}"/>'
                f'<g class="cab"><line x1="{xs}" y1="{ry + 4}" x2="{xs}" y2="{ry + 20}" stroke="{MUTED}" stroke-width="1.4"/></g>'
                f'<path d="M{xs - 9} {ry + 30}v-6h18v6M{xs - 9} {ry + 24}l-2 10M{xs + 9} {ry + 24}l2 10" fill="none" stroke="{ICE}" stroke-width="2" stroke-linecap="round"/>'
                f'<rect class="blk" x="{xs - CS / 2}" y="{ry + 30}" width="{CS}" height="{CS}" rx="3.5" fill="{SKY}"/></g>')

    # busiest day tooltip and today's pulse
    bd = date.fromisoformat(busiest[0])
    bx = x0 + (bd - sunday).days // 7 * STEP + CS / 2
    by = y0 + ((bd.weekday() + 1) % 7) * STEP
    tip = f"{busiest[1]} on {bd.strftime('%b %-d')}"
    tw = c.width(tip, "mono", 11.5) + 20
    tx = min(max(bx - tw / 2, x0), x0 + gw - tw)
    c.css.append(f".tip{{animation:tip {T}s infinite}}@keyframes tip{{0%,{(col_t(ncols - 1) + .8) / T * 100:.1f}%{{opacity:0}}"
                 f"{(col_t(ncols - 1) + 1.2) / T * 100:.1f}%,80%{{opacity:1}}82%,100%{{opacity:0}}}}"
                 ".tod{transform-box:fill-box;transform-origin:center;animation:tod 1.6s ease-out infinite}@keyframes tod{from{transform:scale(1);opacity:.9}to{transform:scale(2.2);opacity:0}}")
    body.append(f'<g class="tip"><rect x="{tx:.1f}" y="{by - 34}" width="{tw:.1f}" height="24" rx="8" fill="#0E0F11" stroke="#fff" stroke-opacity=".18"/>'
                f'<path d="M{bx - 5} {by - 10}l5 6 5-6z" fill="#0E0F11"/>' + c.text(tx + tw / 2, by - 18, tip, "mono", 11.5, TEXT, "middle") + "</g>")
    td = date.fromisoformat(days[-1][0])
    tdx, tdy = x0 + (td - sunday).days // 7 * STEP, y0 + ((td.weekday() + 1) % 7) * STEP
    body.append(f'<rect class="tod" x="{tdx}" y="{tdy}" width="{CS}" height="{CS}" rx="4" fill="none" stroke="{ICE}" stroke-width="1.5"/>')

    # labels and legend
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        body.append(c.text(x0 - 12, y0 + r * STEP + 11.5, lab, "mono", 11, MUTED, "end"))
    seen = set()
    for dt, _ in days:
        dd = date.fromisoformat(dt)
        if dd.day <= 7 and dd.month not in seen and (dd - sunday).days // 7 < ncols - 1:
            seen.add(dd.month)
            body.append(c.text(x0 + (dd - sunday).days // 7 * STEP, y0 + 7 * STEP + 20, dd.strftime("%b"), "mono", 11, MUTED))
    lx = x0 + gw - 5 * STEP - 76
    ly = y0 + 7 * STEP + 50
    body.append(c.text(lx, ly + 11, "Less", "mono", 11, MUTED, "end"))
    for k, col in enumerate([HEAT[0], HEAT[2], HEAT[3], HEAT[4], HEAT[5]]):
        body.append(f'<rect x="{lx + 8 + k * STEP}" y="{ly}" width="{CS}" height="{CS}" rx="3.5" fill="{col}"' +
                    (' fill-opacity=".6"' if k == 0 else "") + "/>")
    body.append(c.text(lx + 8 + 5 * STEP + 4, ly + 11, "More", "mono", 11, MUTED))
    body.append(c.text(x0, ly + 11, f"busiest day: {tip}", "mono", 11, MUTED))
    return c


# ---------------------------------------------------------------- 7 activity ribbon (last 60 days)
def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def card_activity(d):
    c = Card("activity", 1280, 420)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    body.append(glass(c, "gac", 32, 32, 1216, 356, 36))
    days = d["days"][-60:]
    vals = [n for _, n in days]
    mx = max(vals) or 1
    body.append(c.text(72, 76, "Contribution Activity", "b7", 22, TEXT) +
                c.text(72, 98, "last 60 days · sqrt scale", "mono", 11.5, MUTED) +
                c.text(1208, 76, f"{sum(vals):,} contributions · avg {sum(vals) / len(vals):.1f}/day", "mono", 12.5, MUTED, "end"))
    x0, x1, base, HMAX = 104, 1150, 334, 170
    DX, DY = 22, -16  # depth of the ribbon
    step = (x1 - x0) / (len(vals) - 1)
    pts = [(x0 + i * step, base - HMAX * math.sqrt(v / mx)) for i, v in enumerate(vals)]  # sqrt: one spike must not flatten the rest

    # isometric floor grid
    g = []
    for k in range(0, len(vals), 5):
        x = x0 + k * step
        g.append(f'<path d="M{x:.1f} {base}l{DX * 2.2:.1f} {DY * 2.2:.1f}" stroke="#fff" stroke-opacity=".06"/>')
    for k in range(3):
        g.append(f'<path d="M{x0 + DX * k * 1.1:.1f} {base + DY * k * 1.1:.1f}H{x1 + DX * k * 1.1:.1f}" stroke="#fff" stroke-opacity=".07"/>')
    for k in range(1, 4):  # faint value guides on the back wall
        y = base - HMAX * k / 4
        g.append(f'<path d="M{x0 + DX:.1f} {y + DY:.1f}H{x1 + DX:.1f}" stroke="#fff" stroke-opacity=".045" stroke-dasharray="2 6"/>')
        g.append(c.text(x0 - 14, y + 4, fmt(round(mx * (k / 4) ** 2)), "mono", 10.5, "#6E6A64", "end"))
    body.append("".join(g))

    # ribbon: front face, then roof quads shaded by height
    front = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    c.defs.append(f'<linearGradient id="ff" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{SKY}" stop-opacity=".55"/>'
                  f'<stop offset="1" stop-color="{DEEP}" stop-opacity=".08"/></linearGradient>')
    roof = []
    for i in range(len(pts) - 1):
        (xa, ya), (xb, yb) = pts[i], pts[i + 1]
        t = ((base - ya) + (base - yb)) / 2 / HMAX
        col = mix(DEEP, SKY, min(1, t * 1.6)) if t < .62 else mix(SKY, ICE, (t - .62) / .38)
        roof.append(f'<path d="M{xa:.1f} {ya:.1f}L{xb:.1f} {yb:.1f}l{DX} {DY}L{xa + DX:.1f} {ya + DY:.1f}Z" fill="{col}" stroke="{col}" stroke-width=".6"/>')
    ribbon = (f'<polygon points="{x0},{base} {front} {x1},{base}" fill="url(#ff)"/>' + "".join(roof) +
              f'<polyline points="{front}" fill="none" stroke="{ICE}" stroke-width="1.6" stroke-linejoin="round"/>'
              f'<path d="M{x1} {pts[-1][1]:.1f}l{DX} {DY}V{base + DY}l-{DX} {-DY}Z" fill="{DEEP}" opacity=".7"/>')
    T = 12
    c.css.append(f".rib{{transform-box:fill-box;transform-origin:50% 100%;animation:rib {T}s cubic-bezier(.2,.8,.2,1) infinite}}"
                 "@keyframes rib{0%{transform:scaleY(0)}14%,92%{transform:none}100%{transform:scaleY(0)}}")
    body.append(f'<g class="rib">{ribbon}</g>')

    # dot riding the ridge (SMIL motion)
    ridge = "M" + " L".join(f"{x + DX / 2:.1f} {y + DY / 2:.1f}" for x, y in pts)
    if not STATIC:
        body.append(f'<g opacity="0"><animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;.14;.18;.9;1" dur="{T}s" repeatCount="indefinite"/>'
                    f'<circle r="9" fill="{ICE}" opacity=".25"/><circle r="4.5" fill="#fff" stroke="{SKY}" stroke-width="2"/>'
                    f'<animateMotion path="{ridge}" dur="{T}s" keyPoints="0;0;1;1" keyTimes="0;.16;.9;1" calcMode="linear" repeatCount="indefinite"/></g>')

    # peak tag
    pi = max(range(len(vals)), key=lambda i: vals[i])
    px, py = pts[pi][0] + DX / 2, pts[pi][1] + DY / 2
    tag = f"peak · {vals[pi]} · {datetime.fromisoformat(days[pi][0]).strftime('%b %-d')}"
    tw = c.width(tag, "mono", 11.5) + 22
    tx = min(max(px - tw / 2, x0), x1 - tw)
    c.css.append(f".pk{{animation:pk {T}s infinite}}@keyframes pk{{0%,16%{{opacity:0;transform:translateY(6px)}}22%,90%{{opacity:1;transform:none}}96%,100%{{opacity:0}}}}")
    body.append(f'<g class="pk"><line x1="{px:.1f}" y1="{py - 8:.1f}" x2="{px:.1f}" y2="{py - 26:.1f}" stroke="{ICE}" stroke-opacity=".6"/>'
                f'<rect x="{tx:.1f}" y="{py - 52:.1f}" width="{tw:.1f}" height="26" rx="13" fill="#0E0F11" stroke="#fff" stroke-opacity=".18"/>'
                + c.text(tx + tw / 2, py - 34.5, tag, "mono", 11.5, TEXT, "middle") + "</g>")
    for i in range(0, len(days), 10):
        body.append(c.text(pts[i][0], base + 26, datetime.fromisoformat(days[i][0]).strftime("%b %-d"), "mono", 11, MUTED, "middle"))
    body.append(c.text(pts[-1][0], base + 26, "today", "mono", 11, SKY, "middle"))
    return c


# ---------------------------------------------------------------- 8 trophy cabinet
METALS = {  # light, mid, dark, engraving letter
    "gold": ("#FFF1B8", "#E9B949", "#8F6210", "S"), "silver": ("#FFFFFF", "#C3CCD4", "#6F7881", "A"),
    "bronze": ("#FFD8B5", "#C9844A", "#6E3D1A", "B"), "locked": ("#4A4D53", "#2E3035", "#1A1B1E", "–"),
}


def card_trophies(d):
    c = Card("trophies", 1280, 470)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    body.append(glass(c, "gtr", 32, 32, 1216, 406, 36))
    years = (date.today() - date.fromisoformat(d["created"])).days / 365.25
    specs = [("Commits", d["commits"], (100, 1000, 5000)), ("Stars", d["stars"], (10, 100, 1000)),
             ("Pull Reqs", d["prs"], (10, 100, 500)), ("Repositories", d["repos"], (5, 20, 50)),
             ("Followers", d["followers"], (10, 100, 1000)), ("Issues", d["issues"], (10, 100, 500)),
             ("Years", round(years, 1), (1, 3, 5))]
    rows = []
    for name, v, (b, s_, g) in specs:
        tier = "gold" if v >= g else "silver" if v >= s_ else "bronze" if v >= b else "locked"
        nxt = {"locked": b, "bronze": s_, "silver": g, "gold": None}[tier]
        lo = {"locked": 0, "bronze": b, "silver": s_, "gold": g}[tier]
        prog = 1 if nxt is None else (v - lo) / (nxt - lo)
        rows.append((["gold", "silver", "bronze", "locked"].index(tier), -prog, name, v, tier, nxt, prog))
    rows.sort()  # auto-rank: best tier first, then closest to the next one
    got = sum(r[4] != "locked" for r in rows)
    body.append(c.text(72, 78, "Trophy Cabinet", "b7", 22, TEXT) +
                c.text(1208, 76, f"{got}/7 unlocked · auto-ranked", "mono", 12.5, MUTED, "end"))
    for tier, (l, m, dk, _) in METALS.items():
        c.defs.append(f'<linearGradient id="m-{tier}" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{dk}"/>'
                      f'<stop offset=".3" stop-color="{m}"/><stop offset=".5" stop-color="{l}"/><stop offset=".72" stop-color="{m}"/>'
                      f'<stop offset="1" stop-color="{dk}"/></linearGradient>')
    c.defs.append('<linearGradient id="band" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".7"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                  '<linearGradient id="spot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".16"/>'
                  '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                  '<linearGradient id="ped" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1B1C20"/>'
                  '<stop offset=".45" stop-color="#3A3D44"/><stop offset="1" stop-color="#16171A"/></linearGradient>'
                  '<clipPath id="cup"><path d="M-27 -44H27C27 -10 15 4 0 6C-15 4 -27 -10 -27 -44Z"/></clipPath>')
    c.css.append(".fl{animation:fl 3.2s ease-in-out infinite alternate}@keyframes fl{to{transform:translateY(-7px)}}"
                 ".tt{animation:tt 4.5s linear infinite}@keyframes tt{from{transform:translateX(-80px)}to{transform:translateX(80px)}}"
                 ".sp{animation:spl 5s ease-in-out infinite alternate}@keyframes spl{from{opacity:.55}to{opacity:1}}"
                 ".pb{transform-box:fill-box;transform-origin:left;animation:pb 10s cubic-bezier(.2,.8,.2,1) infinite}"
                 "@keyframes pb{0%{transform:scaleX(0)}15%,92%{transform:none}100%{transform:scaleX(0)}}")
    colw = 1216 / 7
    for k, (_, _, name, v, tier, nxt, prog) in enumerate(rows):
        cx, ty, py = 32 + colw * (k + .5), 232, 300
        l, m, dk, letter = METALS[tier]
        locked = tier == "locked"
        # spotlight
        body.append(f'<path class="sp" style="animation-delay:{k * .4:.1f}s" d="M{cx - 10} 104L{cx + 10} 104L{cx + 62} {py}L{cx - 62} {py}Z" fill="url(#spot)"/>'
                    f'<ellipse cx="{cx}" cy="{py}" rx="58" ry="12" fill="#fff" opacity=".05"/>')
        # trophy
        handles = (f'<path d="M-26 -36C-44 -36 -44 -12 -20 -8M26 -36C44 -36 44 -12 20 -8" fill="none" stroke="url(#m-{tier})" stroke-width="5" stroke-linecap="round"/>')
        cup = (f'<path d="M-27 -44H27C27 -10 15 4 0 6C-15 4 -27 -10 -27 -44Z" fill="url(#m-{tier})"/>'
               + ("" if locked else f'<g clip-path="url(#cup)"><rect class="tt" style="animation-delay:-{k * .65:.2f}s" x="-12" y="-46" width="24" height="56" fill="url(#band)" opacity=".55"/></g>')
               + f'<ellipse cx="0" cy="-44" rx="27" ry="5" fill="{dk}"/><ellipse cx="0" cy="-44" rx="24" ry="3.5" fill="#000" opacity=".35"/>'
               f'<rect x="-4" y="5" width="8" height="15" fill="url(#m-{tier})"/>'
               f'<path d="M-18 20H18L22 32H-22Z" fill="url(#m-{tier})"/><rect x="-24" y="32" width="48" height="6" rx="2" fill="{dk}"/>')
        engr = (c.text(1, -12, letter, "b8", 26, "#fff", "middle", extra='opacity=".35"') + c.text(0, -13, letter, "b8", 26, dk, "middle"))
        if locked:
            engr = (f'<rect x="-7" y="-22" width="14" height="11" rx="2" fill="{l}"/>'
                    f'<path d="M-4.5 -22v-4a4.5 4.5 0 0 1 9 0v4" fill="none" stroke="{l}" stroke-width="2"/>')
        body.append(f'<g transform="translate({cx:.1f},{ty})"><g class="fl" style="animation-delay:-{k * .45:.2f}s"'
                    + (' opacity=".75"' if locked else "") + f'>{handles}{cup}{engr}</g></g>')
        # shadow + pedestal
        body.append(f'<path d="M{cx - 50} {py}V{py + 46}A50 9 0 0 0 {cx + 50} {py + 46}V{py}Z" fill="url(#ped)"/>'
                    f'<ellipse cx="{cx}" cy="{py}" rx="50" ry="9" fill="#44474E"/><ellipse cx="{cx}" cy="{py}" rx="50" ry="9" fill="none" stroke="#fff" stroke-opacity=".18"/>'
                    + f'<ellipse cx="{cx}" cy="{py + 1}" rx="22" ry="4" fill="#000" opacity=".55" filter="url(#rimblur)"/>'
                    + c.text(cx, py + 32, name.upper(), "mono", 10.5, l if not locked else MUTED, "middle", extra='letter-spacing="1.5"'))
        # value + progress to the next tier
        val = f"{v:,}" if isinstance(v, int) else f"{v}"
        goal = "maxed" if nxt is None else f"next {fmt(nxt)}"
        body.append(c.text(cx, py + 84, val, "b7", 18, TEXT, "middle") +
                    f'<rect x="{cx - 50}" y="{py + 96}" width="100" height="4" rx="2" fill="#fff" fill-opacity=".08"/>'
                    f'<rect class="pb" style="animation-delay:{k * .12:.2f}s" x="{cx - 50}" y="{py + 96}" width="{max(3, 100 * prog):.1f}" height="4" rx="2" fill="{m if not locked else MUTED}"/>'
                    + c.text(cx, py + 118, goal, "mono", 10.5, MUTED, "middle"))
    return c


# ---------------------------------------------------------------- 9 achievements
GLYPHS = {  # original line glyphs on a 40x40 box centred at 0,0
    "pull-shark": "M-14 6C-6 6 0 -4 2 -16C6 -8 10 0 14 6M-18 12c4 -3 8 -3 12 0s8 3 12 0 8 -3 12 0",
    "quickdraw": "M3 -16L-9 2H1L-3 16L9 -2H-1Z",
    "pair-extraordinaire": "M-6 0m-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M6 0m-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0",
    "yolo": "M-12 -12h24v24h-24zM-5 -5h.1M5 5h.1M5 -5h.1M-5 5h.1M0 0h.1",
    "starstruck": "M0 -15L4.4 -5.5L14.5 -4.6L6.8 2.2L9.1 12.2L0 7L-9.1 12.2L-6.8 2.2L-14.5 -4.6L-4.4 -5.5Z",
    "galaxy-brain": "M-8 0a8 8 0 1 0 16 0a8 8 0 1 0 -16 0M-17 4C-12 -2 12 -8 17 -4",
    "heart-on-your-sleeve": "M0 12C-10 4 -14 -2 -14 -6a7 7 0 0 1 14 -2a7 7 0 0 1 14 2c0 4 -4 10 -14 18Z",
    "open-sourcerer": "M-12 12L6 -6M8 -14v6M5 -11h6M13 -4v4M11 -2h4",
}
NEXT_UP = [("starstruck", "Starstruck"), ("galaxy-brain", "Galaxy Brain"),
           ("heart-on-your-sleeve", "Heart On Your Sleeve"), ("open-sourcerer", "Open Sourcerer")]
TIER_CHIP = {"x2": "#C9844A", "x3": "#C3CCD4", "x4": "#E9B949"}


def card_achievements(d):
    earned = d.get("achievements")
    sample = earned is None
    if sample:
        earned = [("pull-shark", "Pull Shark", "x2"), ("quickdraw", "Quickdraw", None), ("yolo", "YOLO", None)]
    have = {e[0] for e in earned}
    items = [(sl, t, tier, True) for sl, t, tier in earned] + [(sl, t, None, False) for sl, t in NEXT_UP if sl not in have]
    items = items[:8]
    c = Card("achievements", 1280, 380)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    body.append(glass(c, "gac2", 32, 32, 1216, 316, 36))
    body.append(c.text(72, 78, "GitHub Achievements", "b7", 22, TEXT) +
                c.text(1208, 76, f"{len(earned)} earned · next up dimmed" + (" · SAMPLE" if sample else ""), "mono", 12.5, MUTED, "end"))
    c.defs.append(f'<linearGradient id="hx" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{SKY}"/>'
                  f'<stop offset=".55" stop-color="{DEEP}"/><stop offset="1" stop-color="#053A5E"/></linearGradient>'
                  '<linearGradient id="hxl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3A3D43"/>'
                  '<stop offset="1" stop-color="#1D1E22"/></linearGradient>')
    T = 12
    c.css.append(".hx{transform-box:fill-box;transform-origin:center;animation:hx 12s cubic-bezier(.2,.9,.3,1.15) infinite}"
                 "@keyframes hx{0%{transform:scale(0) rotate(-150deg);opacity:0}7%,40%{transform:none;opacity:1}"
                 "43%{transform:scaleX(0)}46%,94%{transform:none;opacity:1}100%{transform:scale(.6);opacity:0}}")

    def hexagon(r):
        return " ".join(f"{r * math.cos(math.pi / 6 + k * math.pi / 3):.1f},{r * math.sin(math.pi / 6 + k * math.pi / 3):.1f}" for k in range(6))

    n = len(items)
    gap = 1216 / n
    for k, (slug, title, tier, ok) in enumerate(items):
        cx, cy = 32 + gap * (k + .5), 190
        g = GLYPHS.get(slug, GLYPHS["starstruck"])
        dots = slug == "yolo"
        badge = (f'<polygon points="{hexagon(54)}" fill="{"url(#hx)" if ok else "url(#hxl)"}"/>'
                 f'<polygon points="{hexagon(46)}" fill="none" stroke="{ICE if ok else "#4A4D53"}" stroke-opacity="{.55 if ok else 1}" stroke-width="1.5"/>'
                 f'<polygon points="{hexagon(54)}" fill="url(#sheen)"/>'
                 f'<path transform="scale(1.4)" d="{g}" fill="none" stroke="{"#fff" if ok else "#6A6E75"}" stroke-width="{3.4 if dots else 1.8}" stroke-linecap="round" stroke-linejoin="round"/>')
        if tier:
            badge += (f'<rect x="20" y="28" width="34" height="22" rx="11" fill="{TIER_CHIP.get(tier, "#C3CCD4")}" stroke="#0F1012" stroke-width="2"/>'
                      + c.text(37, 43.5, tier, "b7", 13, "#16171A", "middle"))
        body.append(f'<g transform="translate({cx:.1f},{cy})"><g class="hx" style="animation-delay:{k * .25:.2f}s"'
                    + ("" if ok else ' opacity=".7"') + f'>{badge}</g></g>')
        body.append(c.text(cx, cy + 88, title, "b5", 15, TEXT if ok else MUTED, "middle") +
                    c.text(cx, cy + 108, ("earned" + (f" · {tier}" if tier else "")) if ok else "locked", "mono", 11, SKY if ok else "#6E6A64", "middle"))
    return c


# ---------------------------------------------------------------- 11 projects (one half card each, so README can link them)
def project_cards(d):
    cards = []
    for k, pr in enumerate(PROFILE["projects"]):
        c = Card(f"project{k + 1}", 630, 240)
        glass_defs(c)
        wallpaper(c)
        body = c.body
        GX, GY, GW, GH = 20, 20, 590, 200
        body.append(glass(c, "gp", GX, GY, GW, GH, 28))
        c.defs.append('<linearGradient id="psh" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                      '<stop offset=".5" stop-color="#fff" stop-opacity=".10"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                      f'<linearGradient id="acc" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{SKY}"/>'
                      f'<stop offset="1" stop-color="{SKY}" stop-opacity="0"/></linearGradient>')
        c.css.append(f".psw{{animation:psw 8s ease-in-out infinite;animation-delay:{k * 1.4:.1f}s}}"
                     "@keyframes psw{0%,55%{transform:translateX(-200px) skewX(-20deg)}85%,100%{transform:translateX(860px) skewX(-20deg)}}"
                     ".wm{transform-box:fill-box;transform-origin:center;animation:wm 10s ease-in-out infinite alternate}"
                     "@keyframes wm{to{transform:rotate(-8deg) scale(1.06)}}")
        main = pr["tech"][0]
        body.append(f'<g clip-path="url(#gp)"><g class="wm" opacity=".05">{icon(main, 530, 150, 180, TEXT)}</g>'
                    f'<rect class="psw" x="0" y="0" width="110" height="260" fill="url(#psh)"/>'
                    f'<rect x="{GX + 28}" y="{GY}" width="160" height="2" fill="url(#acc)"/></g>')
        # repo glyph + name + visibility chip
        body.append(f'<path transform="translate(48,42)" d="M2 1.5A1.5 1.5 0 0 1 3.5 0H14v15H3.5A1.5 1.5 0 0 0 2 16.5zM2 16.5A1.5 1.5 0 0 0 3.5 18H14v-3" '
                    f'fill="none" stroke="{SKY}" stroke-width="1.7" stroke-linejoin="round"/>')
        body.append(c.text(74, 58, pr["name"], "b7", 22, TEXT, extra='letter-spacing="-.3"'))
        chip = "Private" if pr["private"] else "Public"
        cw_ = c.width(chip, "mono", 11) + 22
        cx_ = 74 + c.width(pr["name"], "b7", 22) - .3 * len(pr["name"]) + 12
        body.append(glass(c, "gpc", round(cx_, 1), 41, round(cw_, 1), 22, 11, inner=True)
                    + c.text(cx_ + cw_ / 2, 56, chip, "mono", 11, MUTED, "middle"))
        for j, line in enumerate(wrap(pr["desc"], "b5", 15.5, 480)[:2]):
            body.append(c.text(48, 100 + j * 23, line, "b5", 15.5, MUTED))
        # language pill + tech chips (brand colours on dark glass)
        lang, lcol = pr["lang"]
        lw = c.width(lang, "b5", 13.5) + 36
        body.append(glass(c, "gpl", 48, 164, round(lw, 1), 30, 15, inner=True)
                    + f'<circle cx="64" cy="179" r="5" fill="{lcol}"/>' + c.text(75, 184, lang, "b5", 13.5, TEXT))
        x = 48 + lw + 12
        for slug in pr["tech"]:
            body.append(f'<circle cx="{x + 15:.1f}" cy="179" r="15" fill="#fff" fill-opacity=".05" stroke="#fff" stroke-opacity=".12"/>'
                        f'{icon(slug, x + 15, 179, 15, on_dark(ICONS[slug]["hex"]))}')
            x += 38
        body.append(f'<path d="M572 172l8 7-8 7M564 179h16" fill="none" stroke="{SKY}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
        cards.append(c)
    return cards


# ---------------------------------------------------------------- 12 link buttons + footer
def link_buttons(d):
    out = []
    for k, (label, slug, _url) in enumerate(PROFILE["links"]):
        c = Card(f"btn-{slug}", 220, 76)
        glass_defs(c)
        wallpaper(c)
        body = c.body
        body.append(glass(c, "gb", 1, 1, 218, 74, 18))
        col = SKY if slug == "globe" else on_dark(ICONS[slug]["hex"])
        lw = c.width(label, "b5", 17)
        x0 = 110 - (lw + 34) / 2
        c.defs.append(f'<linearGradient id="ul" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{col}" stop-opacity="0"/>'
                      f'<stop offset=".5" stop-color="{col}"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></linearGradient>')
        c.css.append(f".ul{{transform-box:fill-box;transform-origin:center;animation:ul 3.6s ease-in-out infinite;animation-delay:{k * .5:.1f}s}}"
                     "@keyframes ul{0%,100%{transform:scaleX(.35);opacity:.5}50%{transform:scaleX(1);opacity:1}}")
        body.append(icon(slug, x0 + 11, 38, 22, col) + c.text(x0 + 34, 44, label, "b5", 17, TEXT))
        body.append(f'<rect class="ul" x="40" y="58" width="140" height="6" rx="3" fill="url(#ul)" opacity=".5" filter="url(#rimblur)"/>'
                    f'<rect class="ul" x="40" y="60" width="140" height="2" rx="1" fill="url(#ul)"/>')
        out.append(c)
    return out


def card_footer(d):
    c = Card("footer", 1280, 150)
    glass_defs(c)
    wallpaper(c)
    body = c.body
    body.append(glass(c, "gft", 32, 24, 1216, 102, 30))
    msg = PROFILE["footer"]
    fs = 22
    cw = c.width("M", "mono", fs)
    tw = len(msg) * cw
    pre = c.width("$ ", "mono", fs)
    x = 640 - (tw + pre) / 2
    body.append(c.text(x, 76, "$", "mono", fs, SKY))
    tx = x + pre
    k, T = len(msg), 12
    keys = [(0, 0)] + [(4 + 46 * j / k, j) for j in range(1, k + 1)] + [(86, k), (96, 0), (100, 0)]
    if not STATIC:
        c.css.append(f".fm{{transform-box:fill-box;transform-origin:left;animation:fm {T}s steps(1,end) infinite}}"
                     f"@keyframes fm{{{''.join(f'{p:.2f}%{{transform:scaleX({j / k:.4f})}}' for p, j in keys)}}}"
                     f".fc{{animation:fc {T}s steps(1,end) infinite}}"
                     f"@keyframes fc{{{''.join(f'{p:.2f}%{{transform:translateX({j * cw:.1f}px)}}' for p, j in keys)}}}"
                     ".blink{animation:blink .9s steps(2) infinite}@keyframes blink{50%{fill-opacity:0}}")
    c.defs.append(f'<clipPath id="ftw"><rect class="fm" x="{tx:.1f}" y="50" width="{tw + 1:.1f}" height="34"/></clipPath>')
    body.append(f'<g clip-path="url(#ftw)">' + c.text(tx, 76, msg, "mono", fs, TEXT) + "</g>")
    body.append(f'<g class="fc"><rect class="blink" x="{tx + (tw if STATIC else 0) + 2:.1f}" y="57" width="{cw - 3:.1f}" height="24" rx="2" fill="{BLUE}"/></g>')
    body.append(c.text(640, 106, f"© {date.today().year} {PROFILE['name']} · cards re-rendered daily by GitHub Actions", "mono", 11.5, MUTED, "middle"))
    return c


CARDS = [card_header, card_about, card_stack, card_stats, card_langs, card_streak, card_tetris, card_activity, card_trophies,
         card_achievements, project_cards, link_buttons, card_footer]


def main():
    OUT.mkdir(exist_ok=True)
    d = fetch_data()
    only = sys.argv[1:]
    for fn in CARDS:
        if not only or fn.__name__.removeprefix("card_") in only:
            out = fn(d)
            for c in out if isinstance(out, list) else [out]:
                c.save()


if __name__ == "__main__":
    main()
