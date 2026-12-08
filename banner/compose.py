"""Adds the live terminal text to the banner art and writes the images used in README.md.

Runs every day in GitHub Actions (.github/workflows/banner.yml), and can be run locally:
    python3 banner/compose.py

Reads   banner/base/*.mp4, banner/base/*.png, banner/base/timeline.json   (made once by make_base.py)
Writes  assets/banner.webp, assets/banner-mobile.webp, assets/banner-still.png, assets/banner-still-mobile.png
        banner/stats.json (last good stats, used if the GitHub API can't be reached)
Needs   pip install numpy opencv-python-headless pillow
"""
import json
import os
import urllib.request

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

LOGIN = "AmiraliAkef"
NAME = "Amirali Akef"
TAGLINE = "Computer Science @ York University"
FOCUS = "back-end · Swift apps · AI agents"
TYPE_SPEED = 32                     # characters per second
DESKTOP_OUT_W = 860                 # final desktop width (README column is ~830px)
WEBP_QUALITY = 50

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "banner")
BASE = os.path.join(HERE, "base")
ASSETS = os.path.join(ROOT, "assets")
FONT = os.path.join(HERE, "fonts", "DejaVuSansMono.ttf")
FONT_BOLD = os.path.join(HERE, "fonts", "DejaVuSansMono-Bold.ttf")

DIM, MID, BRIGHT = (60, 140, 80), (90, 220, 120), (175, 255, 195)


# ---------------------------------------------------------------- stats
QUERY = """query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false, first: 100,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes { name stargazerCount }
    }
    contributionsCollection { totalCommitContributions restrictedContributionsCount }
  }
}"""


def fetch_stats():
    """Live numbers from the GitHub GraphQL API; falls back to the last saved stats.json."""
    path = os.path.join(HERE, "stats.json")
    token = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
                headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"})
            user = json.load(urllib.request.urlopen(req, timeout=30))["data"]["user"]
            repos = user["repositories"]
            names = [n["name"] for n in repos["nodes"] if n["name"].lower() != LOGIN.lower()]
            cc = user["contributionsCollection"]
            stats = {
                "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
                "repos": repos["totalCount"],
                "stars": sum(n["stargazerCount"] for n in repos["nodes"]),
                "latest": names[0] if names else "-",
            }
            json.dump(stats, open(path, "w"), indent=2)
            print("live stats:", stats)
            return stats
        except Exception as e:                       # keep the banner building even if the API fails
            print("stats fetch failed, using saved stats:", e)
    stats = json.load(open(path))
    if stats.get("placeholder") and os.environ.get("CI"):
        # never publish the sample numbers from the first commit
        raise SystemExit("No live stats yet and banner/stats.json still holds placeholder numbers.")
    return stats


# ---------------------------------------------------------------- text layout (in 1920-wide units)
def desktop_lines(s):
    big, small = 46, 32
    return [  # (prompt, text, size, color, y)
        ("$ ", "whoami", big, MID, 196),
        ("", NAME, big, BRIGHT, 262),
        ("", TAGLINE, small, MID, 330),
        ("", FOCUS, small, MID, 376),
        ("$ ", "gh stats", small, MID, 446),
        ("", f"commits (last year)  {s['commits']}", small, MID, 492),
        ("", f"public repos {s['repos']}   stars {s['stars']}", small, MID, 538),
        ("", f"latest push  {s['latest']}", small, MID, 584),
        ("$ ", "", small, MID, 654),
    ], 1110


def mobile_lines(s):
    big, small = 54, 38
    return [
        ("$ ", "whoami", small, MID, 640),
        ("", NAME, big, BRIGHT, 690),
        ("", "CS @ York · back-end · AI agents", small, MID, 760),
        ("", f"{s['commits']} commits/yr · {s['stars']} stars", small, MID, 808),
        ("", f"latest: {s['latest']}", small, MID, 856),
    ], 70


def text_layer(size, scale, x0_src, layout, t_typed, cursor_on):
    """Draws the typed-so-far terminal text on a black RGB layer of `size`."""
    lines, x_text = layout
    layer = Image.new("RGB", size)
    d = ImageDraw.Draw(layer)
    n = int(t_typed * TYPE_SPEED)
    cursor = None
    for prompt, body, fsize, color, y in lines:
        full = prompt + body
        shown = full[:max(0, n)]
        n -= len(full)
        bold = fsize >= 46
        font = ImageFont.truetype(FONT_BOLD if bold or prompt else FONT, max(8, round(fsize * scale)))
        x, yy = (x_text - x0_src) * scale, y * scale
        if shown:
            p = shown[:len(prompt)]
            if p:
                d.text((x, yy), p, font=font, fill=DIM)
            d.text((x + d.textlength(p, font=font), yy), shown[len(prompt):], font=font, fill=color)
            cursor = (x + d.textlength(shown, font=font) + 2 * scale, yy, font)
        if n < 0:
            break
    if cursor and cursor_on:
        x, yy, font = cursor
        d.rectangle((x, yy + 0.15 * font.size, x + 0.55 * font.size, yy + 1.1 * font.size), fill=MID)
    return layer


def glow(layer):
    """Bloom so the text glows like the rest of the CRT."""
    img = np.asarray(layer).astype(np.float32) / 255.0
    sigma = layer.size[0] / 1920
    return np.clip(img + 0.6 * cv2.GaussianBlur(img, (0, 0), 5 * sigma + 0.5)
                   + 0.35 * cv2.GaussianBlur(img, (0, 0), 16 * sigma + 0.5), 0, 1)


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- render
def render(video, out_path, layout, x0_src, src_w, out_w, tl, shade_bottom):
    cap = cv2.VideoCapture(video)
    fps = tl["fps"]
    frames, i = [], 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        t = i / fps
        i += 1
        img = cv2.cvtColor(f, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        h, w = img.shape[:2]
        scale = w / src_w
        if t >= tl["type_start"] and t < tl["text_end"] + (tl["end"] - tl["text_end"]) / 2:
            vis = 1.0 - ease((t - tl["text_end"]) / ((tl["end"] - tl["text_end"]) / 2))
            if shade_bottom:                     # darken the lower part so text stays readable over the shirt
                g = np.clip((np.arange(h) / h - 0.6) / 0.15, 0, 1)[:, None, None]
                img = img * (1 - 0.75 * g * vis)
            cursor_on = int(t * 2.2) % 2 == 0
            lay = text_layer((w, h), scale, x0_src, layout, t - tl["type_start"], cursor_on)
            img = np.clip(img + glow(lay) * vis, 0, 1)
        im = Image.fromarray((img * 255).astype("uint8"))
        if out_w != w:
            im = im.resize((out_w, round(h * out_w / w)), Image.LANCZOS)
        frames.append(im)
    frames[0].save(out_path, save_all=True, append_images=frames[1:], duration=round(1000 / fps),
                   loop=0, quality=WEBP_QUALITY, method=6)
    print(out_path, os.path.getsize(out_path) // 1024, "KB,", len(frames), "frames")


def still(png, out_path, layout, x0_src, src_w, out_w, shade_bottom):
    img = np.asarray(Image.open(png).convert("RGB")).astype(np.float32) / 255.0
    h, w = img.shape[:2]
    if shade_bottom:
        g = np.clip((np.arange(h) / h - 0.6) / 0.15, 0, 1)[:, None, None]
        img = img * (1 - 0.75 * g)
    lay = text_layer((w, h), w / src_w, x0_src, layout, 999, False)
    im = Image.fromarray((np.clip(img + glow(lay), 0, 1) * 255).astype("uint8"))
    if out_w != w:
        im = im.resize((out_w, round(h * out_w / w)), Image.LANCZOS)
    im.save(out_path, optimize=True)
    print(out_path, os.path.getsize(out_path) // 1024, "KB")


def main():
    tl = json.load(open(os.path.join(BASE, "timeline.json")))
    stats = fetch_stats()
    os.makedirs(ASSETS, exist_ok=True)
    src_w = tl["source_width"]
    mx0, mx1 = tl["mobile_crop"]
    desk, mob = desktop_lines(stats), mobile_lines(stats)
    still(os.path.join(BASE, "still_desktop.png"), os.path.join(ASSETS, "banner-still.png"),
          desk, 0, src_w, DESKTOP_OUT_W, False)
    still(os.path.join(BASE, "still_mobile.png"), os.path.join(ASSETS, "banner-still-mobile.png"),
          mob, mx0, mx1 - mx0, tl["mobile"][0], True)
    render(os.path.join(BASE, "desktop.mp4"), os.path.join(ASSETS, "banner.webp"),
           desk, 0, src_w, DESKTOP_OUT_W, tl, False)
    render(os.path.join(BASE, "mobile.mp4"), os.path.join(ASSETS, "banner-mobile.webp"),
           mob, mx0, mx1 - mx0, tl["mobile"][0], tl, True)


if __name__ == "__main__":
    main()
