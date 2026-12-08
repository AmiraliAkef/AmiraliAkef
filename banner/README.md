# Profile banner

An ASCII banner: a ring of light (in its real colours) zooms in on a tiny walker, who turns into me in green
characters, while a terminal types my intro and live GitHub stats.

## How it fits together

| Part | What it does | When it runs |
|---|---|---|
| `make_base.py` | Draws the art (orbit, zoom, morph, face, CRT glow) into `base/` videos. No text. | Locally, only when the art changes |
| `compose.py` | Fetches live stats, types the terminal text over the art, writes `assets/` | Every day in GitHub Actions |
| `.github/workflows/banner.yml` | Runs `compose.py` daily and commits the new images | 07:37 UTC daily, on push to `banner/`, or by hand |

The source photos are **not** in this repo. `base/` only holds the finished ASCII art.

## Change the text
Edit `NAME`, `TAGLINE`, `FOCUS` or the lines in `desktop_lines()` / `mobile_lines()` in `compose.py`, push, and the workflow rebuilds the banner.

## Change the art
```bash
python3 banner/make_base.py path/to/rings.jpg path/to/me_cut.png   # me_cut.png = photo with background removed
python3 banner/compose.py                                          # preview locally (uses banner/stats.json)
```
Needs `pip install numpy opencv-python-headless pillow` and `ffmpeg`.

## Outputs
- `assets/banner.webp` (desktop), `assets/banner-mobile.webp` (screens ≤ 600px)
- `assets/banner-still.png`, `assets/banner-still-mobile.png` (for people who turn on "reduce motion")

Fonts: DejaVu Sans Mono (free licence, see https://dejavu-fonts.github.io/License.html).
