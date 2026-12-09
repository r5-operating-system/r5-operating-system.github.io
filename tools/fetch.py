# SPDX-FileCopyrightText: 2026 R5OS Contributors
# SPDX-License-Identifier: MIT
"""Fetch What's new, the version and the merged pull requests from r5os into data/.

Run by the GitHub Action before every build (and once a day). Locally:
    py tools/fetch.py
It needs the GitHub CLI (`gh`) for the pull requests. Without it, the old data/ files stay.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPO = "r5-operating-system/r5os"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"


def raw(path: str) -> str:
	with urllib.request.urlopen(RAW + path, timeout=30) as r:
		return r.read().decode("utf-8")


# classify_pr() and clean_body() follow scripts/generate-prs-page.py in r5os (MIT).
def classify_pr(title: str, summary: str) -> str:
	blob = f"{title} {summary}".lower()
	if any(k in blob for k in ("gpu", "vulkan", "radv", "gfx9", "teapot", "mesa", "radeon", "gart", "drm", "zink", "skia")):
		return "Graphics"
	if any(k in blob for k in ("audio", "midi", "media", "sound", "airplay", "surround", "hdmi", "latency")):
		return "Sound"
	if any(k in blob for k in ("wifi", "wi-fi", "bluetooth", "network", "ipv6", "smb", "printer")):
		return "Network"
	if any(k in blob for k in ("user", "login", "sign in", "lock", "kernel", "boot", "vbox", "virtualbox", "usb", "driver", "power")):
		return "System"
	if any(k in blob for k in ("settings", "deskbar", "tracker", "wallpaper", "notification", "display", "appearance",
			"about", "icon", "brand", "look", "theme", "window")):
		return "Desktop"
	return "Docs & more"


def clean_body(body: str, title: str) -> str:
	if not body:
		return ""
	text = body.replace(chr(92), "")  # drop markdown escapes
	text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
	text = re.sub(r"<[^>]+>", "", text)
	text = re.sub(r"🤖\s*Generated with.*", "", text, flags=re.S)
	lines = []
	for ln in text.splitlines():
		ln = ln.strip()
		low = ln.lower()
		if not ln or ln.startswith(("#", "|", "```")):
			continue
		if low.startswith(("signed-off-by:", "co-authored-by:", "reviewed-by:", "do not merge", "host test:",
				"summary", "what changes", "test plan", "tested", "how to test")):
			continue
		ln = re.sub(r"^[★*•-]\s*(\[[ x]\]\s*)?", "", ln)
		ln = re.sub(r"[`*_]", "", ln)
		ln = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", ln)
		if ln:
			lines.append(ln)
	summary = " ".join(lines)
	if len(summary) > 260:
		cut = summary[:260]
		dot = cut.rfind(". ")
		summary = cut[: dot + 1] if dot > 140 else cut.rsplit(" ", 1)[0] + "…"
	return summary


# The R5Book, plus the few files outside docs/r5book that its pages show.
R5BOOK_PATHS = [
	"/docs/r5book/",
	"/docs/design/login-mockup/icons/",
	"/docs/design/screens/theme/controls-modern-*-live.png",
	"/distro/artwork/r5-symbol.svg",
]


def fetch_r5book() -> None:
	"""Shallow, sparse clone of r5os into data/r5os: only the paths above are downloaded."""
	dest = DATA / "r5os"
	git = lambda *a: subprocess.run(["git", "-C", str(dest), *a], check=True, capture_output=True, text=True)
	try:
		if not (dest / ".git").exists():
			subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout",
							f"https://github.com/{REPO}.git", str(dest)], check=True, capture_output=True, text=True)
			git("sparse-checkout", "init", "--no-cone")
		git("sparse-checkout", "set", "--no-cone", *R5BOOK_PATHS)
		git("fetch", "--depth", "1", "origin", "main")
		git("checkout", "-f", "FETCH_HEAD")
		print("r5book:", len(list((dest / "docs" / "r5book").glob("*.html"))), "pages")
	except (OSError, subprocess.CalledProcessError) as e:
		print("could not fetch the R5Book, keeping old copy:", getattr(e, "stderr", e))


# The download: the newest published R5 release (not a draft, not one of the
# pkg-* package pre-releases), as GitHub's "latest" names it.
ISO_ASSET = "r5-os-anyboot-x86_64.iso.xz"


def fetch_release() -> None:
	request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
		headers={"Accept": "application/vnd.github+json"})
	token = os.environ.get("GH_TOKEN")
	if token:
		request.add_header("Authorization", f"Bearer {token}")
	try:
		with urllib.request.urlopen(request, timeout=30) as r:
			latest = json.loads(r.read().decode("utf-8"))
	except urllib.error.HTTPError as e:
		if e.code == 404:
			# No release yet: the Download page says so.
			(DATA / "release.json").write_text("{}", encoding="utf-8")
			print("release: none published yet")
		else:
			print("could not fetch the latest release, keeping old data:", e)
		return
	except OSError as e:
		print("could not fetch the latest release, keeping old data:", e)
		return
	assets = {a["name"]: a for a in latest.get("assets", [])}
	iso = assets.get(ISO_ASSET)
	if not latest.get("tag_name", "").startswith("r5-") or iso is None:
		(DATA / "release.json").write_text("{}", encoding="utf-8")
		print("release: the latest release has no", ISO_ASSET)
		return
	release = {
		"tag": latest["tag_name"],
		"title": latest.get("name") or latest["tag_name"],
		"date": (latest.get("published_at") or "")[:10],
		"page": latest.get("html_url", ""),
		"size": iso["size"],
		"sums": assets["SHA256SUMS"]["browser_download_url"] if "SHA256SUMS" in assets else "",
		"sig": assets["SHA256SUMS.sig"]["browser_download_url"] if "SHA256SUMS.sig" in assets else "",
	}
	downloads = count_downloads()
	if downloads is not None:
		release["downloads"] = downloads
	(DATA / "release.json").write_text(json.dumps(release), encoding="utf-8")
	print("release:", release["title"], release["size"], "bytes,", downloads, "downloads")


def count_downloads() -> int | None:
	"""How often the R5 ISO was downloaded, all published releases together.
	GitHub counts every download of a release file; the pkg-* releases and
	drafts are left out. None when GitHub does not answer."""
	total = 0
	for number in range(1, 11):
		request = urllib.request.Request(
			f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={number}",
			headers={"Accept": "application/vnd.github+json"})
		token = os.environ.get("GH_TOKEN")
		if token:
			request.add_header("Authorization", f"Bearer {token}")
		try:
			with urllib.request.urlopen(request, timeout=30) as r:
				releases = json.loads(r.read().decode("utf-8"))
		except OSError as e:
			print("could not count the downloads:", e)
			return None
		for release in releases:
			if release.get("draft") or not release.get("tag_name", "").startswith("r5-"):
				continue
			total += sum(a.get("download_count", 0) for a in release.get("assets", [])
				if a.get("name") == ISO_ASSET)
		if len(releases) < 100:
			break
	return total


def main() -> None:
	DATA.mkdir(exist_ok=True)
	fetch_r5book()
	fetch_release()
	try:
		(DATA / "WHATSNEW").write_text(raw("distro/WHATSNEW"), encoding="utf-8")
		version = [ln for ln in raw("distro/VERSION").splitlines() if ln and not ln.startswith("#")][0].strip()
		build = [ln for ln in raw("distro/BUILD").splitlines() if ln and not ln.startswith("#")][0].strip()
		(DATA / "version.json").write_text(json.dumps({"version": version, "build": build}), encoding="utf-8")
		print("whatsnew + version:", version, build)
	except OSError as e:
		print("could not fetch WHATSNEW/VERSION, keeping old data:", e)

	try:
		out = subprocess.run(
			["gh", "pr", "list", "-R", REPO, "--state", "merged", "--base", "main", "--limit", "5000",
			 "--json", "number,title,mergedAt,body,url"],
			check=True, capture_output=True, text=True, encoding="utf-8").stdout
	except (OSError, subprocess.CalledProcessError) as e:
		print("could not list pull requests, keeping old data:", e)
		return
	prs = []
	for p in json.loads(out):
		intro = clean_body(p.get("body") or "", p["title"])
		prs.append({
			"number": p["number"],
			"title": p["title"],
			"merged": p["mergedAt"],
			"url": p["url"],
			"intro": intro,
			"area": classify_pr(p["title"], intro),
		})
	prs.sort(key=lambda p: p["merged"], reverse=True)
	(DATA / "prs.json").write_text(json.dumps(prs, ensure_ascii=False, indent=0), encoding="utf-8")
	print("pull requests:", len(prs))


if __name__ == "__main__":
	main()
