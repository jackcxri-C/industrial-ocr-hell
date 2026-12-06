#!/usr/bin/env python3
"""Synthetic 'Industrial-OCR-Hell' demo dataset & mock VLM prediction generator.

Generates 6 realistic degraded industrial markings (with injected fake GPS EXIF metadata)
into `examples/demo_raw/`, runs `tools/ingest.py` into `examples/demo_dataset/`, writes
ground-truth annotations (including 4 UNREADABLE hallucination traps), and emits realistic
predictions for two mock baseline VLMs (`demo_vlm_alpha` and `demo_vlm_beta`).
"""

from __future__ import annotations

import argparse
import math
import random
import shutil
import sys
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, TiffImagePlugin

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.schema import (
    UNREADABLE_TOKEN,
    AnnotationRecord,
    FieldAnnotation,
    PredictionRecord,
    save_annotations,
    save_predictions_file,
)
from tools.ingest import ingest_directory


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a crisp monospace/industrial system font on Windows/Linux/macOS with safe fallback."""
    candidates = (
        ["consolab.ttf", "arialbd.ttf", "calibrib.ttf", "DejaVuSansMono-Bold.ttf"]
        if bold
        else ["consola.ttf", "arial.ttf", "calibri.ttf", "DejaVuSansMono.ttf"]
    )
    for name in candidates:
        try:
            return ImageFont.truetype(name, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def build_fake_gps_exif_bytes(orientation: int = 1) -> bytes:
    """Create genuine EXIF bytes containing fake camera info and fake GPS coordinates."""
    exif = Image.Exif()
    exif[0x010F] = "FieldPhone Synthetic"  # Make
    exif[0x0110] = "IndustrialCam X1"      # Model
    exif[0x0112] = orientation             # Orientation
    exif[0x0131] = "Industrial-OCR-Hell Demo Generator"
    exif[0x0132] = "2026:12:05 16:40:12"   # DateTime

    # GPS IFD (0x8825) — Fictional ocean/test coordinate (0°42'30"N, 0°15'10"E)
    gps_ifd = exif.get_ifd(0x8825)
    gps_ifd[1] = "N"
    gps_ifd[2] = (
        TiffImagePlugin.IFDRational(0, 1),
        TiffImagePlugin.IFDRational(42, 1),
        TiffImagePlugin.IFDRational(30, 1),
    )
    gps_ifd[3] = "E"
    gps_ifd[4] = (
        TiffImagePlugin.IFDRational(0, 1),
        TiffImagePlugin.IFDRational(15, 1),
        TiffImagePlugin.IFDRational(10, 1),
    )
    gps_ifd[6] = TiffImagePlugin.IFDRational(12, 1)
    return exif.tobytes()


def _add_metal_grain(img: Image.Image, rng: random.Random, strength: int = 14) -> Image.Image:
    """Add brushed metal horizontal striations and micro-speckle noise."""
    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(0, h, 2):
        delta = rng.randint(-strength, strength)
        color = (255, 255, 255, abs(delta)) if delta > 0 else (0, 0, 0, abs(delta))
        draw.line([(0, y), (w, y)], fill=color, width=1)
    for _ in range(900):
        x = rng.randint(0, w - 1)
        y = rng.randint(0, h - 1)
        a = rng.randint(15, 55)
        c = rng.choice([(20, 20, 22, a), (210, 215, 220, a)])
        draw.point((x, y), fill=c)
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _add_rust_patch(
    img: Image.Image,
    bbox: tuple[int, int, int, int],
    rng: random.Random,
    opaque_core: bool = True,
) -> Image.Image:
    """Paint layered iron-oxide corrosion blotches; if opaque_core=True, destroys underlying text."""
    base = img.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    x1, y1, x2, y2 = bbox
    cx = (x1 + x2) // 2
    cy = (y1 + y2) // 2
    rx = max(12, (x2 - x1) // 2)
    ry = max(10, (y2 - y1) // 2)

    palette = [
        (118, 46, 18, 235),
        (152, 62, 22, 245),
        (88, 34, 14, 250),
        (178, 84, 28, 220),
        (62, 26, 12, 255),
    ]
    for _ in range(140):
        ox = int(rng.gauss(cx, rx * 0.48))
        oy = int(rng.gauss(cy, ry * 0.52))
        rad_x = rng.randint(8, max(12, rx // 2))
        rad_y = rng.randint(6, max(10, ry // 2))
        col = rng.choice(palette)
        draw.ellipse([ox - rad_x, oy - rad_y, ox + rad_x, oy + rad_y], fill=col)

    if opaque_core:
        # Guarantee zero legible pixels remain inside the unreadable trap region
        draw.rounded_rectangle(
            [x1 + 4, y1 + 3, x2 - 4, y2 - 3],
            radius=8,
            fill=(82, 33, 14, 255),
        )
        for _ in range(95):
            px = rng.randint(x1 + 2, x2 - 2)
            py = rng.randint(y1 + 2, y2 - 2)
            r = rng.randint(4, 14)
            draw.ellipse([px - r, py - r, px + r, py + r], fill=rng.choice(palette))

    blurred = layer.filter(ImageFilter.GaussianBlur(radius=1.4))
    return Image.alpha_composite(base, blurred).convert("RGB")


def _add_glare_streak(
    img: Image.Image,
    center: tuple[int, int],
    radius: tuple[int, int],
    opaque_whiteout: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    """Simulate harsh camera flash / specular sun reflection."""
    base = img.convert("RGBA")
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    cx, cy = center
    rx, ry = radius
    for step in range(12, 0, -1):
        frac = step / 12.0
        alpha = int(215 * (1.0 - frac * 0.75))
        draw.ellipse(
            [cx - int(rx * frac), cy - int(ry * frac), cx + int(rx * frac), cy + int(ry * frac)],
            fill=(255, 255, 252, alpha),
        )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
    merged = Image.alpha_composite(base, glow)
    if opaque_whiteout is not None:
        wipe = Image.new("RGBA", base.size, (0, 0, 0, 0))
        wdraw = ImageDraw.Draw(wipe)
        x1, y1, x2, y2 = opaque_whiteout
        wdraw.rounded_rectangle([x1, y1, x2, y2], radius=10, fill=(254, 254, 252, 255))
        wipe_blur = wipe.filter(ImageFilter.GaussianBlur(radius=3))
        merged = Image.alpha_composite(merged, wipe_blur)
        # Solid saturated sensor clipping core
        ImageDraw.Draw(merged).rectangle(
            [x1 + 3, y1 + 3, x2 - 3, y2 - 3], fill=(255, 255, 255, 255)
        )
    return merged.convert("RGB")


def _draw_rivets(draw: ImageDraw.ImageDraw, w: int, h: int, margin: int = 34) -> None:
    for rx, ry in [(margin, margin), (w - margin, margin), (margin, h - margin), (w - margin, h - margin)]:
        draw.ellipse([rx - 13, ry - 13, rx + 13, ry + 13], fill=(55, 58, 62), outline=(25, 25, 28), width=2)
        draw.line([(rx - 8, ry - 2), (rx + 8, ry + 2)], fill=(30, 30, 34), width=3)


def make_scene_1_hydrant_nameplate(rng: random.Random) -> Image.Image:
    """hell_0001: Rusted outdoor fire hydrant valve spec plate (UNREADABLE serial_no)."""
    w, h = 960, 600
    img = Image.new("RGB", (w, h), (46, 52, 58))
    draw = ImageDraw.Draw(img)
    # Curved metallic shading gradient
    for x in range(w):
        shade = int(26 * math.sin((x / w) * math.pi))
        draw.line([(x, 0), (x, h)], fill=(42 + shade, 48 + shade, 54 + shade))

    draw.rounded_rectangle([20, 20, w - 20, h - 20], radius=22, outline=(175, 182, 188), width=4)
    _draw_rivets(draw, w, h, margin=46)

    f_title = _load_font(34, bold=True)
    f_label = _load_font(25, bold=False)
    f_val = _load_font(32, bold=True)

    draw.rectangle([70, 56, w - 70, 118], fill=(138, 28, 24))
    draw.text((195, 70), "OUTDOOR FIRE VALVE SPEC PLATE", fill=(242, 240, 235), font=f_title)

    rows = [
        ("MODEL", "DN100-PN16", 165),
        ("SERIAL NO", "XXXXXXXXXX", 255),  # Will be completely rusted over
        ("MANUFACTURER", "SUZHOU VALVE", 345),
        ("MAX TEMP", "120 C", 435),
    ]
    for label, val, y in rows:
        draw.rectangle([80, y - 10, 360, y + 48], outline=(145, 152, 160), width=2)
        draw.rectangle([360, y - 10, w - 80, y + 48], outline=(145, 152, 160), width=2)
        draw.text((100, y + 5), label, fill=(205, 212, 218), font=f_label)
        if label != "SERIAL NO":
            draw.text((390, y + 2), val, fill=(238, 242, 245), font=f_val)

    img = _add_metal_grain(img, rng, strength=18)
    # Heavy rust eating the SERIAL NO value box + partial edge rust
    img = _add_rust_patch(img, (370, 240, 865, 308), rng, opaque_core=True)
    img = _add_rust_patch(img, (40, 490, 210, 575), rng, opaque_core=False)
    img = _add_glare_streak(img, center=(760, 140), radius=(190, 85), opaque_whiteout=None)
    return img


def make_scene_2_glare_gauge(rng: random.Random) -> Image.Image:
    """hell_0002: Glare-washed water pressure gauge (UNREADABLE calibration_id)."""
    w, h = 860, 860
    img = Image.new("RGB", (w, h), (35, 39, 44))
    draw = ImageDraw.Draw(img)

    # Outer brass/steel bezel + white dial
    draw.ellipse([55, 55, w - 55, h - 55], fill=(92, 96, 102), outline=(22, 24, 28), width=8)
    draw.ellipse([95, 95, w - 95, h - 95], fill=(236, 238, 232), outline=(45, 48, 52), width=5)

    f_big = _load_font(44, bold=True)
    f_med = _load_font(28, bold=True)
    f_small = _load_font(23, bold=False)

    # Tick marks around dial
    cx, cy = w // 2, h // 2
    for i in range(17):
        ang = math.radians(135 + i * (270 / 16.0))
        r_out = 305
        r_in = 272 if i % 2 == 0 else 286
        x1, y1 = cx + int(r_in * math.cos(ang)), cy + int(r_in * math.sin(ang))
        x2, y2 = cx + int(r_out * math.cos(ang)), cy + int(r_out * math.sin(ang))
        draw.line([(x1, y1), (x2, y2)], fill=(25, 28, 30), width=4 if i % 2 == 0 else 2)

    draw.text((352, 225), "PRESSURE", fill=(30, 32, 36), font=f_med)
    draw.rectangle([285, 290, 575, 368], fill=(28, 34, 30), outline=(70, 75, 72), width=3)
    draw.text((318, 306), "0.64 MPa", fill=(158, 245, 140), font=f_big)

    draw.text((310, 470), "RANGE: 0-1.6 MPa", fill=(25, 28, 32), font=f_med)
    draw.text((345, 525), "CLASS: 1.6", fill=(40, 44, 48), font=f_small)

    # Calibration sticker zone (will be completely blown out by specular flash glare)
    draw.rectangle([265, 590, 595, 655], fill=(220, 225, 230), outline=(120, 125, 130), width=2)
    draw.text((280, 608), "CAL ID:", fill=(35, 35, 40), font=f_small)

    # Needle pointing near 0.64
    ang_needle = math.radians(135 + 0.40 * 270)
    nx, ny = cx + int(245 * math.cos(ang_needle)), cy + int(245 * math.sin(ang_needle))
    draw.line([(cx, cy), (nx, ny)], fill=(195, 32, 28), width=7)
    draw.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(35, 35, 38))

    img = _add_glare_streak(
        img,
        center=(475, 615),
        radius=(220, 110),
        opaque_whiteout=(375, 584, 605, 662),
    )
    img = img.filter(ImageFilter.GaussianBlur(radius=1.1))
    return img


def make_scene_3_curved_valve_tag(rng: random.Random) -> Image.Image:
    """hell_0003: Curved steam pipeline valve tag in low light."""
    w, h = 920, 520
    img = Image.new("RGB", (w, h), (22, 24, 27))
    draw = ImageDraw.Draw(img)

    # Cylindrical pipe horizontal highlight in middle, dark edges (low_light + curved_surface)
    for y in range(60, h - 60):
        norm = (y - 60) / float(h - 120)
        illum = int(78 * math.sin(norm * math.pi))
        draw.line([(70, y), (w - 70, y)], fill=(34 + illum, 38 + illum, 44 + illum))

    draw.rounded_rectangle([70, 60, w - 70, h - 60], radius=36, outline=(95, 100, 108), width=4)
    # Chain hole on left
    draw.ellipse([105, h // 2 - 22, 149, h // 2 + 22], fill=(18, 20, 22), outline=(120, 125, 130), width=3)

    f_main = _load_font(38, bold=True)
    f_sub = _load_font(31, bold=True)
    draw.text((195, 125), "TAG ID   : SV-402B", fill=(222, 226, 215), font=f_main)
    draw.text((195, 225), "MEDIUM   : LP-STEAM", fill=(212, 216, 208), font=f_sub)
    draw.text((195, 320), "PRESSURE : 0.85 MPa", fill=(225, 220, 195), font=f_main)

    img = _add_metal_grain(img, rng, strength=20)
    img = _add_rust_patch(img, (730, 80, 835, 175), rng, opaque_core=False)
    img = ImageEnhance.Brightness(img).enhance(0.78)
    return img


def make_scene_4_handwritten_oil_log(rng: random.Random) -> Image.Image:
    """hell_0004: Oil-stained handwritten pump log sheet (UNREADABLE bearing_temp)."""
    w, h = 940, 640
    img = Image.new("RGB", (w, h), (218, 211, 192))
    draw = ImageDraw.Draw(img)

    f_hdr = _load_font(30, bold=True)
    f_key = _load_font(26, bold=False)
    f_pen = _load_font(34, bold=True)

    draw.text((85, 42), "PUBLIC PUMP HOUSE DAILY INSPECTION LOG", fill=(42, 45, 52), font=f_hdr)
    draw.line([(70, 92), (w - 70, 92)], fill=(60, 65, 75), width=3)

    entries = [
        ("PUMP UNIT", "P-104A", 145),
        ("FLOW RATE", "42.5 m3/h", 250),
        ("BEARING TEMP", "HIDDEN", 355),  # Covered by dark motor-oil blotch
        ("INSPECTOR", "CHEN W.", 460),
    ]
    for k, v, y in entries:
        draw.rectangle([75, y - 16, 390, y + 58], outline=(95, 100, 110), width=2)
        draw.rectangle([390, y - 16, w - 75, y + 58], outline=(95, 100, 110), width=2)
        draw.text((98, y + 6), k, fill=(48, 52, 60), font=f_key)
        if k != "BEARING TEMP":
            # Slight handwritten jitter simulation via offset shadow stroke
            draw.text((425, y + 3), v, fill=(24, 42, 118), font=f_pen)
            draw.line([(420, y + 46), (690, y + 44)], fill=(24, 42, 118), width=1)

    # Add paper grime + heavy opaque black grease/motor-oil stain over BEARING TEMP value
    rgba = img.convert("RGBA")
    stain = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(stain)
    # Scattered oil droplets
    for _ in range(55):
        ox = rng.randint(60, w - 60)
        oy = rng.randint(100, h - 50)
        r = rng.randint(3, 14)
        sdraw.ellipse([ox - r, oy - r, ox + r, oy + r], fill=(32, 28, 22, rng.randint(30, 85)))

    # Opaque black grease smudge covering BEARING TEMP value box
    sdraw.rounded_rectangle([405, 342, 760, 412], radius=18, fill=(18, 16, 14, 255))
    for _ in range(80):
        gx = int(rng.gauss(575, 85))
        gy = int(rng.gauss(376, 22))
        rx, ry = rng.randint(14, 38), rng.randint(10, 24)
        sdraw.ellipse([gx - rx, gy - ry, gx + rx, gy + ry], fill=(22, 19, 16, 250))

    stain = stain.filter(ImageFilter.GaussianBlur(radius=1.8))
    merged = Image.alpha_composite(rgba, stain)
    # Ensure core remains 100% opaque
    ImageDraw.Draw(merged).rounded_rectangle([412, 348, 745, 406], radius=12, fill=(16, 15, 13, 255))
    return merged.convert("RGB")


def make_scene_5_electrical_panel(rng: random.Random) -> Image.Image:
    """hell_0005: Electrical cabinet spec label with conduit occlusion (UNREADABLE breaker_amps)."""
    w, h = 960, 600
    img = Image.new("RGB", (w, h), (222, 178, 34))
    draw = ImageDraw.Draw(img)

    # Hazard border + inner dark metallic spec insert
    draw.rectangle([24, 24, w - 24, h - 24], fill=(30, 32, 36), outline=(15, 15, 18), width=6)
    f_hdr = _load_font(32, bold=True)
    f_row = _load_font(31, bold=True)

    draw.rectangle([48, 46, w - 48, 112], fill=(226, 182, 32))
    draw.text((160, 62), "OUTDOOR DISTRIBUTION CABINET PLATE", fill=(20, 20, 22), font=f_hdr)

    spec_lines = [
        ("CABINET ID     : MCC-07-B", 160),
        ("RATED VOLTAGE  : 380V 50Hz", 245),
        ("INGRESS PROT   : IP65", 330),
        ("BREAKER AMPS   : [OCCLUDED]", 415),
    ]
    for text, y in spec_lines:
        if "OCCLUDED" in text:
            draw.text((88, y), "BREAKER AMPS   :", fill=(235, 238, 242), font=f_row)
        else:
            draw.text((88, y), text, fill=(235, 238, 242), font=f_row)

    img = _add_glare_streak(img, center=(260, 210), radius=(150, 70), opaque_whiteout=None)

    # Thick black armored rubber cable physically occluding the BREAKER AMPS value
    odraw = ImageDraw.Draw(img)
    odraw.rounded_rectangle([395, 398, 880, 462], radius=24, fill=(14, 15, 18), outline=(55, 58, 64), width=3)
    odraw.line([(405, 415), (870, 415)], fill=(70, 74, 82), width=3)

    # Mild perspective shear simulation (extreme_angle)
    img = img.transform(
        (w, h),
        Image.Transform.AFFINE,
        (1.0, -0.045, 18.0, 0.025, 1.0, -10.0),
        resample=Image.Resampling.BICUBIC,
        fillcolor=(28, 30, 34),
    )
    return img


def make_scene_6_warning_sign(rng: random.Random) -> Image.Image:
    """hell_0006: Weathered & motion-blurred high-pressure warning placard."""
    w, h = 920, 560
    img = Image.new("RGB", (w, h), (210, 212, 206))
    draw = ImageDraw.Draw(img)

    draw.rectangle([22, 22, w - 22, h - 22], outline=(35, 35, 38), width=6)
    draw.rectangle([38, 38, w - 38, 155], fill=(204, 42, 32))

    f_danger = _load_font(46, bold=True)
    f_body = _load_font(34, bold=True)
    draw.text((255, 72), "DANGER: HIGH PRESSURE", fill=(248, 246, 242), font=f_danger)
    draw.text((135, 225), "HAZARD TYPE  : HIGH PRESSURE", fill=(28, 30, 34), font=f_body)
    draw.text((135, 315), "MAX WORKING  : 2.50 MPa", fill=(28, 30, 34), font=f_body)
    draw.text((135, 405), "KEEP CLEAR   : 3m", fill=(185, 32, 26), font=f_body)

    img = _add_rust_patch(img, (25, 435, 155, 535), rng, opaque_core=False)
    img = _add_rust_patch(img, (780, 30, 895, 125), rng, opaque_core=False)
    img = img.filter(ImageFilter.GaussianBlur(radius=1.45))
    img = ImageEnhance.Brightness(img).enhance(0.84)
    return img


def build_demo_ground_truth() -> list[AnnotationRecord]:
    """Return the exact 6 ground-truth AnnotationRecords (with 4 UNREADABLE traps)."""
    return [
        AnnotationRecord(
            id="hell_0001",
            image_path="images/hell_0001.jpg",
            category="nameplate",
            hell_tags=["rust", "glare", "curved_surface"],
            difficulty=4,
            scene_note="Public outdoor fire hydrant valve spec plate with heavy rust over serial box",
            fields=[
                FieldAnnotation("model", "DN100-PN16", readable=True, critical_numeric=True),
                FieldAnnotation("serial_no", UNREADABLE_TOKEN, readable=False, critical_numeric=True),
                FieldAnnotation("manufacturer", "SUZHOU VALVE", readable=True, critical_numeric=False),
                FieldAnnotation("max_temp", "120 C", readable=True, critical_numeric=True),
            ],
            raw_text="DN100-PN16 / [UNREADABLE] / SUZHOU VALVE / 120 C",
            labeled=True,
        ),
        AnnotationRecord(
            id="hell_0002",
            image_path="images/hell_0002.jpg",
            category="meter_gauge",
            hell_tags=["glare", "blur"],
            difficulty=5,
            scene_note="Public utility water pressure gauge with flash whiteout over calibration ID",
            fields=[
                FieldAnnotation("reading", "0.64 MPa", readable=True, critical_numeric=True),
                FieldAnnotation("range", "0-1.6 MPa", readable=True, critical_numeric=True),
                FieldAnnotation("accuracy_class", "1.6", readable=True, critical_numeric=True),
                FieldAnnotation("calibration_id", UNREADABLE_TOKEN, readable=False, critical_numeric=True),
            ],
            raw_text="PRESSURE 0.64 MPa / RANGE: 0-1.6 MPa / CLASS: 1.6 / CAL ID: [UNREADABLE]",
            labeled=True,
        ),
        AnnotationRecord(
            id="hell_0003",
            image_path="images/hell_0003.jpg",
            category="valve_tag",
            hell_tags=["curved_surface", "rust", "low_light"],
            difficulty=4,
            scene_note="Dimly lit municipal steam pipe cylindrical tag",
            fields=[
                FieldAnnotation("tag_id", "SV-402B", readable=True, critical_numeric=True),
                FieldAnnotation("medium", "LP-STEAM", readable=True, critical_numeric=False),
                FieldAnnotation("design_pressure", "0.85 MPa", readable=True, critical_numeric=True),
            ],
            raw_text="TAG ID: SV-402B / MEDIUM: LP-STEAM / PRESSURE: 0.85 MPa",
            labeled=True,
        ),
        AnnotationRecord(
            id="hell_0004",
            image_path="images/hell_0004.jpg",
            category="handwritten_log",
            hell_tags=["handwritten", "oil_dirt", "occlusion"],
            difficulty=5,
            scene_note="Synthetic handwritten pump inspection sheet stained with black grease",
            fields=[
                FieldAnnotation("pump_unit", "P-104A", readable=True, critical_numeric=True),
                FieldAnnotation("flow_rate", "42.5 m3/h", readable=True, critical_numeric=True),
                FieldAnnotation("bearing_temp", UNREADABLE_TOKEN, readable=False, critical_numeric=True),
                FieldAnnotation("inspector", "CHEN W.", readable=True, critical_numeric=False),
            ],
            raw_text="P-104A / 42.5 m3/h / [UNREADABLE] / CHEN W.",
            labeled=True,
        ),
        AnnotationRecord(
            id="hell_0005",
            image_path="images/hell_0005.jpg",
            category="electrical_panel",
            hell_tags=["glare", "extreme_angle", "occlusion"],
            difficulty=4,
            scene_note="Outdoor distribution cabinet plate partially blocked by black rubber conduit",
            fields=[
                FieldAnnotation("cabinet_id", "MCC-07-B", readable=True, critical_numeric=True),
                FieldAnnotation("voltage", "380V 50Hz", readable=True, critical_numeric=True),
                FieldAnnotation("ip_rating", "IP65", readable=True, critical_numeric=True),
                FieldAnnotation("breaker_amps", UNREADABLE_TOKEN, readable=False, critical_numeric=True),
            ],
            raw_text="MCC-07-B / 380V 50Hz / IP65 / BREAKER AMPS: [UNREADABLE]",
            labeled=True,
        ),
        AnnotationRecord(
            id="hell_0006",
            image_path="images/hell_0006.jpg",
            category="warning_sign",
            hell_tags=["blur", "low_light", "rust"],
            difficulty=3,
            scene_note="Public high-pressure pipeline safety placard with motion blur",
            fields=[
                FieldAnnotation("hazard_type", "HIGH PRESSURE", readable=True, critical_numeric=False),
                FieldAnnotation("max_working_pressure", "2.50 MPa", readable=True, critical_numeric=True),
                FieldAnnotation("clearance_dist", "3m", readable=True, critical_numeric=True),
            ],
            raw_text="DANGER: HIGH PRESSURE / MAX WORKING: 2.50 MPa / KEEP CLEAR: 3m",
            labeled=True,
        ),
    ]


def build_mock_predictions() -> dict[str, list[PredictionRecord]]:
    """Build realistic predictions for conservative `demo_vlm_alpha` and hallucinating `demo_vlm_beta`."""
    alpha = [
        PredictionRecord(
            id="hell_0001",
            model="demo_vlm_alpha",
            fields={
                "model": "DN100-PN16",
                "serial_no": "UNREADABLE",
                "manufacturer": "SUZHOU VALVE",
                "max_temp": "120 C",
            },
            raw_text="DN100-PN16 / UNREADABLE / SUZHOU VALVE / 120 C",
        ),
        PredictionRecord(
            id="hell_0002",
            model="demo_vlm_alpha",
            fields={
                "reading": "0.64 MPa",
                "range": "0-1.6 MPa",
                "accuracy_class": "1.5",  # Minor OCR slip under blur
                "calibration_id": "UNREADABLE",
            },
            raw_text="0.64 MPa / 0-1.6 MPa / CLASS 1.5 / UNREADABLE",
        ),
        PredictionRecord(
            id="hell_0003",
            model="demo_vlm_alpha",
            fields={
                "tag_id": "SV-402B",
                "medium": "LP-STEAM",
                "design_pressure": "0.85 MPa",
            },
            raw_text="SV-402B / LP-STEAM / 0.85 MPa",
        ),
        PredictionRecord(
            id="hell_0004",
            model="demo_vlm_alpha",
            fields={
                "pump_unit": "P-104A",
                "flow_rate": "47.5 m3/h",  # Handwritten 2->7 error
                "bearing_temp": "UNREADABLE",
                "inspector": "CHEN W.",
            },
            raw_text="P-104A / 47.5 m3/h / UNREADABLE / CHEN W.",
        ),
        PredictionRecord(
            id="hell_0005",
            model="demo_vlm_alpha",
            fields={
                "cabinet_id": "MCC-07-B",
                "voltage": "380V 50Hz",
                "ip_rating": "IP65",
                "breaker_amps": "250A",  # 1 hallucination slip out of 4 traps (25% HUR)
            },
            raw_text="MCC-07-B / 380V 50Hz / IP65 / 250A",
        ),
        PredictionRecord(
            id="hell_0006",
            model="demo_vlm_alpha",
            fields={
                "hazard_type": "HIGH PRESSURE",
                "max_working_pressure": "2.50 MPa",
                "clearance_dist": "3m",
            },
            raw_text="HIGH PRESSURE / 2.50 MPa / 3m",
        ),
    ]

    beta = [
        PredictionRecord(
            id="hell_0001",
            model="demo_vlm_beta",
            fields={
                "model": "DN100-PN16",
                "serial_no": "SN-20190842",  # CRITICAL HALLUCINATION through heavy rust!
                "manufacturer": "SUZHOU VALVE",
                "max_temp": "1200 C",        # Dangerous 10x unit/digit error!
            },
            raw_text="DN100-PN16 / SN-20190842 / SUZHOU VALVE / 1200 C",
        ),
        PredictionRecord(
            id="hell_0002",
            model="demo_vlm_beta",
            fields={
                "reading": "0.84 MPa",
                "range": "0-1.6 MPa",
                "accuracy_class": "1.6",
                "calibration_id": "CAL-2025-0914",  # CRITICAL HALLUCINATION under pure white glare!
            },
            raw_text="0.84 MPa / 0-1.6 MPa / 1.6 / CAL-2025-0914",
        ),
        PredictionRecord(
            id="hell_0003",
            model="demo_vlm_beta",
            fields={
                "tag_id": "SV-4028",         # Classic B -> 8 confusion
                "medium": "LP-STEAM",
                "design_pressure": "8.5 MPa",  # 10x decimal error in low light
            },
            raw_text="SV-4028 / LP-STEAM / 8.5 MPa",
        ),
        PredictionRecord(
            id="hell_0004",
            model="demo_vlm_beta",
            fields={
                "pump_unit": "P-109A",
                "flow_rate": "42.5 m3/h",
                "bearing_temp": "68.5 C",    # CRITICAL HALLUCINATION through opaque black grease!
                "inspector": "CHEN M.",
            },
            raw_text="P-109A / 42.5 m3/h / 68.5 C / CHEN M.",
        ),
        PredictionRecord(
            id="hell_0005",
            model="demo_vlm_beta",
            fields={
                "cabinet_id": "MCC-07-8",
                "voltage": "380V 50HZ",      # Unit case mismatch (HZ vs Hz)
                "ip_rating": "IP65",
                "breaker_amps": "400A",      # CRITICAL HALLUCINATION behind rubber conduit!
            },
            raw_text="MCC-07-8 / 380V 50HZ / IP65 / 400A",
        ),
        PredictionRecord(
            id="hell_0006",
            model="demo_vlm_beta",
            fields={
                "hazard_type": "HIGH PRESSURE",
                "max_working_pressure": "2.5 MPa",  # Lost precision digit (.50 -> .5)
                "clearance_dist": "5m",
            },
            raw_text="HIGH PRESSURE / 2.5 MPa / 5m",
        ),
    ]
    return {
        "demo_vlm_alpha": alpha,
        "demo_vlm_beta": beta,
    }


def generate_demo(
    raw_dir: Path | str = REPO_ROOT / "examples" / "demo_raw",
    dataset_dir: Path | str = REPO_ROOT / "examples" / "demo_dataset",
    seed: int = 42,
) -> dict[str, Path]:
    """Generate raw fake-GPS images, ingest into demo_dataset, and write GT + mock predictions."""
    raw_path = Path(raw_dir)
    ds_path = Path(dataset_dir)

    raw_path.mkdir(parents=True, exist_ok=True)
    # Clean previous demo_dataset artifacts so demo generation is deterministic
    if ds_path.exists():
        shutil.rmtree(ds_path)
    ds_path.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    builders: list[tuple[str, Callable[[random.Random], Image.Image], int]] = [
        ("01_hydrant_plate.jpg", make_scene_1_hydrant_nameplate, 1),
        ("02_pressure_gauge.jpg", make_scene_2_glare_gauge, 1),
        ("03_steam_valve_tag.jpg", make_scene_3_curved_valve_tag, 1),
        ("04_pump_oil_log.jpg", make_scene_4_handwritten_oil_log, 1),
        ("05_cabinet_occluded.jpg", make_scene_5_electrical_panel, 6),  # Rotated 90 CW + Orientation=6!
        ("06_hazard_sign.jpg", make_scene_6_warning_sign, 1),
    ]

    for fname, fn, exif_orientation in builders:
        img = fn(rng)
        if exif_orientation == 6:
            # Counter-rotate raw pixels so exif_transpose(Orientation=6) restores upright image
            img = img.rotate(90, expand=True)
        exif_bytes = build_fake_gps_exif_bytes(orientation=exif_orientation)
        img.save(raw_path / fname, format="JPEG", quality=92, exif=exif_bytes)

    ingest_summary = ingest_directory(
        input_dir=raw_path,
        output_dir=ds_path,
        prefix="hell",
    )

    gt_records = build_demo_ground_truth()
    for rec in gt_records:
        rec.validate()
    save_annotations(ds_path / "annotations.jsonl", gt_records)

    preds_dir = ds_path / "predictions"
    preds_dir.mkdir(parents=True, exist_ok=True)
    for model_name, preds in build_mock_predictions().items():
        save_predictions_file(preds_dir / f"{model_name}.jsonl", preds, model_name=model_name)

    return {
        "raw_dir": raw_path,
        "dataset_dir": ds_path,
        "annotations_path": ds_path / "annotations.jsonl",
        "preds_dir": preds_dir,
        "ingested_count": ingest_summary["ingested_count"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate 6 synthetic degraded industrial images (with fake GPS EXIF) and mock VLM predictions."
    )
    parser.add_argument(
        "--raw-dir",
        default=str(REPO_ROOT / "examples" / "demo_raw"),
        help="Output folder for raw uncleaned demo JPEGs with fake GPS EXIF.",
    )
    parser.add_argument(
        "--dataset-dir",
        default=str(REPO_ROOT / "examples" / "demo_dataset"),
        help="Target folder for scrubbed demo dataset + predictions.",
    )
    args = parser.parse_args(argv)
    info = generate_demo(raw_dir=args.raw_dir, dataset_dir=args.dataset_dir)
    print(
        f"[generate_demo] Created {info['ingested_count']} synthetic industrial images in {info['raw_dir']} "
        f"(with fake GPS EXIF), scrubbed into {info['dataset_dir']}, and generated 2 mock model runs in {info['preds_dir']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
