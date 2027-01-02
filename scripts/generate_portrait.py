"""Generate holographic portrait assets and animated face-scan GIF for Mohd Ibrahim.

Reads `mine.jpg` read-only (never modifies or deletes the original) and creates
optimized derivative assets inside `assets/`:
  - ibrahim-original.webp       Clean 512x512 natural portrait crop
  - ibrahim-hologram.webp       Dark-theme holographic portrait (512x512)
  - ibrahim-hologram-light.webp Light-theme cool-blue holographic portrait (512x512)
  - ibrahim-hologram-embed.jpg  Compact 360x360 JPEG for SVG base64 embedding
  - ibrahim-face-scan.gif       480x480 animated HUD face-scan GIF (seamless loop)
  - ibrahim-portrait.svg        Standalone animated SVG portrait card

Usage:
    python scripts/generate_portrait.py [repo_root]
"""
import base64
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from scipy import ndimage

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SRC_PATH = os.path.join(ROOT, "mine.jpg")
ASSETS = os.path.join(ROOT, "assets")

# Square crop framing face, hair, shoulders, and dark monitor backdrop.
# Source dimensions are 756x596; face center is around (342, 138).
CROP_BOX_NORM = (132 / 756.0, 0.0, 552 / 756.0, 420 / 596.0)


def load_font(size, bold=False):
    candidates = [
        r"C:\Windows\Fonts\consolab.ttf" if bold else r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\courbd.ttf" if bold else r"C:\Windows\Fonts\cour.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def crop_portrait(img, size=512):
    w, h = img.size
    x0 = int(round(CROP_BOX_NORM[0] * w))
    y0 = int(round(CROP_BOX_NORM[1] * h))
    x1 = int(round(CROP_BOX_NORM[2] * w))
    y1 = int(round(CROP_BOX_NORM[3] * h))
    # Force exact square within image bounds
    side = min(x1 - x0, y1 - y0, w, h)
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2
    left = max(0, min(w - side, cx - side // 2))
    top = max(0, min(h - side, cy - side // 2))
    cropped = img.crop((left, top, left + side, top + side))
    return cropped.resize((size, size), Image.Resampling.LANCZOS)


def make_hologram(portrait, mode="dark"):
    """Apply a crisp holographic color grade while keeping facial features recognizable."""
    base = portrait.convert("RGB")
    base = ImageEnhance.Contrast(base).enhance(1.14 if mode == "dark" else 1.08)
    base = ImageEnhance.Sharpness(base).enhance(1.18)

    arr = np.asarray(base, dtype=np.float32) / 255.0
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.37) / (h * 0.5)  # center protection over the face
    face_dist = np.sqrt((nx * 1.15) ** 2 + (ny * 1.05) ** 2)
    face_protect = np.clip((face_dist - 0.18) / 0.55, 0.0, 1.0)

    # Luminance for subtle holographic edge & duotone accents
    lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]

    if mode == "dark":
        # Blend natural colors (strong in face center) with cool cyan-blue cyber grade
        tint = np.stack([
            lum * 0.18 + 0.01,
            lum * 0.88 + 0.06,
            lum * 1.15 + 0.12,
        ], axis=-1)
        tint = np.clip(tint, 0.0, 1.0)
        mix = 0.18 + 0.40 * face_protect  # face stays very natural & recognizable
        out = arr * (1.0 - mix[..., None]) + tint * mix[..., None]

        # Subtle neon-cyan edge glow (masked off center face so eyes/skin stay razor clean)
        sx = ndimage.sobel(lum, axis=1)
        sy = ndimage.sobel(lum, axis=0)
        edges = np.hypot(sx, sy)
        edges = np.clip((edges - 0.25) / 1.4, 0.0, 1.0)
        edge_mask = edges * (0.14 + 0.52 * face_protect)
        edge_color = np.array([0.0, 0.90, 1.0], dtype=np.float32)
        out = np.clip(out + edge_color * edge_mask[..., None] * 0.52, 0.0, 1.0)

        # Ultra-fine horizontal scanlines
        scan = np.ones((h, 1, 1), dtype=np.float32)
        scan[1::3, :, :] = 0.91
        scan_strength = 0.55 + 0.45 * face_protect[..., None]
        out = out * (1.0 - (1.0 - scan) * scan_strength)

        # Circular dark-navy vignette
        r = np.sqrt(((xx - w * 0.5) / (w * 0.5)) ** 2 + ((yy - h * 0.5) / (h * 0.5)) ** 2)
        vig = 1.0 - np.clip((r - 0.58) / 0.45, 0.0, 1.0) ** 1.7
        bg = np.array([0.012, 0.031, 0.086], dtype=np.float32)  # #030816
        out = out * (0.28 + 0.72 * vig[..., None]) + bg * (1.0 - vig[..., None]) * 0.65
    else:
        # Clean cool-steel blue grade tailored for light themes
        tint = np.stack([
            lum * 0.42 + 0.04,
            lum * 0.80 + 0.07,
            lum * 1.08 + 0.12,
        ], axis=-1)
        tint = np.clip(tint, 0.0, 1.0)
        mix = 0.16 + 0.34 * face_protect
        out = arr * (1.0 - mix[..., None]) + tint * mix[..., None]
        r = np.sqrt(((xx - w * 0.5) / (w * 0.5)) ** 2 + ((yy - h * 0.5) / (h * 0.5)) ** 2)
        vig = 1.0 - np.clip((r - 0.64) / 0.42, 0.0, 1.0) ** 1.8
        bg = np.array([0.055, 0.16, 0.28], dtype=np.float32)
        out = out * (0.45 + 0.55 * vig[..., None]) + bg * (1.0 - vig[..., None]) * 0.50

    # Subtle vignette only (keep sharp edge — portal ring is drawn cleanly in HUD/SVG)
    return Image.fromarray((out * 255.0).astype(np.uint8), mode="RGB")


def draw_arc_segment(draw, bbox, start, end, color, width):
    draw.arc(bbox, start=start, end=end, fill=color, width=width)


def build_face_scan_gif(holo_img, out_path, size=480, n_frames=32, duration_ms=65):
    """Create a sleek, seamless animated holographic face-scan GIF."""
    cx, cy = size // 2, size // 2
    portal_r = 166
    bg_color = (3, 8, 22, 255)  # #030816

    # Prepare circular-clipped portrait
    p_size = portal_r * 2
    portrait_fit = holo_img.resize((p_size, p_size), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", (p_size, p_size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, p_size - 1, p_size - 1), fill=255)

    # Pre-render static background with subtle HUD coordinate grid & radial glow
    static_bg = Image.new("RGBA", (size, size), bg_color)
    glow_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    gd.ellipse((cx - portal_r - 18, cy - portal_r - 18, cx + portal_r + 18, cy + portal_r + 18),
               fill=(0, 180, 255, 42))
    gd.ellipse((cx - portal_r - 4, cy - portal_r - 4, cx + portal_r + 4, cy + portal_r + 4),
               outline=(0, 229, 255, 110), width=4)
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(12))
    static_bg = Image.alpha_composite(static_bg, glow_layer)

    grid_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grd = ImageDraw.Draw(grid_layer)
    for g in range(0, size, 24):
        grd.line([(g, 0), (g, size)], fill=(26, 62, 118, 26), width=1)
        grd.line([(0, g), (size, g)], fill=(26, 62, 118, 26), width=1)
    # Subtle outer frame corner marks
    m = 14
    ln = 20
    for sx, sy, dx, dy in [(m, m, 1, 1), (size - m, m, -1, 1), (m, size - m, 1, -1), (size - m, size - m, -1, -1)]:
        grd.line([(sx, sy), (sx + dx * ln, sy)], fill=(0, 229, 255, 140), width=2)
        grd.line([(sx, sy), (sx, sy + dy * ln)], fill=(0, 229, 255, 140), width=2)
    static_bg = Image.alpha_composite(static_bg, grid_layer)

    # Pre-seed deterministic drifting particles around the portrait ring
    rng = np.random.default_rng(42)
    particles = []
    for _ in range(22):
        angle0 = rng.uniform(0, 2 * math.pi)
        radius = rng.uniform(portal_r + 22, portal_r + 62)
        speed = rng.choice([-1, 1]) * rng.choice([1, 2])
        pr = int(rng.choice([1, 2, 2]))
        col = (0, 229, 255) if rng.random() < 0.72 else (139, 92, 246)
        phase = rng.uniform(0, 2 * math.pi)
        particles.append((angle0, radius, speed, pr, col, phase))

    font_sm = load_font(11, bold=True)
    font_xs = load_font(10, bold=False)

    # Pre-compute portal mask centered in full frame for clean scanline clipping
    full_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(full_mask).ellipse(
        (cx - portal_r, cy - portal_r, cx + portal_r, cy + portal_r), fill=255
    )

    frames = []
    for i in range(n_frames):
        t = i / n_frames  # [0, 1) seamless loop
        angle_deg = t * 360.0

        frame = static_bg.copy()

        # Paste portrait into portal
        p_frame = portrait_fit.copy()
        # Subtle micro-glitch slice on 2 accent frames (placed off the eyes to keep face crisp)
        if i in (11, 26):
            pa = np.asarray(p_frame).copy()
            sy0 = 246 if i == 11 else 52
            sh = 8 if i == 11 else 6
            shift = 5 if i == 11 else -4
            band = pa[sy0:sy0 + sh, :, :].copy()
            pa[sy0:sy0 + sh, :, 0] = np.roll(band[:, :, 0], shift, axis=1)
            pa[sy0:sy0 + sh, :, 2] = np.roll(band[:, :, 2], -shift, axis=1)
            p_frame = Image.fromarray(pa, mode="RGBA")

        frame.paste(p_frame, (cx - portal_r, cy - portal_r), mask)

        # Sweeping cyan holographic laser scan beam (smooth ease in/out bounce)
        scan_prog = 0.5 - 0.5 * math.cos(t * 2 * math.pi)  # 0 -> 1 -> 0 seamlessly
        beam_y = (cy - portal_r + 12) + scan_prog * (2 * portal_r - 24)
        direction = 1 if t < 0.5 else -1

        beam_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        bd = ImageDraw.Draw(beam_layer)
        # Trailing volumetric glow behind the beam
        trail_h = 54
        for dy in range(trail_h):
            yy = int(beam_y - direction * dy)
            if cy - portal_r <= yy <= cy + portal_r:
                alpha = int(72 * (1.0 - dy / trail_h) ** 1.8)
                bd.line([(cx - portal_r, yy), (cx + portal_r, yy)], fill=(0, 229, 255, alpha), width=1)
        # Soft outer laser glow
        for off, a in [(-3, 45), (-2, 80), (-1, 130), (0, 235), (1, 130), (2, 80), (3, 45)]:
            yy = int(beam_y + off)
            bd.line([(cx - portal_r, yy), (cx + portal_r, yy)],
                    fill=(170, 250, 255, a) if off == 0 else (0, 229, 255, a), width=1)

        # Subtle facial-area HUD corner brackets (visual animation, NOT biometric claim)
        pulse = 0.55 + 0.45 * math.sin(t * 2 * math.pi * 2)
        ba = int(105 + 95 * pulse)
        bx0, by0, bx1, by1 = cx - 64, cy - 110, cx + 64, cy + 16
        bl = 16
        for px, py, dx, dy in [(bx0, by0, 1, 1), (bx1, by0, -1, 1), (bx0, by1, 1, -1), (bx1, by1, -1, -1)]:
            bd.line([(px, py), (px + dx * bl, py)], fill=(0, 229, 255, ba), width=2)
            bd.line([(px, py), (px, py + dy * bl)], fill=(0, 229, 255, ba), width=2)

        # Subtle center-line crosshair ticks on scan beam
        bd.line([(cx - 12, int(beam_y)), (cx - 4, int(beam_y))], fill=(255, 255, 255, 200), width=1)
        bd.line([(cx + 4, int(beam_y)), (cx + 12, int(beam_y))], fill=(255, 255, 255, 200), width=1)

        # Clip beam & brackets cleanly inside the circular portrait
        beam_clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        beam_clipped.paste(beam_layer, (0, 0), full_mask)
        frame = Image.alpha_composite(frame, beam_clipped)

        # Outer rotating HUD rings & telemetry ticks
        hud = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hud)

        # Base portal rim
        hd.ellipse((cx - portal_r, cy - portal_r, cx + portal_r, cy + portal_r),
                   outline=(0, 229, 255, 195), width=2)
        hd.ellipse((cx - portal_r - 8, cy - portal_r - 8, cx + portal_r + 8, cy + portal_r + 8),
                   outline=(34, 82, 160, 120), width=1)

        # Rotating primary cyan arc segments
        r1 = portal_r + 16
        bb1 = (cx - r1, cy - r1, cx + r1, cy + r1)
        for seg_start, seg_len in [(0, 68), (112, 54), (205, 82), (312, 28)]:
            draw_arc_segment(hd, bb1, seg_start + angle_deg, seg_start + seg_len + angle_deg, (0, 229, 255, 210), 3)

        # Counter-rotating blue/violet outer dashed ring
        r2 = portal_r + 27
        bb2 = (cx - r2, cy - r2, cx + r2, cy + r2)
        for seg_start, seg_len, col in [(15, 42, (59, 130, 246, 175)), (95, 60, (139, 92, 246, 165)),
                                        (195, 48, (59, 130, 246, 175)), (275, 58, (0, 229, 255, 135))]:
            draw_arc_segment(hd, bb2, seg_start - angle_deg, seg_start + seg_len - angle_deg, col, 2)

        # Precision degree ticks around ring r1+6
        r_tick = portal_r + 36
        for deg in range(0, 360, 10):
            rad = math.radians(deg + angle_deg * 0.5)
            major = deg % 30 == 0
            ln_t = 7 if major else 3
            x_a = cx + math.cos(rad) * r_tick
            y_a = cy + math.sin(rad) * r_tick
            x_b = cx + math.cos(rad) * (r_tick + ln_t)
            y_b = cy + math.sin(rad) * (r_tick + ln_t)
            hd.line([(x_a, y_a), (x_b, y_b)],
                    fill=(0, 229, 255, 155 if major else 65), width=2 if major else 1)

        # Orbiting radar beacon dots
        for off, col, rad_o in [(0, (16, 245, 160, 240), portal_r + 16), (180, (0, 229, 255, 230), portal_r + 27)]:
            rad = math.radians(angle_deg + off) if off == 0 else math.radians(-angle_deg + off)
            px = cx + math.cos(rad) * rad_o
            py = cy + math.sin(rad) * rad_o
            hd.ellipse((px - 4, py - 4, px + 4, py + 4), fill=col)

        # Drifting ambient particles
        for angle0, radius, speed, pr, col, phase in particles:
            ang = angle0 + speed * t * 2 * math.pi
            px = cx + math.cos(ang) * radius
            py = cy + math.sin(ang) * radius
            alpha = int(80 + 135 * (0.5 + 0.5 * math.sin(t * 2 * math.pi * 2 + phase)))
            if 28 < py < size - 34:
                hd.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(col[0], col[1], col[2], alpha))

        # Top & bottom HUD telemetry strips
        dot_a = int(140 + 115 * pulse)
        hd.ellipse((24, 21, 31, 28), fill=(16, 245, 160, dot_a))
        hd.text((38, 18), "HUD // VISUAL SCAN", fill=(0, 229, 255, 220), font=font_sm)
        hd.text((size - 24, 18), f"{int(angle_deg):03d}°", fill=(148, 163, 184, 200), font=font_xs, anchor="ra")

        pct = int(round(scan_prog * 100))
        hd.text((24, size - 30), "MOHD IBRAHIM", fill=(241, 245, 255, 235), font=font_sm)
        hd.text((size - 24, size - 30), f"SCAN {pct:03d}%", fill=(0, 229, 255, 220), font=font_xs, anchor="ra")
        # Thin progress bar along bottom edge
        bar_x0, bar_x1, bar_y = 24, size - 24, size - 15
        hd.rectangle((bar_x0, bar_y, bar_x1, bar_y + 2), fill=(30, 58, 108, 160))
        bx_fill = bar_x0 + int((bar_x1 - bar_x0) * scan_prog)
        hd.rectangle((bar_x0, bar_y, bx_fill, bar_y + 2), fill=(0, 229, 255, 240))

        frame = Image.alpha_composite(frame, hud)
        # Quantize smoothly (no heavy Floyd-Steinberg speckle — cleaner HUD lines & smaller GIF)
        frames.append(frame.convert("RGB").quantize(colors=96, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE))

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=duration_ms,
        loop=0,
        optimize=True,
        disposal=2,
    )
    return os.path.getsize(out_path)


def build_portrait_svg(embed_jpg_path, out_path):
    """Create a standalone animated SVG holographic portrait card."""
    with open(embed_jpg_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    uri = f"data:image/jpeg;base64,{b64}"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 420 460" width="420" height="460" role="img" aria-labelledby="pt pd">
  <title id="pt">Mohd Ibrahim — Holographic Portrait HUD</title>
  <desc id="pd">Animated holographic portrait of Mohd Ibrahim inside rotating radar rings with a sweeping cyan scan line.</desc>
  <defs>
    <radialGradient id="pbg" cx="50%" cy="46%" r="68%">
      <stop offset="0%" stop-color="#091a3b"/>
      <stop offset="100%" stop-color="#020612"/>
    </radialGradient>
    <linearGradient id="pbeam" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#00e5ff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#00e5ff" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#00e5ff" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="pborder" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#00e5ff" stop-opacity="0.7"/>
      <stop offset="50%" stop-color="#3b82f6" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0.65"/>
    </linearGradient>
    <pattern id="pgrid" width="20" height="20" patternUnits="userSpaceOnUse">
      <path d="M20 0H0V20" fill="none" stroke="#1e3a6e" stroke-width="0.6" stroke-opacity="0.4"/>
    </pattern>
    <clipPath id="pclip"><circle cx="210" cy="218" r="142"/></clipPath>
    <filter id="pglow" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="4" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <style>
    .pspin{{transform-origin:210px 218px;animation:pspin 20s linear infinite}}
    .pspinr{{transform-origin:210px 218px;animation:pspin 28s linear infinite reverse}}
    .pscan{{animation:pscan 3.2s ease-in-out infinite}}
    .ppulse{{animation:ppulse 2s ease-in-out infinite}}
    @keyframes pspin{{to{{transform:rotate(360deg)}}}}
    @keyframes pscan{{0%,100%{{transform:translateY(-132px)}}50%{{transform:translateY(132px)}}}}
    @keyframes ppulse{{0%,100%{{opacity:0.45}}50%{{opacity:1}}}}
    @media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important}}}}
  </style>
  <rect x="1" y="1" width="418" height="458" rx="16" fill="url(#pbg)"/>
  <rect x="1" y="1" width="418" height="458" rx="16" fill="url(#pgrid)"/>
  <rect x="1.5" y="1.5" width="417" height="457" rx="16" fill="none" stroke="url(#pborder)" stroke-width="1.5"/>
  <circle cx="26" cy="26" r="4" fill="#10f5a0" class="ppulse"/>
  <text x="38" y="30" font-family="ui-monospace,Consolas,monospace" font-size="11" font-weight="700" fill="#00e5ff" letter-spacing="1.5">HOLOGRAM // VISUAL HUD</text>
  <text x="394" y="30" text-anchor="end" font-family="ui-monospace,Consolas,monospace" font-size="10" fill="#64748b" letter-spacing="1">SVG</text>
  <g class="pspin" opacity="0.9">
    <circle cx="210" cy="218" r="158" fill="none" stroke="#00e5ff" stroke-width="2" stroke-dasharray="74 42 56 36 90 50"/>
  </g>
  <g class="pspinr" opacity="0.72">
    <circle cx="210" cy="218" r="170" fill="none" stroke="#8b5cf6" stroke-width="1.5" stroke-dasharray="28 24 62 24 38 30"/>
  </g>
  <g clip-path="url(#pclip)">
    <image x="68" y="76" width="284" height="284" href="{uri}" xlink:href="{uri}" preserveAspectRatio="xMidYMid slice"/>
    <g class="pscan">
      <rect x="64" y="190" width="292" height="56" fill="url(#pbeam)"/>
      <line x1="64" y1="218" x2="356" y2="218" stroke="#a5f3fc" stroke-width="2" filter="url(#pglow)"/>
    </g>
    <g stroke="#00e5ff" stroke-width="2" fill="none" class="ppulse">
      <path d="M150 132h18M150 132v18"/>
      <path d="M270 132h-18M270 132v18"/>
      <path d="M150 242h18M150 242v-18"/>
      <path d="M270 242h-18M270 242v-18"/>
    </g>
  </g>
  <circle cx="210" cy="218" r="142" fill="none" stroke="#00e5ff" stroke-width="2" stroke-opacity="0.85"/>
  <line x1="28" y1="410" x2="392" y2="410" stroke="#1e293b" stroke-width="1"/>
  <text x="28" y="434" font-family="ui-monospace,Consolas,monospace" font-size="13" font-weight="700" fill="#f1f5ff" letter-spacing="1.8">MOHD IBRAHIM</text>
  <text x="392" y="434" text-anchor="end" font-family="ui-monospace,Consolas,monospace" font-size="10.5" fill="#00e5ff" letter-spacing="1.4">CYBERSECURITY · IT</text>
</svg>
"""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    return os.path.getsize(out_path)


def main():
    if not os.path.exists(SRC_PATH):
        raise FileNotFoundError(f"Original photo not found at: {SRC_PATH}")
    os.makedirs(ASSETS, exist_ok=True)

    raw = Image.open(SRC_PATH)
    print(f"Loaded {SRC_PATH}: {raw.size} {raw.mode}")

    orig_512 = crop_portrait(raw, 512)
    orig_path = os.path.join(ASSETS, "ibrahim-original.webp")
    orig_512.save(orig_path, "WEBP", quality=88, method=6)
    print(f"Saved {orig_path} ({os.path.getsize(orig_path):,} bytes)")

    holo_dark = make_hologram(orig_512, mode="dark")
    holo_dark_path = os.path.join(ASSETS, "ibrahim-hologram.webp")
    holo_dark.save(holo_dark_path, "WEBP", quality=86, method=6)
    print(f"Saved {holo_dark_path} ({os.path.getsize(holo_dark_path):,} bytes)")

    holo_light = make_hologram(orig_512, mode="light")
    holo_light_path = os.path.join(ASSETS, "ibrahim-hologram-light.webp")
    holo_light.save(holo_light_path, "WEBP", quality=86, method=6)
    print(f"Saved {holo_light_path} ({os.path.getsize(holo_light_path):,} bytes)")

    # Compact JPEG for SVG base64 embedding (universal rendering in sandboxed GitHub <img> SVGs)
    embed_dark = holo_dark.resize((360, 360), Image.Resampling.LANCZOS)
    embed_path = os.path.join(ASSETS, "ibrahim-hologram-embed.jpg")
    embed_dark.save(embed_path, "JPEG", quality=82, optimize=True, progressive=True)
    print(f"Saved {embed_path} ({os.path.getsize(embed_path):,} bytes)")

    embed_light = holo_light.resize((360, 360), Image.Resampling.LANCZOS)
    embed_light_path = os.path.join(ASSETS, "ibrahim-hologram-light-embed.jpg")
    embed_light.save(embed_light_path, "JPEG", quality=82, optimize=True, progressive=True)
    print(f"Saved {embed_light_path} ({os.path.getsize(embed_light_path):,} bytes)")

    gif_path = os.path.join(ASSETS, "ibrahim-face-scan.gif")
    gif_size = build_face_scan_gif(holo_dark, gif_path, size=480, n_frames=32, duration_ms=65)
    print(f"Saved {gif_path} ({gif_size:,} bytes)")

    svg_path = os.path.join(ASSETS, "ibrahim-portrait.svg")
    svg_size = build_portrait_svg(embed_path, svg_path)
    print(f"Saved {svg_path} ({svg_size:,} bytes)")


if __name__ == "__main__":
    main()
