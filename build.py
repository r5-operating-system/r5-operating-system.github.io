# SPDX-FileCopyrightText: 2026 R5OS Contributors
# SPDX-License-Identifier: MIT
"""Build the R5 Operating System website into _site/.

    py tools/fetch.py   # optional: fresh What's new and pull requests from r5os
    py build.py         # writes _site/
    py -m http.server 8000 -d _site

Texts come from content.toml, pictures from screenshots/, What's new and the
pull requests from data/ (written by tools/fetch.py).
"""
from __future__ import annotations

import datetime
import hashlib
import html
import json
import pathlib
import re
import shutil
import sys
import tomllib

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "_site"
CACHE = ROOT / ".cache"
sys.path.insert(0, str(ROOT / "tools"))
import cutout  # noqa: E402

C = tomllib.loads((ROOT / "content.toml").read_text(encoding="utf-8"))
warnings: list[str] = []


def esc(s: str) -> str:
	return html.escape(s, quote=True)


def url(key_or_url: str) -> str:
	if key_or_url.startswith(("http", "/")):
		return key_or_url
	return C["site"].get(key_or_url, key_or_url)


# ------------------------------------------------------------ screenshots

SHOTS: dict[str, dict] = {}


def _render(src: pathlib.Path, spec: dict) -> tuple[str, int, int]:
	# The whole desktop by default (owner, 9 Dec 2026): a shot is cut out
	# only when content.toml says cut = true.
	cut = spec.get("cut", False)
	area = spec.get("area")
	keep_small = spec.get("keep_small", False)
	clear = spec.get("clear")  # a corner of another window, to cut away too
	data = src.read_bytes()
	key = hashlib.sha1(data + repr((cut, area, keep_small, 4) + ((clear,) if clear else ())).encode()).hexdigest()[:16]
	ext = "webp"
	CACHE.mkdir(exist_ok=True)
	cached = CACHE / f"{key}.{ext}"
	if not cached.exists():
		im = Image.open(src)
		if clear:
			w, h = im.size
			im = im.convert("RGB")
			im.paste((190, 212, 248), (int(clear[0] * w), int(clear[1] * h), int(clear[2] * w), int(clear[3] * h)))
		if area:
			w, h = im.size
			im = im.crop((int(area[0] * w), int(area[1] * h), int(area[2] * w), int(area[3] * h)))
		out = cutout.cut(im, keep_small) if cut else None
		if out is None:
			if cut:
				warnings.append(f"{src.name}: no R5 wallpaper found, showing the whole screen")
			out = im.convert("RGB")
		# Keep every pixel: screenshots are 1920 x 1080 from QEMU's frame
		# buffer (r5os docs/SCREENSHOTS.md). A cut-out window is never made
		# smaller, and WebP is lossless, so text stays as sharp as on screen.
		out.save(cached, "WEBP", lossless=True, quality=100, method=6)
	w, h = Image.open(cached).size
	name = f"{spec['name']}-{src.stem.rsplit('-', 1)[-1]}-{key[:8]}.{ext}"
	(OUT / "shots").mkdir(parents=True, exist_ok=True)
	shutil.copyfile(cached, OUT / "shots" / name)
	return f"/shots/{name}", w, h


def load_shots() -> None:
	folder = ROOT / "screenshots"
	for spec in C.get("shot", []):
		n = spec["name"]
		src_name = spec.get("source", n)  # reuse another screenshot file
		files = {v: folder / f"{src_name}-{v}.png" for v in ("light", "dark")}
		plain = folder / f"{src_name}.png"
		found = {v: p for v, p in files.items() if p.exists()}
		if not found and plain.exists():
			found = {"light": plain}
		if not found:
			continue
		rec = dict(spec)
		for v, p in found.items():
			rec[v], rec["w"], rec["h"] = _render(p, spec)
		rec.setdefault("light", rec.get("dark"))
		rec.setdefault("dark", rec.get("light"))
		SHOTS[n] = rec


def shot(name: str, cls: str = "win", alt: str = "") -> str:
	s = SHOTS.get(name)
	if not s:
		return ""
	alt = esc(alt or s.get("caption", "").split(" — ")[0] or "R5 screenshot")
	dims = f'width="{s["w"]}" height="{s["h"]}"'
	if s["light"] == s["dark"]:
		return f'<img class="{cls}" src="{s["light"]}" {dims} alt="{alt}" loading="lazy">'
	return (f'<div class="pair {cls}-pair"><img class="{cls} d" src="{s["dark"]}" {dims} alt="{alt}" loading="lazy">'
			f'<img class="{cls} l" src="{s["light"]}" {dims} alt="" aria-hidden="true" loading="lazy"></div>')


# ------------------------------------------------------------ page frame

NAV = [("Screenshots", "/screenshots/"), ("What's new", "/whats-new/"), ("Developers", "/developers/"),
	   ("Download", "/download/")]


def page(path: str, title: str, body: str, active: str = "") -> None:
	site = C["site"]
	links = "".join(f'<a href="{h}"{" class=\"on\"" if h == active else ""}>{esc(t)}</a>' for t, h in NAV)
	links += f'<a href="{site["github"]}">GitHub</a>'
	full_title = f"{title} — {site['name']}" if title else f"{site['name']} — {site['tagline']}"
	og = SHOTS.get("hero", {}).get("dark", "")
	doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(site['description'])}">
<meta property="og:title" content="{esc(full_title)}"><meta property="og:description" content="{esc(site['description'])}">
<meta property="og:image" content="https://www.r5os.org{og}">
<link rel="icon" href="/assets/img/r5-symbol-32.png" sizes="32x32"><link rel="icon" href="/assets/img/r5-symbol-64.png" sizes="64x64">
<link rel="preload" href="/assets/fonts/manrope-bold.ttf" as="font" type="font/ttf" crossorigin>
<link rel="stylesheet" href="/assets/site.css?v={VERSION_STAMP}">
<script>try{{if(localStorage.r5mode==='light')document.documentElement.classList.add('light')}}catch(e){{}}</script>
</head><body>
<nav><a class="brand" href="/"><img src="/assets/img/r5-symbol-64.png" srcset="/assets/img/r5-symbol-128.png 2x" alt="">{esc(site['name'])}</a><span class="sp"></span>
<div class="links">{links}</div>
<div class="mode" role="group" aria-label="Colour mode"><button data-m="dark" class="on">Dark</button><button data-m="light">Light</button></div>
<button class="menu" aria-label="Menu">☰</button></nav>
{body}
<footer><span>{esc(site['name'])} · {esc(VERSION)}</span><span class="sp"></span>
<a class="bug" href="{site['report']}"><img src="/assets/img/bug.svg" alt="" width="18" height="18">{esc(site['report_label'])}</a><a href="{site['github']}">GitHub</a><a href="{site['r5book']}">R5Book</a><a href="{site['mastodon']}" rel="me">Mastodon</a><a href="{site['x']}" rel="me">X</a><a href="{site['translate']}">Translate</a><a href="{site['github']}/blob/main/THIRD_PARTY_NOTICES.md">Credits</a><a href="{site['conduct']}">Code of conduct</a>
<a class="lic" href="{site['licenses']}">R5 code MIT · logo artwork GPL-3.0-or-later · Manrope OFL · bug icon Haiku MIT</a></footer>
<script src="/assets/site.js?v={VERSION_STAMP}"></script>
</body></html>
"""
	target = OUT / path.strip("/") / "index.html" if path != "/404" else OUT / "404.html"
	target.parent.mkdir(parents=True, exist_ok=True)
	target.write_text(doc, encoding="utf-8")


# ------------------------------------------------------------ home

def reel(sec: dict) -> str:
	"""Screenshots that follow each other in one place (owner, 28 Dec 2026).
	Not a GIF: that has 256 colours and cannot follow the Dark/Light switch."""
	frames = ""
	for n in sec["reel"]:
		files = {v: ROOT / "screenshots" / f"{n}-{v}.png" for v in ("light", "dark")}
		if not all(p.exists() for p in files.values()):
			warnings.append(f"Reel: screenshot '{n}' needs a light and a dark version")
			continue
		spec = {"name": f"reel-{n}", "area": sec["reel_area"]}
		light, w, h = _render(files["light"], spec)
		dark, _, _ = _render(files["dark"], spec)
		on = "" if frames else " on"
		alt = "Settings, one page after another" if on else ""
		frames += (f'<div class="pair frame{on}"><img class="d" src="{dark}" width="{w}" height="{h}" alt="{alt}" loading="lazy">'
				   f'<img class="l" src="{light}" width="{w}" height="{h}" alt="" loading="lazy"></div>')
	return f'<div class="reel">{frames}</div>'


def scene(sec: dict, right: bool = False) -> str:
	hint = f'<p class="hint">{sec["hint"]}</p>' if sec.get("hint") else ""
	return (f'<section class="scene{" r" if right else ""}"><div class="txt"><div class="num">{sec["kicker"]}</div>'
			f'<h2>{sec["title"]}</h2><p>{sec["text"]}</p>{hint}</div>'
			f'<div class="stage">{reel(sec) if sec.get("reel") else shot(sec["shot"])}</div></section>')


def hero_pill(hero: dict) -> str:
	"""Before a release: the version and "not released yet". Once one is
	published: a yellow button with the release's own name that opens the
	Download page (owner, 10 Dec 2026)."""
	if not RELEASE:
		return f'<span class="pill">{esc(VERSION)} · {hero["pill"]}</span>'
	name = RELEASE["title"].partition(" (")[0]
	return f'<a class="pill out" href="/download/">{hero["pill_ready"].format(name=esc(name))}</a>'


def since_mark(tile: dict) -> str:
	"""The mark on what is newer than the published download."""
	return f'<i class="since">{C["home"]["highlights"]["since"]}</i>' if RELEASE and tile.get("since") else ""


def highlights(s: dict) -> str:
	"""The tiles under the first screen (owner, 28 Dec 2026)."""
	sec, users, gfx, icons, fixes = (s[k] for k in ("security", "users", "graphics", "icons", "fixes"))
	head = lambda t: f'<h3>{t["title"]}</h3>{since_mark(t)}<p>{t["text"]}</p>'
	facts = "".join(f"<div><b>{b}</b>{t}</div>" for b, t in sec["points"])
	icon_row = lambda names: "".join(f'<img src="/assets/img/icons/{esc(i)}.svg" alt="" width="64" height="64" loading="lazy">' for i in names)
	games = "".join(
		f'<figure style="--r:{SHOTS[n]["w"] / SHOTS[n]["h"]:.3f}">{shot(n, "full", title)}<figcaption><b>{esc(title)}</b>{text}</figcaption></figure>'
		for n, title, text in s["games"]["games"] if n in SHOTS)
	note = f'<p class="hint">{s["since_note"]}</p>' if RELEASE else ""
	return (f'<section class="high"><div class="num">{s["kicker"]}</div><h2>{s["title"]}</h2><div class="bento">'
			f'<div class="tile safe"><div>{head(sec)}</div>{shot(sec["shot"], "full")}<div class="facts">{facts}</div></div>'
			f'<div class="tile gfx">{head(gfx)}<div class="tags">{"".join(f"<span>{esc(c)}</span>" for c in gfx["chips"])}</div></div>'
			f'<div class="tile users">{head(users)}{shot(users["shot"], "full")}</div>'
			f'<div class="tile icons">{head(icons)}<div class="wall">{icon_row(icons["icons"])}</div></div>'
			f'<div class="tile fixes"><div class="big">{fixes["number"]}</div>{head(fixes)}'
			f'<ul>{"".join(f"<li>{p}</li>" for p in fixes["points"])}</ul></div>'
			f'<div class="tile games">{head(s["games"])}<div class="four">{games}</div></div>'
			f'<a class="tile peek" href="#sneak"><div>{head(s["sneak"])}<b>{s["sneak"]["link"]}</b></div><div class="wall">{icon_row(s["sneak"]["icons"])}</div></a>'
			f'</div>{note}</section>')


def soon(s: dict) -> str:
	"""Sneak preview: the store and its apps, side by side."""
	cards = ""
	for name, title, text, *tag in s["apps"]:
		if name in SHOTS:
			mark = f"<i>{esc(tag[0])}</i>" if tag else ""
			cards += f'<figure><div class="pic">{shot(name, "app", title)}</div><figcaption><b>{esc(title)}</b>{mark}<span>{text}</span></figcaption></figure>'
		else:
			warnings.append(f"Sneak preview: screenshot '{name}' is missing")
	return (f'<section class="sneak" id="sneak"><div class="top"><div><div class="num">{s["kicker"]}</div><h2>{s["title"]}</h2><p>{s["text"]}</p>'
			f'<span class="soon">{s["badge"]}</span></div><div class="store">{shot(s["shot"], "full", "Appsolutely")}</div></div><div class="apps">{cards}</div></section>')


def build_home() -> None:
	h = C["home"]
	hero = h["hero"]
	extra = f'<div class="small">{shot(hero["extra"])}</div>' if hero.get("extra") and hero["extra"] in SHOTS else ""
	if hero.get("deskbar") and hero["deskbar"] in SHOTS:
		extra += f'<div class="db">{shot(hero["deskbar"])}</div>'
	body = (f'<section class="hero"><div class="txt"><div class="num">{hero["kicker"]}</div><h1>{hero["title"]}</h1>'
			f'<p>{hero["text"]}</p>{hero_pill(hero)}</div>'
			f'<div class="stage">{shot(hero["shot"])}{extra}</div></section>')
	body += highlights(h["highlights"])

	t = h["theming"]
	def chips(items: list[dict], first: bool) -> str:
		out = []
		for i, c in enumerate(items):
			s = SHOTS.get(c["shot"])
			if not s:
				warnings.append(f"Make it yours: screenshot '{c['shot']}' is missing")
				continue
			on = " on" if first and not out else ""
			quiet = " quiet" if c.get("quiet") else ""
			out.append(f'<button class="{(on + quiet).strip()}" data-light="{s["light"]}" data-dark="{s["dark"]}" '
					   f'data-cap="{esc(c["caption"])}">{esc(c["label"])}</button>')
		return "".join(out)
	first = next((SHOTS[c["shot"]] for c in t["deskbar"] if c["shot"] in SHOTS), None)
	if first:
		body += (f'<section class="theming"><div class="a-wrap"><div><div class="num">{t["kicker"]}</div>'
				 f'<h2>{t["title"]}</h2><p>{t["text"]}</p>'
				 f'<div class="chiplabel">Deskbar</div><div class="chips">{chips(t["deskbar"], True)}</div>'
				 f'<div class="chiplabel">Windows</div><div class="chips">{chips(t["windows"], False)}</div>'
				 f'<div class="cap" id="cap" aria-live="polite">{esc(t["deskbar"][0]["caption"])}</div></div>'
				 f'<div class="screen"><img id="screen" src="{first["dark"]}" width="{first["w"]}" height="{first["h"]}" '
				 f'alt="The R5 desktop"></div></div></section>')

	body += scene(h["graphics"], right=True)

	f = h["features"]
	items = "".join(f'<div><b>{it["title"]}{since_mark(it)}</b><span>{it["text"]}</span></div>' for it in f["item"])
	body += scene(h["aomi"])
	body += scene(h["writan"], right=True)
	body += soon(h["soon"])
	body += scene(h["settings"], right=True)

	strip = [shot(s["name"]) for s in C["shot"] if s.get("gallery", True) and s["name"] in SHOTS]
	if strip:
		body += (f'<section class="strip"><div class="row">{"".join(strip * 2)}</div>'
				 f'<a class="btn o" href="/screenshots/">All screenshots →</a></section>')

	n = h.get("needyou")
	if n:
		lines = "".join(f'<div class="{esc(k)}">{esc(t)}</div>' for k, t in n["log"])
		body += (f'<section class="needyou"><div class="term" aria-label="Boot log"><div class="lines">{lines}</div>'
				 f'<span class="cursor"></span></div><div><div class="num">{n["kicker"]}</div><h2>{n["title"]}</h2>'
				 f'<p>{n["text"]}</p><p><span class="soon">{n["soon"]}</span></p>'
				 f'<a class="btn" href="{C["site"]["github"]}">{n["button"]}</a></div></section>')

	body += (f'<section class="features"><div><div class="num">{f["kicker"]}</div><h2>{f["title"]}</h2></div>'
			 f'<div class="list">{items}</div></section>')

	e = h["end_ready"] if RELEASE else h["end"]
	count = downloads_text(e) if RELEASE else ""
	body += (f'<section class="end"><div><div class="num">{e["kicker"]}</div><h2>{e["title"]}</h2><p>{e["text"]}</p>'
			 + (f'<p class="hint">{count}</p>' if count else "") +
			 f'<a class="btn" href="{C["site"]["github"]}">{e["button"]}</a>'
			 f'<a class="btn o" href="/whats-new/">{e["button2"]}</a></div></section>')

	page("/", "", body)


# ------------------------------------------------------------ screenshots page

def build_shots() -> None:
	s = C["screenshots"]
	tabs = '<button data-f="all" class="on">All</button>' + "".join(
		f'<button data-f="{esc(t)}">{esc(t)}</button>' for t in s["filters"])
	figs = []
	for spec in C["shot"]:
		if not spec.get("gallery", True) or spec["name"] not in SHOTS:
			continue
		cap = spec.get("caption", "")
		title, _, rest = cap.partition(" — ")
		capt = f"<b>{esc(title)}</b> — {esc(rest)}" if rest else esc(cap)
		figs.append(f'<figure data-tags="{esc(" ".join(spec.get("tags", [])))}">{shot(spec["name"])}'
					f'<figcaption>{capt}</figcaption></figure>')
	body = (f'<main class="page"><div class="num">{s["kicker"]}</div><h2>{s["title"]}</h2><p>{s["text"]}</p>'
			f'<div class="tabs">{tabs}</div><div class="gallery">{"".join(figs)}</div></main>'
			f'<div class="box"><button class="nav prev" aria-label="Previous screenshot">&#8249;</button>'
			f'<figure><img alt=""><figcaption></figcaption></figure>'
			f'<button class="nav next" aria-label="Next screenshot">&#8250;</button>'
			f'<button class="close" aria-label="Close">&#215;</button></div>')
	page("/screenshots/", "Screenshots", body, "/screenshots/")


# ------------------------------------------------------------ what's new

def parse_whatsnew() -> list[dict]:
	p = ROOT / "data" / "WHATSNEW"
	if not p.exists():
		warnings.append("data/WHATSNEW missing: run tools/fetch.py")
		return []
	builds, cur = [], None
	for ln in p.read_text(encoding="utf-8").splitlines():
		m = re.match(r"^R5 (\S+) Build (\d+) - (.+)$", ln.strip())
		if m:
			cur = {"version": m[1], "build": m[2], "title": m[3], "text": []}
			builds.append(cur)
		elif cur is not None and ln.strip():
			cur["text"].append(ln.strip())
	return builds


def build_whatsnew() -> None:
	w = C["whatsnew"]
	tabs = lambda on: (f'<div class="tabs"><a href="/whats-new/"{" class=\"on\"" if on == 1 else ""}>{w["tab1"]}</a>'
					   f'<a href="/whats-new/changes/"{" class=\"on\"" if on == 2 else ""}>{w["tab2"]}</a></div>')
	images = {str(k): v for k, v in w.get("images", {}).items()}
	rows = []
	for i, b in enumerate(parse_whatsnew()):
		tag = ' <span class="tag">LATEST</span>' if i == 0 else ""
		img = shot(images[b["build"]]) if b["build"] in images else ""
		text = "".join(f"<p>{esc(t)}</p>" for t in b["text"])
		rows.append(f'<div class="build" id="build-{b["build"]}"><div class="n">{b["build"]}<small>{esc(b["version"])}</small></div>'
					f'<div><h3>{esc(b["title"])}{tag}</h3>{text}</div><div>{img}</div></div>')
	first, rest = rows[:12], rows[12:]
	older = f'<details class="older"><summary>Older builds ({len(rest)})</summary>{"".join(rest)}</details>' if rest else ""
	body = (f'<main class="page"><div class="num">{w["kicker"]}</div><h2>{w["title"]}</h2><p class="lead">{w["text"]}</p>'
			f'{tabs(1)}<div class="builds">{"".join(first)}</div>{older}</main>')
	page("/whats-new/", "What's new", body, "/whats-new/")

	prs_path = ROOT / "data" / "prs.json"
	prs = json.loads(prs_path.read_text(encoding="utf-8")) if prs_path.exists() else []
	since = w.get("changes_since") or ""
	prs = [p for p in prs if p["merged"][:10] >= since]
	days: dict[str, list] = {}
	for p in prs:
		days.setdefault(p["merged"][:10], []).append(p)
	areas = sorted({p["area"] for p in prs})
	ftabs = '<button data-f="all" class="on">All</button>' + "".join(
		f'<button data-f="{esc(a.replace(" ", "-"))}">{esc(a)}</button>' for a in areas)
	out = []
	for d, ps in days.items():
		label = datetime.date.fromisoformat(d).strftime("%d %b %Y").lstrip("0")
		items = "".join(
			f'<div class="pr" data-tags="{esc(p["area"].replace(" ", "-"))}"><span class="k">{esc(p["area"])}</span>'
			f'<a href="{esc(p["url"])}">{esc(p["title"])}</a><span class="no">#{p["number"]}</span>'
			+ (f'<p>{esc(p["intro"])}</p>' if p["intro"] else "") + "</div>" for p in ps)
		out.append(f'<div class="day"><div><h4>{label}</h4><span class="hint">{len(ps)} merged</span></div><div>{items}</div></div>')
	body = (f'<main class="page"><div class="num">{w["kicker"]}</div><h2>{w["changes_title"]}</h2>'
			f'<p class="lead">{w["changes_text"]}</p>{tabs(2)}<div class="tabs">{ftabs}</div>'
			f'<div class="builds">{"".join(out)}</div></main>')
	page("/whats-new/changes/", w["changes_title"], body, "/whats-new/")


# ------------------------------------------------------------ developers, download, 404

def build_developers() -> None:
	d = C["developers"]
	cards = "".join(f'<div class="card"><h3>{c["title"]}</h3><p>{c["text"]}</p><a href="{url(c["url"])}">{c["link"]}</a></div>'
					for c in d["card"])
	kits = "".join(f"<li>{k}</li>" for k in d["kits"])
	body = (f'<main class="page"><div class="num">{d["kicker"]}</div><h2>{d["title"]}</h2><p class="lead">{d["text"]}</p>'
			f'<div class="cols">{cards}</div><h3 style="margin-top:70px;font-size:28px">{d["kits_title"]}</h3>'
			f'<ul class="kits">{kits}</ul></main>')
	page("/developers/", "Developers", body, "/developers/")


def downloads_text(texts: dict) -> str:
	"""'Downloaded 1,234 times so far', from release.json; empty without a count."""
	n = RELEASE.get("downloads")
	if not C["site"].get("show_downloads") or not isinstance(n, int):
		return ""
	return texts["downloads_one"] if n == 1 else texts["downloads"].format(n=f"{n:,}")


def build_download() -> None:
	d = C["download"]
	if RELEASE:
		r, ready = RELEASE, d["ready"]
		link = f'{C["site"]["github"]}/releases/latest/download/{ISO_ASSET}'
		size_mb = round(r["size"] / 1e6)
		# "R5 2026.1 Alpha 1 (Build 10100)": the name big, the build small.
		name, _, build = r["title"].partition(" (")
		build = build.rstrip(")")
		steps = "".join(f"<li>{s}</li>" for s in ready["steps"])
		files = "".join(f'<a href="{esc(r[k])}">{esc(n)}</a> ' for k, n in (("sums", "SHA256SUMS"), ("sig", "SHA256SUMS.sig")) if r.get(k))
		body = (f'<main class="page"><div class="num">{d["kicker"]}</div><p class="egg rel">{esc(name)}</p>'
				+ (f'<p class="hint" style="margin-top:12px">{esc(build)}</p>' if build else "")
				+ f'<p class="lead" style="margin-top:20px">{ready["text"]}</p>'
				f'<div class="get"><img class="pebble" src="/assets/img/r5-symbol-64.png" '
				f'srcset="/assets/img/r5-symbol-128.png 2x, /assets/img/r5-symbol-256.png 4x" alt="">'
				f'<a class="btn" href="{esc(link)}">{ready["button"]} · {size_mb} MB</a>'
				f'<a class="btn o" href="{esc(r["page"])}">{ready["button2"]}</a></div>'
				+ (f'<div class="risk"><b>{d["risk_title"]}</b><p>{d["risk"]}</p></div>' if d.get("risk") else '') +
				f'<h3 style="margin-top:50px;font-size:28px">{ready["steps_title"]}</h3><ol class="steps">{steps}</ol>'
				f'<div class="status"><div><b>{ready["date_label"]}</b><span>{esc(r["date"])}</span></div>'
				f'<div><b>{ready["check_label"]}</b><span>{ready["check_text"]} {files}</span></div>'
				+ (f'<div><b>{ready["downloads_label"]}</b><span>{downloads_text(ready)}</span></div>' if downloads_text(ready) else "") +
				f'<div><b><span class="dot"></span>{d["status_label"]}</b><span>{d["status"]}</span></div></div></main>')
		page("/download/", "Download", body, "/download/")
		return
	body = (f'<main class="page"><div class="num">{d["kicker"]}</div><p class="egg">{d["title"]}</p>'
			f'<p class="lead" style="margin-top:20px">{d["text"]}</p>'
			f'<div class="get"><img class="pebble" src="/assets/img/r5-symbol-64.png" '
			f'srcset="/assets/img/r5-symbol-128.png 2x, /assets/img/r5-symbol-256.png 4x" alt="">'
			f'<a class="btn" href="{C["site"]["github"]}/releases">{d["button"]}</a>'
			f'<a class="btn o" href="/whats-new/">{d["button2"]}</a></div>'
			+ (f'<div class="risk"><b>{d["risk_title"]}</b><p>{d["risk"]}</p></div>' if d.get("risk") else '') +
			f'<div class="status"><div><b><span class="dot"></span>{d["status_label"]}</b><span>{d["status"]}</span></div></div></main>')
	page("/download/", "Download", body, "/download/")


def build_r5book() -> None:
	"""Copy the R5Book from r5os (fetched by tools/fetch.py) to /r5book/.

	Links that leave docs/r5book are fixed up: files we fetched are copied next to
	the book, Markdown and anything else point to the file on GitHub."""
	repo = ROOT / "data" / "r5os"
	src = repo / "docs" / "r5book"
	if not src.exists():
		warnings.append("R5Book not fetched: run tools/fetch.py")
		return
	dst = OUT / "r5book"
	shutil.copytree(src, dst, ignore=shutil.ignore_patterns("README.md"))
	blob = C["site"]["github"] + "/blob/main/"

	def fix(m: re.Match) -> str:
		attr, rel = m.group(1), m.group(2)
		target = (src / rel).resolve()
		try:
			inrepo = target.relative_to(repo.resolve()).as_posix()
		except ValueError:
			return m.group(0)
		if target.is_file() and target.suffix != ".md":
			out = dst / "_r5os" / inrepo
			out.parent.mkdir(parents=True, exist_ok=True)
			shutil.copyfile(target, out)
			return f'{attr}="/r5book/_r5os/{inrepo}"'
		if not target.exists():
			warnings.append(f"R5Book links to a missing file: {inrepo}")
		return f'{attr}="{blob}{inrepo}"'

	for page_file in dst.glob("*.html"):
		text = page_file.read_text(encoding="utf-8")
		new = re.sub(r'(href|src)="(\.\./[^"#?]*)"', fix, text)
		if new != text:
			page_file.write_text(new, encoding="utf-8")


def build_404() -> None:
	body = ('<main class="page"><div class="num">404</div><p class="egg">Lost?</p>'
			'<p class="lead" style="margin-top:20px">This page does not exist. Not even in Tracker.</p>'
			'<a class="btn" href="/">Back home</a></main>')
	page("/404", "Not found", body)


# ------------------------------------------------------------ main

def main() -> None:
	global VERSION, VERSION_STAMP, RELEASE
	vfile = ROOT / "data" / "version.json"
	v = json.loads(vfile.read_text()) if vfile.exists() else {"version": C["site"]["version"], "build": ""}
	VERSION = f"{v['version']} · Build {v['build']}" if v.get("build") else v["version"]
	rfile = ROOT / "data" / "release.json"
	RELEASE = json.loads(rfile.read_text()) if rfile.exists() else {}
	VERSION_STAMP = hashlib.sha1(((ROOT / "assets" / "site.css").read_bytes()
								 + (ROOT / "assets" / "site.js").read_bytes())).hexdigest()[:8]
	if OUT.exists():
		shutil.rmtree(OUT)
	OUT.mkdir()
	shutil.copytree(ROOT / "assets", OUT / "assets")
	(OUT / ".nojekyll").write_text("")
	load_shots()
	build_home()
	build_shots()
	build_whatsnew()
	build_developers()
	build_download()
	build_r5book()
	build_404()
	for w in warnings:
		print("note:", w)
	missing = [s["name"] for s in C["shot"] if s["name"] not in SHOTS]
	if missing:
		print("screenshots not made yet:", ", ".join(missing))
	print(f"built {OUT} with {len(SHOTS)} screenshots")


VERSION = ""
VERSION_STAMP = ""
# The newest published release (data/release.json, written by tools/fetch.py);
# empty while there is none, and then the site says "not yet".
RELEASE: dict = {}
ISO_ASSET = "r5-os-anyboot-x86_64.iso.xz"
if __name__ == "__main__":
	main()
