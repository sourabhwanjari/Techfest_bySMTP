"""
Generates clean, print-ready TGPCET-style white & blue certificate templates
matching the college's official horizontal A4 layout.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts/generate_templates.py

Creates:
- backend/assets/certificate_participation.png
- backend/assets/certificate_winner.png

To swap in an official Canva/Photoshop blank PNG anytime, replace those files
(keeping 1684 x 1190 px / A4 landscape ratio) and adjust certificate_config.py.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# Render at 2x resolution (3368 x 2380) and downsample to 1684 x 1190 for silky-smooth curves!
OUT_W, OUT_H = 1684, 1190
SCALE = 2
W, H = OUT_W * SCALE, OUT_H * SCALE
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

NAVY = "#0F3D6E"
BLUE_MID = "#1E78B8"
BLUE_LIGHT = "#5BB5E6"
BLUE_PALE = "#B6E1F7"
MAROON = "#9B2C2C"
GOLD = "#B45309"
TEXT_DARK = "#1E293B"
TEXT_MUTED = "#475569"
LINE_GRAY = "#64748B"


def _font(size: int, style: str = "regular"):
    paths = {
        "regular": ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"],
        "bold": ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf"],
        "serif": ["C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/times.ttf"],
        "serif_bold": ["C:/Windows/Fonts/georgiab.ttf", "C:/Windows/Fonts/timesbd.ttf"],
    }
    fallbacks = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if "serif" in style else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in paths.get(style, []) + fallbacks:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size * SCALE)
    return ImageFont.load_default()


def _centered(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill: str):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) / 2, y * SCALE), text, font=font, fill=fill)


def _draw_top_right_waves(draw: ImageDraw.ImageDraw, is_winner: bool):
    # Outer soft wave
    pts_outer = [(int(1140 * SCALE), 0)]
    for i in range(60):
        t = i / 59.0
        x = (1140 + 544 * t) * SCALE
        y = (165 * (t ** 1.35) + 45 * math.sin(t * math.pi)) * SCALE
        pts_outer.append((x, y))
    pts_outer.extend([(W, 330 * SCALE), (W, 0)])
    draw.polygon(pts_outer, fill="#E0F2FE" if not is_winner else "#FEF3C7")

    # Mid sky-blue wave
    pts_mid = [(int(1235 * SCALE), 0)]
    for i in range(60):
        t = i / 59.0
        x = (1235 + 449 * t) * SCALE
        y = (145 * (t ** 1.2) + 32 * math.sin(t * math.pi)) * SCALE
        pts_mid.append((x, y))
    pts_mid.extend([(W, 275 * SCALE), (W, 0)])
    draw.polygon(pts_mid, fill=BLUE_LIGHT if not is_winner else "#F59E0B")

    # Deep navy corner wave
    pts_deep = [(int(1345 * SCALE), 0)]
    for i in range(60):
        t = i / 59.0
        x = (1345 + 339 * t) * SCALE
        y = (128 * (t ** 1.15) + 20 * math.sin(t * math.pi)) * SCALE
        pts_deep.append((x, y))
    pts_deep.extend([(W, 210 * SCALE), (W, 0)])
    draw.polygon(pts_deep, fill=NAVY)


def _draw_bottom_left_waves(draw: ImageDraw.ImageDraw, is_winner: bool):
    # Outer soft wave (compact so leftmost signature sits purely on white!)
    pts_outer = [(0, int(960 * SCALE))]
    for i in range(60):
        t = i / 59.0
        x = (365 * t) * SCALE
        y = (960 + 230 * (t ** 0.85) - 24 * math.sin(t * math.pi)) * SCALE
        pts_outer.append((x, y))
    pts_outer.extend([(365 * SCALE, H), (0, H)])
    draw.polygon(pts_outer, fill="#E0F2FE" if not is_winner else "#FEF3C7")

    # Mid wave
    pts_mid = [(0, int(1010 * SCALE))]
    for i in range(60):
        t = i / 59.0
        x = (300 * t) * SCALE
        y = (1010 + 180 * (t ** 0.9) - 18 * math.sin(t * math.pi)) * SCALE
        pts_mid.append((x, y))
    pts_mid.extend([(300 * SCALE, H), (0, H)])
    draw.polygon(pts_mid, fill=BLUE_LIGHT if not is_winner else "#F59E0B")

    # Deep navy wave
    pts_deep = [(0, int(1062 * SCALE))]
    for i in range(60):
        t = i / 59.0
        x = (225 * t) * SCALE
        y = (1062 + 128 * (t ** 0.95) - 12 * math.sin(t * math.pi)) * SCALE
        pts_deep.append((x, y))
    pts_deep.extend([(225 * SCALE, H), (0, H)])
    draw.polygon(pts_deep, fill=NAVY)


def _draw_corner_frames(draw: ImageDraw.ImageDraw, color: str):
    lw = 5 * SCALE
    # Top-left L bracket
    draw.line([(46 * SCALE, 46 * SCALE), (350 * SCALE, 46 * SCALE)], fill=color, width=lw)
    draw.line([(46 * SCALE, 46 * SCALE), (46 * SCALE, 330 * SCALE)], fill=color, width=lw)
    # Bottom-right L bracket
    draw.line([(OUT_W * SCALE - 350 * SCALE, H - 46 * SCALE), (W - 46 * SCALE, H - 46 * SCALE)], fill=color, width=lw)
    draw.line([(W - 46 * SCALE, H - 330 * SCALE), (W - 46 * SCALE, H - 46 * SCALE)], fill=color, width=lw)


def create_template(output_path: Path, is_winner: bool):
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    accent_frame = "#2296D4" if not is_winner else "#D97706"
    subtitle = "OF APPRECIATION" if is_winner else "OF PARTICIPATION"

    # Waves & subtle corner lines
    _draw_top_right_waves(draw, is_winner)
    _draw_bottom_left_waves(draw, is_winner)
    _draw_corner_frames(draw, accent_frame)

    # Top College Header (clean typographic layout matching TGPCET template)
    f_small_b = _font(17, "bold")
    draw.text((255 * SCALE, 76 * SCALE), "DTE Code: 4151", font=f_small_b, fill=MAROON)
    draw.text((1260 * SCALE, 76 * SCALE), "www.tgpcet.com", font=f_small_b, fill=NAVY)

    # Thin decorative divider bar under tiny metadata
    _centered(draw, "TULSIRAMJI GAIKWAD-PATIL", 104, _font(44, "bold"), MAROON)
    _centered(draw, "College of Engineering & Technology", 158, _font(32, "bold"), NAVY)
    _centered(
        draw,
        "Approved by AICTE, New Delhi and Govt. of Maharashtra  |  Affiliated to RTM Nagpur University, Nagpur",
        202,
        _font(15, "regular"),
        TEXT_MUTED,
    )
    _centered(
        draw,
        "AN AUTONOMOUS INSTITUTE  •  GAIKWAD-PATIL GROUP OF INSTITUTIONS",
        228,
        _font(17, "bold"),
        MAROON,
    )

    # Hairline rule separating header from certificate title
    draw.line([(290 * SCALE, 266 * SCALE), (1394 * SCALE, 266 * SCALE)], fill="#CBD5E1", width=2 * SCALE)

    # Main Certificate Title
    _centered(draw, "CERTIFICATE", 292, _font(88, "serif_bold"), NAVY)
    _centered(draw, subtitle, 404, _font(28, "regular"), TEXT_DARK)

    # Bottom 4 Signature Lines (blank above line for authentic printing/signing)
    signatories = [
        ("Prof. Nilesh Nagrale", "Head of Department"),
        ("Prof. Ritesh Banpurkar", "Director Academic"),
        ("Dr. Pragati Patil", "Director of Administration"),
        ("Dr. P.L. Naktode", "Principal"),
    ]
    xs = [365, 705, 1045, 1385]
    line_y = 995 * SCALE
    f_sig_name = _font(19, "bold")
    f_sig_role = _font(16, "regular")

    for cx, (name, role) in zip(xs, signatories):
        cx_s = cx * SCALE
        draw.line([(cx_s - 135 * SCALE, line_y), (cx_s + 135 * SCALE, line_y)], fill=NAVY, width=2 * SCALE)
        nb = draw.textbbox((0, 0), name, font=f_sig_name)
        draw.text((cx_s - (nb[2] - nb[0]) / 2, line_y + 12 * SCALE), name, font=f_sig_name, fill=NAVY)
        rb = draw.textbbox((0, 0), role, font=f_sig_role)
        draw.text((cx_s - (rb[2] - rb[0]) / 2, line_y + 38 * SCALE), role, font=f_sig_role, fill=TEXT_MUTED)

    final_img = img.resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    final_img.save(output_path, "PNG")
    print(f"Saved white TGPCET template: {output_path}")


def main():
    create_template(ASSETS_DIR / "certificate_participation.png", is_winner=False)
    create_template(ASSETS_DIR / "certificate_winner.png", is_winner=True)


if __name__ == "__main__":
    main()
