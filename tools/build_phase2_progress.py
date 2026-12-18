#!/usr/bin/env python3
"""Build the first editable Phase-2 design-development package from the supplied files.

Inputs are the DWG-derived DXFs and PDFs extracted into ./extracted/ (kept out of Git).
All new geometry is explicitly marked as a concept/proposal where dimensions are not
present in the source.  This script does not create a native DWG or structural design.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import ezdxf
import pymupdf as fitz
import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "extracted"
OUT = ROOT / "deliverables" / "phase2"
CAD = OUT / "cad"
SCHEDULES = OUT / "schedules"
MODEL = OUT / "model"
RENDERS = OUT / "renders"

PLAN_DXF = SRC / "ALL_PLANS_COMBINED.dwg.dxf"
FACADE_DXF = SRC / "FACADE_ELEVATION.dwg.dxf"
FINISH_PDF = SRC / "FINISHING_SCHEDULE.pdf چت جی پی تی.pdf"
GROUND_RENDER = SRC / "ground_ezdxf.png"

# Verified project geometry / source levels, all plan coordinates in metres.
PLAN_X_OFFSETS = {"B1": 0.0, "G": 20.0, "1F": 40.0, "2F": 60.0, "3F": 80.0, "4F": 100.0}
FLOOR_LEVELS = [("GROUND", 0.00), ("LEVEL 01", 3.40), ("LEVEL 02", 6.60),
                ("LEVEL 03", 9.80), ("LEVEL 04", 13.00), ("ROOF SLAB", 16.20),
                ("PARAPET TOP", 17.10)]
STORY_LEVELS = [0.0, 3.4, 6.6, 9.8, 13.0, 16.2]
LW = {"x0": 29.25, "x1": 31.65, "y0": 26.80, "y1": 29.20}  # provisional 2.40 x 2.40 m

PAGE_W, PAGE_H = landscape(A3)
INK = colors.HexColor("#1E2A32")
MUTED = colors.HexColor("#5C6870")
TEAL = colors.HexColor("#2B7A78")
TEAL_DARK = colors.HexColor("#1D5B5A")
PALE = colors.HexColor("#F3F1EC")
PAPER = colors.HexColor("#FBFAF7")
STONE = colors.HexColor("#D6CCBC")
WARM_GREY = colors.HexColor("#A9A79F")
DARK = colors.HexColor("#3B4247")
BRONZE = colors.HexColor("#8C7051")
GLASS = colors.HexColor("#A7C5CB")
RED = colors.HexColor("#B94B48")
GREEN = colors.HexColor("#5F8B78")
GRID = colors.HexColor("#B7C0C2")

FLOOR_MAP = {
    "Engineered oak wood 12 mm": ("IF-01", "Engineered oak flooring, 12 mm, matte natural finish"),
    "Porcelain tile 80x80 cm": ("IF-02", "Porcelain tile, 800 x 800 mm (source lists 80 x 80 cm)"),
    "Ceramic tile 30x30 anti-slip": ("IF-03", "Anti-slip ceramic tile, 300 x 300 mm (source lists 30 x 30 cm)"),
    "Porcelain tile 60x60 cm": ("IF-04", "Porcelain tile, 600 x 600 mm"),
    "Polished concrete + seal": ("IF-05", "Polished/sealed concrete; slab build-up by structural design"),
}
WALL_MAP = {
    "Gypsum plaster - emulsion paint": ("IW-01", "Gypsum plaster with emulsion paint; color not stated in source"),
    "Paint - exposed concrete": ("IW-02", "Painted exposed concrete"),
    "Paint + wall timber panel (feature)": ("IW-03", "Paint plus feature timber wall panel"),
    "Ceramic tile to 2.40 m + mosaic": ("IW-04", "Ceramic tile to 2.40 m with mosaic accent"),
    "Ceramic tile 30x45 to 2.40 m": ("IW-05", "Ceramic tile 300 x 450 mm to 2.40 m"),
}
CEILING_MAP = {
    "Paint - exposed concrete": ("IC-01", "Painted exposed-concrete soffit"),
    "Exposed concrete": ("IC-02", "Exposed concrete soffit"),
    "Gypsum plaster - paint": ("IC-03", "Gypsum plaster, painted"),
    "Gypsum board MR - paint": ("IC-04", "Moisture-resistant gypsum board, painted"),
}

FACADE_MATERIALS = [
    {"code": "F-01", "location": "Main upper-floor solid wall fields", "material": "Large-format porcelain / limestone-effect cladding", "color": "Warm ivory, concept RAL 1013", "finish": "Matte, low-gloss stone texture", "thickness": "10 mm panel (concept basis)", "installation": "Concealed mechanical fixing on ventilated aluminum rails; continuous insulation behind", "technical": "Cavity depth and insulation thickness by climate, fire and condensation calculations", "status": "Concept; product and substrate to be verified"},
    {"code": "F-02", "location": "Balcony recesses and selected reveals", "material": "Mineral render on compatible cementitious base", "color": "Warm grey, concept RAL 7032", "finish": "Fine mineral texture", "thickness": "15 mm finish coat (concept basis)", "installation": "Manufacturer-approved reinforced render system; stop beads at all material transitions", "technical": "Substrate, mesh and movement-joint layout to be confirmed", "status": "Concept; system approval required"},
    {"code": "F-03", "location": "Ground-floor plinth and vehicle-entry surround", "material": "Dark basalt-look porcelain / stone", "color": "Graphite, concept RAL 7022", "finish": "Honed / anti-graffiti sealer", "thickness": "20 mm panel (concept basis)", "installation": "Mechanical fixing at exposed plinth; provide drained base and replaceable bottom course", "technical": "Impact resistance and water absorption to be selected for site exposure", "status": "Concept; sample and substrate check required"},
    {"code": "F-04", "location": "Balcony screens, vertical fins, window frames and accent trims", "material": "Powder-coated / anodized aluminum", "color": "Champagne bronze, concept metallic finish", "finish": "Fine satin", "thickness": "50 x 100 mm fin profile shown diagrammatically; section to supplier/engineer", "installation": "Isolated brackets fixed to verified substrate; allow thermal movement and drainage", "technical": "Guard loads, openings and corrosion class to local code and exposure", "status": "Concept; profile and fixing design pending"},
    {"code": "F-05", "location": "Windows and vertical glazed feature bay", "material": "Thermally-broken aluminum frame with Low-E insulating glass", "color": "Neutral-clear glass / dark bronze frame", "finish": "Low-reflectance; visual mock-up required", "thickness": "6 / 16 Ar / 6 mm IGU is a preliminary basis only", "installation": "Perimeter air/water seals, sill pan, head flashing, insulated reveal and drained frame", "technical": "U-value, safety glazing, acoustic and solar factor to project calculations", "status": "Concept; final glass make-up not specified"},
    {"code": "F-06", "location": "Balcony slab-edge bands and roof parapet cap", "material": "Painted precast / concrete edge with folded aluminum coping", "color": "Warm grey edge / bronze cap", "finish": "Smooth concrete; folded cap with drip", "thickness": "Coping 2 mm nominal; slab edge is existing / engineer-defined", "installation": "Continuous waterproofing, end dams and outward drip; thermal bridge treatment by engineer", "technical": "Coping joints, membrane upstand and fall to be detailed to selected system", "status": "Concept; slab and waterproofing design pending"},
]

INTERIOR_MATERIALS = [
    ("IF-01", "Floor", "Engineered oak flooring", "Natural oak / matte (color not stated in source)", "12 mm board per source; underlay and adhesive by substrate", "Floating or bonded system subject to acoustic and substrate review"),
    ("IF-02", "Floor", "Porcelain tile", "Color/pattern not stated in source", "800 x 800 mm module per source; product thickness TBD", "Set out to room axes; grout and movement joints per manufacturer"),
    ("IF-03", "Floor", "Anti-slip ceramic tile", "Color/pattern not stated in source", "300 x 300 mm module per source; product thickness TBD", "Wet-room falls and waterproofing to specialist design"),
    ("IF-04", "Floor", "Porcelain tile", "Color/pattern not stated in source", "600 x 600 mm module per source; product thickness TBD", "Stair finish; nosing/anti-slip detail to be coordinated"),
    ("IF-05", "Floor", "Polished / sealed concrete", "Concrete grey", "Existing slab build-up unknown", "Parking finish and line marking; confirm slip and oil resistance"),
    ("IW-01", "Wall", "Gypsum plaster + emulsion paint", "Color not stated in source", "Thickness not stated", "Primer and washable finish to approved sample"),
    ("IW-02", "Wall", "Painted exposed concrete", "Color not stated in source", "Existing substrate", "Patch/repair level and sealer to be agreed"),
    ("IW-03", "Wall", "Paint + feature timber panel", "Timber tone not stated in source", "Panel thickness / backing TBD", "Allow concealed fixing and movement gaps"),
    ("IW-04", "Wall", "Ceramic tile to 2.40 m + mosaic", "Color/pattern not stated in source", "Tile thickness TBD", "Wet-area waterproofing behind finish; source height retained"),
    ("IW-05", "Wall", "Ceramic tile 300 x 450 mm to 2.40 m", "Color/pattern not stated in source", "Tile thickness TBD", "Wet-area waterproofing behind finish; source height retained"),
    ("IC-01", "Ceiling", "Painted exposed-concrete soffit", "White / color not stated", "Existing soffit", "Services coordination required before closing / painting"),
    ("IC-02", "Ceiling", "Exposed concrete soffit", "Natural concrete", "Existing soffit", "Surface repair and service routes to be coordinated"),
    ("IC-03", "Ceiling", "Gypsum plaster, painted", "Color not stated", "Thickness not stated", "Ceiling level and access panels absent from source"),
    ("IC-04", "Ceiling", "Moisture-resistant gypsum board, painted", "Color not stated", "Board build-up / ceiling void TBD", "Wet-room service access, ventilation and condensation to be coordinated"),
]


def require_sources() -> None:
    missing = [p for p in (PLAN_DXF, FACADE_DXF, FINISH_PDF) if not p.exists()]
    if missing:
        raise FileNotFoundError("Extract the supplied RAR into ./extracted first; missing: " + ", ".join(map(str, missing)))
    for folder in (CAD, SCHEDULES, MODEL, RENDERS):
        folder.mkdir(parents=True, exist_ok=True)


def normalize_text(s: str) -> str:
    return " ".join((s or "").replace("\n", " ").split()).strip()


def extract_finish_schedule() -> list[dict]:
    doc = fitz.open(FINISH_PDF)
    rows: list[list[str]] = []
    for page_index in (0, 1):
        tables = doc[page_index].find_tables().tables
        if not tables:
            raise RuntimeError(f"Could not identify finish schedule table on page {page_index + 1}")
        extracted = tables[0].extract()
        rows.extend(extracted[1:] if page_index == 0 else extracted)

    wall_rows: list[tuple[str, str]] = []
    for page_index, y_min, y_max in ((2, 148.0, 720.0), (3, 70.0, 350.0)):
        grouped: dict[float, list[tuple[float, str]]] = defaultdict(list)
        for word in doc[page_index].get_text("words"):
            x0, y0, _x1, _y1, token, *_rest = word
            if y_min <= y0 <= y_max and token.strip():
                grouped[round(float(y0), 1)].append((float(x0), str(token)))
        for y in sorted(grouped):
            line = sorted(grouped[y], key=lambda p: p[0])
            left = normalize_text(" ".join(token for x, token in line if x < 230.0))
            right = normalize_text(" ".join(token for x, token in line if x >= 230.0))
            if left.upper() in ("WALL FINISH", "WALL") or not left or not right:
                continue
            wall_rows.append((left, right))

    if len(rows) != 58:
        raise RuntimeError(f"Expected 58 room finish rows, extracted {len(rows)}")
    if len(wall_rows) != 58:
        raise RuntimeError(f"Expected 58 paired wall/ceiling rows, extracted {len(wall_rows)}")

    result = []
    for i, raw in enumerate(rows):
        if len(raw) < 5:
            raise RuntimeError(f"Malformed source row {i + 1}: {raw}")
        number, code, room, level, floor_raw = map(normalize_text, raw[:5])
        wall_raw, ceiling_raw = wall_rows[i]
        floor_code, floor_spec = FLOOR_MAP.get(floor_raw, ("TBD", floor_raw))
        wall_code, wall_spec = WALL_MAP.get(wall_raw, ("TBD", wall_raw))
        ceiling_code, ceiling_spec = CEILING_MAP.get(ceiling_raw, ("TBD", ceiling_raw))
        result.append({
            "no": number, "room_code": code, "room": room, "level": level,
            "floor_code": floor_code, "floor_finish": floor_spec,
            "wall_code": wall_code, "wall_finish": wall_spec,
            "ceiling_code": ceiling_code, "ceiling_finish": ceiling_spec,
            "source_floor_finish": floor_raw,
            "source_wall_finish": wall_raw,
            "source_ceiling_finish": ceiling_raw,
        })
    return result


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def ensure_layer(doc, name: str, color: int, lineweight: int = 25, linetype: str = "CONTINUOUS") -> None:
    if linetype not in doc.linetypes:
        doc.linetypes.new(linetype, dxfattribs={"description": "Phase 2 dashed proposal", "pattern": [0.35, 0.18, -0.17]})
    if name not in doc.layers:
        doc.layers.new(name, dxfattribs={"color": color, "lineweight": lineweight, "linetype": linetype})


def add_rect(msp, x0: float, y0: float, x1: float, y1: float, layer: str, *, close: bool = True, color: int | None = None, linetype: str | None = None, lineweight: int | None = None) -> None:
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    attrs = {"layer": layer}
    if color is not None:
        attrs["color"] = color
    if linetype is not None:
        attrs["linetype"] = linetype
    if lineweight is not None:
        attrs["lineweight"] = lineweight
    msp.add_lwpolyline(pts, close=close, dxfattribs=attrs)


def add_text(msp, text: str, x: float, y: float, height: float, layer: str, rotation: float = 0.0, color: int | None = None) -> None:
    attrs = {"insert": (x, y), "height": height, "layer": layer, "rotation": rotation}
    if color is not None:
        attrs["color"] = color
    msp.add_text(text, dxfattribs=attrs)


def arrow(msp, x: float, y: float, direction: int, size: float, layer: str) -> None:
    s = size
    if direction == 1:
        pts = [(x, y), (x + s, y + s * 0.25), (x + s, y - s * 0.25)]
    elif direction == -1:
        pts = [(x, y), (x - s, y + s * 0.25), (x - s, y - s * 0.25)]
    elif direction == 2:
        pts = [(x, y), (x + s * 0.25, y + s), (x - s * 0.25, y + s)]
    else:
        pts = [(x, y), (x + s * 0.25, y - s), (x - s * 0.25, y - s)]
    msp.add_solid(pts, dxfattribs={"layer": layer})


def add_dim_h(msp, x0: float, x1: float, y: float, label: str, base_y: float, layer: str, text_h: float = 0.16) -> None:
    msp.add_line((x0, base_y), (x0, y - 0.12), dxfattribs={"layer": layer})
    msp.add_line((x1, base_y), (x1, y - 0.12), dxfattribs={"layer": layer})
    msp.add_line((x0, y), (x1, y), dxfattribs={"layer": layer})
    arrow(msp, x0, y, 1, 0.10, layer)
    arrow(msp, x1, y, -1, 0.10, layer)
    add_text(msp, label, (x0 + x1) / 2 - len(label) * text_h * 0.22, y + 0.06, text_h, layer)


def add_dim_v(msp, x: float, y0: float, y1: float, label: str, base_x: float, layer: str, text_h: float = 0.16) -> None:
    msp.add_line((base_x, y0), (x + 0.12, y0), dxfattribs={"layer": layer})
    msp.add_line((base_x, y1), (x + 0.12, y1), dxfattribs={"layer": layer})
    msp.add_line((x, y0), (x, y1), dxfattribs={"layer": layer})
    arrow(msp, x, y0, 2, 0.10, layer)
    arrow(msp, x, y1, -2, 0.10, layer)
    add_text(msp, label, x + 0.12, (y0 + y1) / 2, text_h, layer, rotation=90)


def add_lw_proposal(doc, out_path: Path) -> None:
    ensure_layer(doc, "P2-LW-OPTION", 4, 50, "DASHED")
    ensure_layer(doc, "P2-LW-DIM", 4, 35)
    ensure_layer(doc, "P2-LW-NOTE", 1, 35)
    ensure_layer(doc, "P2-LW-SECTION", 1, 50, "DASHED")
    ensure_layer(doc, "P2-LW-GLAZING", 5, 25)
    msp = doc.modelspace()

    # Archived feasibility sketch only: the 2.40 x 2.40 m geometry is unverified and not selected.
    # Existing source entities remain untouched; this separate redline must not be used as a code solution.
    for floor_name, xoff in (("G", 20.0), ("1F", 40.0), ("2F", 60.0), ("3F", 80.0), ("4F", 100.0)):
        x0, x1 = LW["x0"] + xoff - 20.0, LW["x1"] + xoff - 20.0
        add_rect(msp, x0, LW["y0"], x1, LW["y1"], "P2-LW-OPTION", linetype="DASHED", lineweight=50)
        msp.add_line((x0 + 0.08, LW["y0"] + 0.08), (x1 - 0.08, LW["y1"] - 0.08), dxfattribs={"layer": "P2-LW-OPTION", "lineweight": 25})
        msp.add_line((x0 + 0.08, LW["y1"] - 0.08), (x1 - 0.08, LW["y0"] + 0.08), dxfattribs={"layer": "P2-LW-OPTION", "lineweight": 25})
        add_text(msp, f"L-01 {floor_name}", x0 + 0.12, (LW["y0"] + LW["y1"]) / 2, 0.13, "P2-LW-NOTE")

    # Main ground-floor plan callout, 2.40 m clear on both sides.
    gx0, gx1, gy0, gy1 = LW["x0"], LW["x1"], LW["y0"], LW["y1"]
    add_dim_h(msp, gx0, gx1, gy0 - 0.48, "2.40 m CLEAR", gy0, "P2-LW-DIM", 0.15)
    add_dim_v(msp, gx1 + 0.42, gy0, gy1, "2.40 m CLEAR", gx1, "P2-LW-DIM", 0.15)
    msp.add_line((gx1, gy1), (33.1, 29.7), dxfattribs={"layer": "P2-LW-NOTE"})
    add_text(msp, "LEGACY L-01 STUDY ONLY - UNVERIFIED / NOT SELECTED", 33.3, 29.7, 0.17, "P2-LW-NOTE")
    add_text(msp, "2.40 x 2.40 m sketch; open-to-sky status NOT verified", 33.3, 29.35, 0.13, "P2-LW-NOTE")
    add_text(msp, "No local-code minimum, legal exposure or room service confirmed.", 33.3, 29.05, 0.13, "P2-LW-NOTE")
    add_text(msp, "Source cross-marked 3.6 x 3.4 m symbol shifts between floors.", 33.3, 28.75, 0.13, "P2-LW-NOTE")
    add_text(msp, "Do not use this overlay for design, permit or construction.", 33.3, 28.45, 0.13, "P2-LW-NOTE")

    # Section A-A is a hypothetical open shaft only; source levels are shown for comparison.
    sx0, sy0 = 120.0, 0.0
    add_text(msp, "SECTION A-A | HYPOTHETICAL VOID | NOT VALIDATED", sx0, 18.1, 0.22, "P2-LW-NOTE")
    shaft_l, shaft_r = sx0 + 4.5, sx0 + 6.9  # 2.40 m clear
    roof = 16.2
    parapet = 17.1
    msp.add_line((shaft_l, 0.0), (shaft_l, roof), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 50})
    msp.add_line((shaft_r, 0.0), (shaft_r, roof), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 50})
    # Side walls are shown as 200 mm diagrammatic lining only, not a structural design.
    msp.add_line((shaft_l - 0.2, 0.0), (shaft_l - 0.2, roof), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 25})
    msp.add_line((shaft_r + 0.2, 0.0), (shaft_r + 0.2, roof), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 25})
    # Floor edges stop at the lightwell opening; transfer members are deliberately unspecified.
    for name, z in FLOOR_LEVELS[:-1]:
        if z == 0:
            continue
        msp.add_line((sx0 + 0.4, z), (shaft_l - 0.2, z), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
        msp.add_line((shaft_r + 0.2, z), (sx0 + 10.0, z), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
        add_text(msp, f"{z:+.2f}", sx0 + 10.2, z - 0.04, 0.13, "P2-LW-DIM")
        # Conceptual window/vent lines to the court, no dimensions implied.
        if z < roof:
            msp.add_line((shaft_l - 0.2, z + 0.75), (shaft_l - 0.2, z + 2.15), dxfattribs={"layer": "P2-LW-GLAZING", "lineweight": 25})
            msp.add_line((shaft_r + 0.2, z + 0.75), (shaft_r + 0.2, z + 2.15), dxfattribs={"layer": "P2-LW-GLAZING", "lineweight": 25})
    msp.add_line((sx0 + 0.4, 0.0), (shaft_l - 0.2, 0.0), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((shaft_r + 0.2, 0.0), (sx0 + 10.0, 0.0), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((sx0 + 0.4, roof), (shaft_l - 0.2, roof), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((shaft_r + 0.2, roof), (sx0 + 10.0, roof), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    # Roof parapet and rain-management concept.
    msp.add_line((shaft_l - 0.2, roof), (shaft_l - 0.2, parapet), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((shaft_r + 0.2, roof), (shaft_r + 0.2, parapet), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((shaft_l - 0.2, parapet), (shaft_l + 0.35, parapet), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((shaft_r - 0.35, parapet), (shaft_r + 0.2, parapet), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    add_dim_h(msp, shaft_l, shaft_r, -0.5, "2.40 m CLEAR", 0.0, "P2-LW-DIM", 0.16)
    add_dim_v(msp, sx0 + 11.25, 0.0, parapet, "17.10 m TOP", sx0 + 10.0, "P2-LW-DIM", 0.15)
    add_text(msp, "OPEN SKY? VERIFY", shaft_l + 0.28, 16.55, 0.16, "P2-LW-NOTE")
    add_text(msp, "HYPOTHETICAL DAYLIGHT / VENT", shaft_l + 0.22, 12.5, 0.14, "P2-LW-NOTE")
    add_text(msp, "DRAINAGE ROUTE NOT DESIGNED", sx0 + 0.4, -0.95, 0.13, "P2-LW-NOTE")
    # Light arrows in the shaft.
    for yy in (14.8, 12.1, 9.4, 6.7, 4.0, 1.3):
        msp.add_line((shaft_l + 1.2, yy + 0.85), (shaft_l + 1.2, yy), dxfattribs={"layer": "P2-LW-DIM", "lineweight": 25})
        arrow(msp, shaft_l + 1.2, yy, -2, 0.15, "P2-LW-DIM")

    # Section B-B: schematic building-width cut through core; no unverified stair structure.
    bx, by = 137.0, 0.0
    add_text(msp, "SECTION B-B | WIDTH / CORE | SCHEMATIC", bx, 18.1, 0.22, "P2-LW-NOTE")
    add_rect(msp, bx, 0.0, bx + 12.5, 0.25, "P2-LW-SECTION", lineweight=35)
    add_rect(msp, bx, 16.2, bx + 12.5, 16.4, "P2-LW-SECTION", lineweight=35)
    for z in (3.4, 6.6, 9.8, 13.0):
        msp.add_line((bx, z), (bx + 12.5, z), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 35})
    msp.add_line((bx, 0.25), (bx, 16.2), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 50})
    msp.add_line((bx + 12.5, 0.25), (bx + 12.5, 16.2), dxfattribs={"layer": "P2-LW-SECTION", "lineweight": 50})
    # Core is indicated from the source stair/elevator bay; no riser/tread data is assumed.
    add_rect(msp, bx + 4.45, 0.25, bx + 7.05, 16.2, "P2-LW-OPTION", linetype="DASHED", lineweight=25)
    add_text(msp, "STAIR / LIFT CORE - VERIFY SECTION", bx + 4.65, 8.0, 0.14, "P2-LW-NOTE", rotation=90)
    add_dim_h(msp, bx, bx + 12.5, -0.55, "12.50 m OVERALL", 0.0, "P2-LW-DIM", 0.16)
    add_dim_v(msp, bx + 13.5, 0.0, 17.1, "17.10 m", bx + 12.5, "P2-LW-DIM", 0.15)
    add_text(msp, "FLOOR LEVELS PER EXISTING ELEVATION; BEAM / STAIR / LIFT DESIGN PENDING", bx, -1.1, 0.12, "P2-LW-NOTE")

    doc.saveas(out_path)


def add_plan_title_block(doc, out_path: Path) -> None:
    """Save an unmodified source-plan conversion as the separate editable baseline."""
    doc.saveas(out_path)


def ensure_facade_layers(doc) -> None:
    layer_specs = [
        ("A-WALL-F01", 8, 35), ("A-WALL-F02", 30, 25), ("A-PLINTH-F03", 8, 50),
        ("A-METAL-F04", 32, 35), ("A-GLAZING-F05", 4, 25), ("A-SLAB-F06", 7, 50),
        ("A-DIM", 2, 25), ("A-LEVEL", 3, 35), ("A-NOTE", 7, 18),
        ("A-GRID", 9, 13), ("A-DETAIL", 1, 35),
    ]
    for name, color, lw in layer_specs:
        ensure_layer(doc, name, color, lw)


def dxf_rect(msp, x0, y0, x1, y1, layer, lw=25):
    add_rect(msp, x0, y0, x1, y1, layer, lineweight=lw)


def add_front_openings_dxf(msp, x0=0.0, z0=0.0, scale=1.0):
    # Schematic opening geometry; source elevations do not provide a complete window schedule.
    for i, low in enumerate((3.4, 6.6, 9.8, 13.0), start=1):
        balcony = (0.55, low + 0.55, 3.90, low + 2.55)
        center = (4.65, low + 0.92, 7.95, low + 2.35)
        right = (9.20, low + 0.98, 10.95, low + 2.65)
        for rect in (balcony, center, right):
            dxf_rect(msp, x0 + rect[0] * scale, z0 + rect[1] * scale,
                     x0 + rect[2] * scale, z0 + rect[3] * scale, "A-GLAZING-F05", 25)
        # balcony slab and top rail
        msp.add_line((x0 + 0.45 * scale, z0 + (low + 0.22) * scale),
                     (x0 + 4.05 * scale, z0 + (low + 0.22) * scale), dxfattribs={"layer": "A-SLAB-F06", "lineweight": 35})
        msp.add_line((x0 + 0.55 * scale, z0 + (low + 1.20) * scale),
                     (x0 + 3.90 * scale, z0 + (low + 1.20) * scale), dxfattribs={"layer": "A-METAL-F04", "lineweight": 25})
        for fx in (0.72, 1.20, 1.68, 2.16, 2.64, 3.12, 3.60):
            msp.add_line((x0 + fx * scale, z0 + (low + 0.25) * scale),
                         (x0 + fx * scale, z0 + (low + 1.20) * scale), dxfattribs={"layer": "A-METAL-F04", "lineweight": 13})
        # mullions and horizontal sunshade at the central window.
        msp.add_line((x0 + 6.30 * scale, z0 + (low + 0.92) * scale),
                     (x0 + 6.30 * scale, z0 + (low + 2.35) * scale), dxfattribs={"layer": "A-METAL-F04", "lineweight": 18})
        msp.add_line((x0 + 4.45 * scale, z0 + (low + 2.48) * scale),
                     (x0 + 8.10 * scale, z0 + (low + 2.48) * scale), dxfattribs={"layer": "A-METAL-F04", "lineweight": 18})
        add_text(msp, "F-04", x0 + 0.65 * scale, z0 + (low + 1.30) * scale, 0.12 * scale, "A-NOTE")
        add_text(msp, "F-05", x0 + 6.45 * scale, z0 + (low + 1.45) * scale, 0.12 * scale, "A-NOTE")
    dxf_rect(msp, x0 + 0.70 * scale, z0 + 0.45 * scale, x0 + 4.70 * scale, z0 + 2.70 * scale, "A-GLAZING-F05", 25)
    dxf_rect(msp, x0 + 8.30 * scale, z0 + 0.10 * scale, x0 + 9.50 * scale, z0 + 2.35 * scale, "A-GLAZING-F05", 25)
    dxf_rect(msp, x0 + 5.30 * scale, z0 + 1.05 * scale, x0 + 7.10 * scale, z0 + 2.35 * scale, "A-GLAZING-F05", 25)
    add_text(msp, "GARAGE / VEHICLE ENTRY", x0 + 0.95 * scale, z0 + 1.35 * scale, 0.12 * scale, "A-NOTE")
    add_text(msp, "1.20 m ENTRY (SOURCE)", x0 + 8.05 * scale, z0 + 2.55 * scale, 0.13 * scale, "A-NOTE")


def create_facade_concept_dxf(out_path: Path) -> None:
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6  # metres for this concept drawing
    doc.header["$MEASUREMENT"] = 1
    ensure_facade_layers(doc)
    msp = doc.modelspace()
    # Front elevation at (0,0): 12.50 m wide, top of parapet +17.10 m.
    x0 = 0.0
    dxf_rect(msp, x0, 0.0, 12.5, 17.1, "A-WALL-F01", 50)
    dxf_rect(msp, x0, 0.0, 12.5, 0.55, "A-PLINTH-F03", 50)
    for z in (3.4, 6.6, 9.8, 13.0, 16.2):
        msp.add_line((x0, z), (x0 + 12.5, z), dxfattribs={"layer": "A-SLAB-F06", "lineweight": 50})
    msp.add_line((x0, 16.2), (x0 + 12.5, 16.2), dxfattribs={"layer": "A-METAL-F04", "lineweight": 35})
    msp.add_line((x0, 17.1), (x0 + 12.5, 17.1), dxfattribs={"layer": "A-METAL-F04", "lineweight": 50})
    add_front_openings_dxf(msp)
    # Front grid markers and dimension strings.
    for i, gx in enumerate((0.25, 4.25, 8.25, 12.25)):
        msp.add_line((gx, -0.15), (gx, 17.3), dxfattribs={"layer": "A-GRID", "lineweight": 13, "linetype": "DASHED"})
        add_text(msp, "ABCD"[i], gx - 0.08, 17.45, 0.18, "A-GRID")
    add_dim_h(msp, 0.0, 12.5, -0.75, "12.50 m OVERALL", 0.0, "A-DIM", 0.17)
    for idx, (name, z) in enumerate(FLOOR_LEVELS):
        msp.add_line((-0.6, z), (13.4, z), dxfattribs={"layer": "A-LEVEL", "lineweight": 13})
        add_text(msp, f"{name} {z:+.2f}", 13.6, z - 0.06, 0.14, "A-LEVEL")
    for i in range(5):
        z0, z1 = STORY_LEVELS[i], STORY_LEVELS[i + 1]
        add_dim_v(msp, -1.05, z0, z1, f"{z1-z0:.2f}", 0.0, "A-DIM", 0.13)
    add_text(msp, "FRONT ELEVATION | 12.50 m | MATERIAL COMPOSITION PROPOSAL", 0.0, 18.15, 0.24, "A-NOTE")
    add_text(msp, "F-01 MAIN CLADDING", 10.0, 15.4, 0.14, "A-NOTE")
    add_text(msp, "F-02 RECESS", 2.5, 5.8, 0.14, "A-NOTE")
    add_text(msp, "F-03 PLINTH", 10.0, 0.25, 0.14, "A-NOTE")
    add_text(msp, "OPENING PROPORTIONS / BALCONY PROJECTION ARE DESIGN-DEVELOPMENT VALUES; VERIFY WITH PLANS.", 0.0, -1.28, 0.13, "A-NOTE")

    # Long side elevation, origin x=19, length 30 m, same vertical datum.
    ex = 19.0
    dxf_rect(msp, ex, 0.0, ex + 30.0, 17.1, "A-WALL-F01", 50)
    dxf_rect(msp, ex, 0.0, ex + 30.0, 0.55, "A-PLINTH-F03", 50)
    for z in (3.4, 6.6, 9.8, 13.0, 16.2):
        msp.add_line((ex, z), (ex + 30.0, z), dxfattribs={"layer": "A-SLAB-F06", "lineweight": 50})
    msp.add_line((ex, 17.1), (ex + 30.0, 17.1), dxfattribs={"layer": "A-METAL-F04", "lineweight": 50})
    # Existing side elevation shows a centered 3.40 m glazed vertical bay; concept wraps it in bronze fins.
    dxf_rect(msp, ex + 13.3, 0.35, ex + 16.7, 16.2, "A-GLAZING-F05", 35)
    for fin_x in (ex + 13.15, ex + 13.45, ex + 16.55, ex + 16.85):
        msp.add_line((fin_x, 0.3), (fin_x, 16.3), dxfattribs={"layer": "A-METAL-F04", "lineweight": 25})
    # Ground-level side parking bay follows the source's 5.75 m bay dimension; opening height is schematic.
    msp.add_line((ex + 0.0, 3.0), (ex + 5.75, 3.0), dxfattribs={"layer": "A-METAL-F04", "lineweight": 35})
    msp.add_line((ex + 0.0, 3.0), (ex + 0.0, 0.0), dxfattribs={"layer": "A-WALL-F02", "lineweight": 25})
    msp.add_line((ex + 5.75, 3.0), (ex + 5.75, 0.0), dxfattribs={"layer": "A-WALL-F02", "lineweight": 25})
    # Vertical material joint rhythm aligned to source long-axis grid.
    for gx in (5.75, 11.75, 17.75, 23.75):
        msp.add_line((ex + gx, 0.55), (ex + gx, 16.2), dxfattribs={"layer": "A-WALL-F02", "lineweight": 13})
    add_dim_h(msp, ex, ex + 30.0, -0.75, "30.00 m OVERALL", 0.0, "A-DIM", 0.17)
    add_text(msp, "SIDE ELEVATION | 30.00 m | SOLID FIELD + CENTRAL GLAZED SPINE", ex, 18.15, 0.24, "A-NOTE")
    add_text(msp, "F-05", ex + 14.0, 9.0, 0.16, "A-NOTE")
    add_text(msp, "F-04 SOLAR / PRIVACY FINS - ORIENTATION TO BE CONFIRMED", ex + 17.1, 14.0, 0.13, "A-NOTE")
    add_text(msp, "HORIZONTAL JOINTS ALIGN TO FLOOR LEVELS; NO NEW SIDE WINDOWS ADDED.", ex, -1.28, 0.13, "A-NOTE")

    # Typical schematic facade build-up at right of elevations.
    dx, dy = 53.0, 1.0
    add_text(msp, "TYPICAL WALL BUILD-UP | D-01 | NTS", dx, 18.15, 0.22, "A-NOTE")
    layers = [(0.00, 0.01, "F-01 10 mm PANEL"), (0.01, 0.05, "40 mm VENT CAVITY"),
              (0.05, 0.13, "INSULATION: CALCULATE"), (0.13, 0.33, "EXISTING WALL / VERIFY")]
    xx = dx
    for a, b, label in layers:
        w = b - a
        dxf_rect(msp, xx + a * 100, dy + 6.0, xx + b * 100, dy + 11.0, "A-DETAIL", 25)
        add_text(msp, label, xx + a * 100, dy + 5.65, 0.12, "A-NOTE")
    add_text(msp, "SILL: SLOPED METAL FLASHING + DRIP; CONTINUOUS AIR/WATER SEAL.", dx, dy + 4.7, 0.12, "A-NOTE")
    add_text(msp, "BALCONY EDGE / THERMAL BREAK / GUARD LOAD BY STRUCTURAL DESIGN.", dx, dy + 4.4, 0.12, "A-NOTE")
    add_text(msp, "NOT A CONSTRUCTION DETAIL. VERIFY FIRE, MOISTURE, THERMAL AND LOCAL CODE REQUIREMENTS.", dx, dy + 4.1, 0.12, "A-NOTE")

    # Compact material legend, matching labels on both proposed elevations.
    my = 14.8
    add_text(msp, "MATERIAL KEY", dx, my, 0.2, "A-NOTE")
    for item in FACADE_MATERIALS:
        my -= 0.48
        add_text(msp, item["code"] + "  " + item["material"][:45], dx, my, 0.13, "A-NOTE")
    add_text(msp, "CONCEPT ONLY / NOT FOR CONSTRUCTION", dx, -1.28, 0.15, "A-NOTE")
    doc.saveas(out_path)


def write_schedules(rooms: list[dict]) -> None:
    write_csv(SCHEDULES / "room_finish_schedule.csv", rooms)
    write_csv(SCHEDULES / "facade_material_schedule.csv", FACADE_MATERIALS)
    interior_rows = [
        {"code": code, "category": category, "material": material, "color": color,
         "module_or_thickness": thickness, "execution_notes": notes}
        for code, category, material, color, thickness, notes in INTERIOR_MATERIALS
    ]
    write_csv(SCHEDULES / "interior_material_key.csv", interior_rows)

    opening_rows = [
        {"type_code": "D-01", "type": "Internal hinged door", "measured_plan_width_mm": 900, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Plan swing present; room assignment not tagged", "status": "Width measured from source plan arc; height/specification absent"},
        {"type_code": "D-02", "type": "Wider internal / service door", "measured_plan_width_mm": 1000, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Plan swing present; room assignment not tagged", "status": "Width measured from source plan arc; height/specification absent"},
        {"type_code": "D-03", "type": "Main entrance door", "measured_plan_width_mm": 1200, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Existing elevation dimension 1.20 m; verify clear width", "status": "Width shown in source elevation; height/material absent"},
        {"type_code": "D-04", "type": "Compact wet-area door", "measured_plan_width_mm": 850, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Plan swing present; room assignment not tagged", "status": "Width measured from source plan arc; height/specification absent"},
        {"type_code": "W-01", "type": "Plan window group, nominal width 1800", "measured_plan_width_mm": 1800, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Opening operation not tagged", "status": "Plan opening width measured; elevation/sill/head schedule absent"},
        {"type_code": "W-02", "type": "Plan window group, nominal width 1600", "measured_plan_width_mm": 1600, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Opening operation not tagged", "status": "Plan opening width measured; elevation/sill/head schedule absent"},
        {"type_code": "W-03", "type": "Plan window group, nominal width 2200", "measured_plan_width_mm": 2200, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Opening operation not tagged", "status": "Plan opening width measured; elevation/sill/head schedule absent"},
        {"type_code": "W-04", "type": "Large glazed opening, nominal width 3000", "measured_plan_width_mm": 3000, "height_mm": "TBD", "frame_panel_glazing": "TBD", "swing": "Source plan layer is 06_WINDOWS; operation to verify", "status": "Plan opening width measured; elevation/sill/head schedule absent"},
        {"type_code": "X-01", "type": "Cross-marked 3.60 x 3.40 m plan element (type TBD)", "measured_plan_width_mm": "3600 bounding width", "height_mm": "3400 bounding height", "frame_panel_glazing": "Not applicable / TBD", "swing": "Not identified", "status": "Symbol is on 06_WINDOWS layer; may be void, room or other element; not confirmed as a window/opening"},
    ]
    write_csv(SCHEDULES / "door_window_schedule_progress.csv", opening_rows)

    status_rows = [
        {"item": "Source audit / existing plans and elevations", "status": "Complete", "note": "Two AC1032 DWGs parsed; geometry preserved in converted editable DXF baseline"},
        {"item": "Façade elevation concept + material codes", "status": "Concept issued", "note": "New front/side composition; existing heights and overall widths retained; openings need plan coordination"},
        {"item": "Legacy lightwell study L-01 + Section A-A", "status": "HOLD / UNVERIFIED", "note": "2.40 x 2.40 m sketch is not selected or code-checked; do not use as a legal solution"},
        {"item": "Section B-B", "status": "Schematic only", "note": "Core position indicated; stair/elevator/foundation details await structural and measured data"},
        {"item": "Interior finish schedule", "status": "Extracted / coded", "note": "58 source rows preserved; material thicknesses/colors missing where not in source"},
        {"item": "Door/window schedule", "status": "Progress only", "note": "Plan widths measured; elevations, height, frame, glass and handing remain TBD"},
        {"item": "RCP / floor finish layouts", "status": "Blocked", "note": "Room mapping and MEP/lighting/AC data not supplied; no unsupported fixture locations added"},
        {"item": "Kitchen / bath / WC / stair / lift enlargements", "status": "Blocked", "note": "Room labels, clear dimensions, equipment and product data require client confirmation"},
        {"item": "Foundation plan / reinforcement", "status": "Not designed", "note": "Requires structural model, loads and geotechnical report; no sizes or reinforcement invented"},
        {"item": "Native AutoCAD 2026 DWG / SKP", "status": "HOLD", "note": "Required native DWG not produced; DXF is not a substitute; SKP not requested/produced"},
        {"item": "Photorealistic rendering", "status": "Not final", "note": "Current outputs are geometry-matched concept illustrations; photorealistic final waits for approved facade and materials"},
    ]
    write_csv(SCHEDULES / "deliverable_status.csv", status_rows)


def set_font(c, name="Helvetica", size=8, color=INK):
    c.setFont(name, size)
    c.setFillColor(color)


def text(c, x_mm: float, y_mm: float, value: str, size: float = 8, bold: bool = False, color=INK, align="left"):
    # Text sizes are supplied in points; only coordinates are in millimetres.
    set_font(c, "Helvetica-Bold" if bold else "Helvetica", size, color)
    x, y = x_mm * mm, y_mm * mm
    if align == "center":
        c.drawCentredString(x, y, value)
    elif align == "right":
        c.drawRightString(x, y, value)
    else:
        c.drawString(x, y, value)


def line(c, x1, y1, x2, y2, color=INK, width=0.25):
    c.setStrokeColor(color)
    c.setLineWidth(width * mm)
    c.line(x1 * mm, y1 * mm, x2 * mm, y2 * mm)


def rect(c, x, y, w, h, stroke=INK, fill=None, width=0.25):
    c.setLineWidth(width * mm)
    c.setStrokeColor(stroke)
    if fill is not None:
        c.setFillColor(fill)
    c.rect(x * mm, y * mm, w * mm, h * mm, stroke=1, fill=1 if fill is not None else 0)


def sheet_frame(c, sheet_no: str, title: str, subtitle: str, scale: str = "AS NOTED"):
    c.setPageSize((PAGE_W, PAGE_H))
    c.setFillColor(PAPER)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    rect(c, 7, 7, 406, 283, INK, None, 0.25)
    line(c, 7, 29, 413, 29, INK, 0.35)
    text(c, 10, 282, title.upper(), 13, True, INK)
    text(c, 10, 275, subtitle, 7.2, False, MUTED)
    line(c, 7, 269, 413, 269, GRID, 0.2)
    # Compact, consistent title block.
    text(c, 10, 20, "RESIDENTIAL BUILDING | PHASE 2 DESIGN DEVELOPMENT", 7.1, True, INK)
    text(c, 10, 13, "ISSUED FOR REVIEW ONLY  |  NOT FOR CONSTRUCTION  |  2026-12-18  |  REV 00", 6.5, False, MUTED)
    text(c, 308, 20, "SCALE: " + scale, 7.0, False, INK)
    text(c, 385, 20, "SHEET", 6.0, False, MUTED, "right")
    text(c, 409, 13, sheet_no, 11.0, True, TEAL_DARK, "right")


def pill(c, x, y, w, label, fill=TEAL):
    c.setFillColor(fill)
    c.roundRect(x * mm, y * mm, w * mm, 6 * mm, 1.4 * mm, stroke=0, fill=1)
    text(c, x + w / 2, y + 1.6, label, 6.2, True, colors.white, "center")


def draw_front_elevation(c, x0: float, y0: float, s: float, show_dims=True):
    """2D concept elevation in mm sheet units; s = mm per metre."""
    X = lambda v: (x0 + v * s) * mm
    Y = lambda v: (y0 + v * s) * mm
    def L(x1, y1, x2, y2, color=INK, width=0.25):
        line(c, x0 + x1 * s, y0 + y1 * s, x0 + x2 * s, y0 + y2 * s, color, width)
    # Building body and material fields.
    c.setStrokeColor(INK); c.setLineWidth(0.28 * mm)
    c.setFillColor(STONE)
    c.rect(X(0.0), Y(0), 12.5 * s * mm, 16.2 * s * mm, stroke=1, fill=1)
    c.setFillColor(DARK)
    c.rect(X(0.0), Y(0), 12.5 * s * mm, 0.55 * s * mm, stroke=1, fill=1)
    # Base-level accent plane.
    c.setFillColor(WARM_GREY)
    c.rect(X(0.0), Y(0.55), 12.5 * s * mm, (3.4 - 0.55) * s * mm, stroke=1, fill=1)
    # Upper-floor warm ivory walls, with subtle horizontal bands.
    for z0, z1 in zip(STORY_LEVELS[1:-1], STORY_LEVELS[2:]):
        c.setFillColor(STONE)
        c.rect(X(0), Y(z0), 12.5 * s * mm, (z1 - z0) * s * mm, stroke=1, fill=1)
    # Slab-edge bands.
    c.setFillColor(colors.HexColor("#A7A197"))
    for z in STORY_LEVELS[1:]:
        c.rect(X(0), Y(z - 0.10), 12.5 * s * mm, 0.20 * s * mm, stroke=0, fill=1)
    # Main ground-level garage and entrance openings.
    c.setFillColor(colors.HexColor("#454B4E"))
    c.rect(X(0.70), Y(0.45), 4.0 * s * mm, 2.25 * s * mm, stroke=1, fill=1)
    for i in range(7):
        zz = 0.58 + i * 0.30
        L(0.72, zz, 4.68, zz, colors.HexColor("#7E8585"), 0.10)
    c.setFillColor(colors.HexColor("#E2DDD2"))
    c.rect(X(8.30), Y(0.10), 1.20 * s * mm, 2.25 * s * mm, stroke=1, fill=1)
    # Ground floor infill window.
    c.setFillColor(GLASS)
    c.rect(X(5.30), Y(1.05), 1.80 * s * mm, 1.30 * s * mm, stroke=1, fill=1)
    L(6.2, 1.05, 6.2, 2.35, INK, 0.18)
    # Upper story openings, balconies, screens and fins.
    for low in (3.4, 6.6, 9.8, 13.0):
        # Recess panel behind balcony.
        c.setFillColor(WARM_GREY)
        c.rect(X(0.55), Y(low + 0.45), 3.35 * s * mm, 2.05 * s * mm, stroke=0, fill=1)
        # glazed balcony doors
        c.setFillColor(GLASS)
        c.rect(X(0.78), Y(low + 0.55), 2.90 * s * mm, 2.00 * s * mm, stroke=1, fill=1)
        L(2.23, low + 0.55, 2.23, low + 2.55, INK, 0.18)
        # balcony parapet / clear glass and bronze posts
        c.setFillColor(colors.Color(0.69, 0.81, 0.83, alpha=0.55))
        c.rect(X(0.55), Y(low + 0.28), 3.35 * s * mm, 0.88 * s * mm, stroke=1, fill=1)
        for fx in (0.70, 1.18, 1.66, 2.14, 2.62, 3.10, 3.58, 3.84):
            L(fx, low + 0.28, fx, low + 1.18, BRONZE, 0.22)
        L(0.48, low + 0.20, 4.02, low + 0.20, DARK, 0.45)
        # Center window and simple bronze mullions.
        c.setFillColor(GLASS)
        c.rect(X(4.65), Y(low + 0.92), 3.30 * s * mm, 1.43 * s * mm, stroke=1, fill=1)
        L(6.30, low + 0.92, 6.30, low + 2.35, BRONZE, 0.22)
        L(4.45, low + 2.48, 8.10, low + 2.48, BRONZE, 0.35)
        # Square right opening.
        c.setFillColor(GLASS)
        c.rect(X(9.20), Y(low + 0.98), 1.75 * s * mm, 1.67 * s * mm, stroke=1, fill=1)
        L(10.075, low + 0.98, 10.075, low + 2.65, BRONZE, 0.20)
        L(9.20, low + 1.815, 10.95, low + 1.815, BRONZE, 0.20)
        # Vertical fins at balcony edge.
        for fx in (0.42, 0.50, 3.95, 4.03):
            L(fx, low + 0.20, fx, low + 2.70, BRONZE, 0.35)
    # Parapet / cap.
    c.setFillColor(DARK)
    c.rect(X(0), Y(16.2), 12.5 * s * mm, 0.90 * s * mm, stroke=1, fill=1)
    c.setFillColor(BRONZE)
    c.rect(X(0), Y(17.02), 12.5 * s * mm, 0.08 * s * mm, stroke=0, fill=1)
    # Vertical material joints / elevation outline.
    c.setStrokeColor(INK); c.setLineWidth(0.45 * mm)
    c.rect(X(0), Y(0), 12.5 * s * mm, 17.1 * s * mm, stroke=1, fill=0)
    for gx in (4.0, 8.0):
        L(gx, 0, gx, 16.2, colors.HexColor("#8F8D86"), 0.12)
    # Simple leaders and material tags.
    text(c, x0 + 10.15 * s, y0 + 15.25 * s, "F-01", 5.3, True, TEAL_DARK)
    text(c, x0 + 1.65 * s, y0 + 5.50 * s, "F-02", 5.3, True, TEAL_DARK)
    text(c, x0 + 10.15 * s, y0 + 0.18 * s, "F-03", 5.3, True, colors.white)
    text(c, x0 + 0.8 * s, y0 + 2.88 * s, "GARAGE", 4.3, True, colors.white)
    text(c, x0 + 8.30 * s, y0 + 2.48 * s, "1.20 m", 4.4, True, INK)
    if show_dims:
        # Overall width dimension.
        dim_y = y0 - 7.0
        line(c, x0, dim_y + 2, x0, y0, MUTED, 0.13)
        line(c, x0 + 12.5 * s, dim_y + 2, x0 + 12.5 * s, y0, MUTED, 0.13)
        line(c, x0, dim_y, x0 + 12.5 * s, dim_y, MUTED, 0.18)
        text(c, x0 + 6.25 * s, dim_y - 2.4, "12.50 m", 5.6, False, INK, "center")
        # Story levels on right.
        for name, z in FLOOR_LEVELS:
            line(c, x0 + 12.5 * s, y0 + z * s, x0 + 14.1 * s, y0 + z * s, MUTED, 0.13)
            text(c, x0 + 14.3 * s, y0 + z * s - 1.0, f"{z:+.2f}", 5.1, False, MUTED)


def draw_side_elevation(c, x0: float, y0: float, s: float):
    X = lambda v: (x0 + v * s) * mm
    Y = lambda v: (y0 + v * s) * mm
    def L(x1, y1, x2, y2, color=INK, width=0.25):
        line(c, x0 + x1 * s, y0 + y1 * s, x0 + x2 * s, y0 + y2 * s, color, width)
    c.setFillColor(STONE)
    c.setStrokeColor(INK); c.setLineWidth(0.25 * mm)
    c.rect(X(0), Y(0), 30.0 * s * mm, 16.2 * s * mm, stroke=1, fill=1)
    c.setFillColor(DARK)
    c.rect(X(0), Y(0), 30.0 * s * mm, 0.55 * s * mm, stroke=0, fill=1)
    # horizontal slab bands
    c.setFillColor(colors.HexColor("#A7A197"))
    for z in (3.4, 6.6, 9.8, 13.0, 16.2):
        c.rect(X(0), Y(z - 0.10), 30.0 * s * mm, 0.20 * s * mm, stroke=0, fill=1)
    # Central glazed feature bay and fins.
    c.setFillColor(GLASS)
    c.rect(X(13.3), Y(0.35), 3.4 * s * mm, 15.85 * s * mm, stroke=1, fill=1)
    for yy in (14.15, 15.0, 15.85, 16.7):
        L(yy, 0.35, yy, 16.2, BRONZE, 0.35)
    for z in (3.4, 6.6, 9.8, 13.0):
        L(13.3, z, 16.7, z, INK, 0.2)
    # Ground parking/canopy portion shown by existing long elevation.
    c.setFillColor(colors.HexColor("#E5E0D7"))
    c.rect(X(0), Y(0.55), 5.75 * s * mm, 2.75 * s * mm, stroke=1, fill=1)
    c.setFillColor(DARK)
    c.rect(X(0), Y(3.25), 5.75 * s * mm, 0.15 * s * mm, stroke=0, fill=1)
    # Material joints aligned with long-axis grid.
    c.setStrokeColor(colors.HexColor("#9F9B92")); c.setLineWidth(0.12 * mm)
    for joint in (5.75, 11.75, 17.75, 23.75):
        c.line(X(joint), Y(0.55), X(joint), Y(16.2))
    c.setStrokeColor(INK); c.setLineWidth(0.45 * mm)
    c.rect(X(0), Y(0), 30.0 * s * mm, 17.1 * s * mm, stroke=1, fill=0)
    c.setFillColor(DARK)
    c.rect(X(0), Y(16.2), 30.0 * s * mm, 0.9 * s * mm, stroke=0, fill=1)
    # dimensions
    line(c, x0, y0 - 5, x0, y0, MUTED, 0.15)
    line(c, x0 + 30.0 * s, y0 - 5, x0 + 30.0 * s, y0, MUTED, 0.15)
    line(c, x0, y0 - 5, x0 + 30.0 * s, y0 - 5, MUTED, 0.15)
    text(c, x0 + 15 * s, y0 - 8, "30.00 m", 5.6, False, INK, "center")
    text(c, x0 + 13.55 * s, y0 + 8.4 * s, "F-05", 5.4, True, TEAL_DARK)
    text(c, x0 + 18.0 * s, y0 + 15.0 * s, "F-04", 5.2, True, TEAL_DARK)


def draw_header_bar(c, x, y, w, title, detail=""):
    c.setFillColor(INK)
    c.roundRect(x * mm, y * mm, w * mm, 8 * mm, 1.2 * mm, stroke=0, fill=1)
    text(c, x + 3, y + 2.3, title, 7.3, True, colors.white)
    if detail:
        text(c, x + w - 3, y + 2.3, detail, 6.2, False, colors.HexColor("#E7ECEC"), "right")


def draw_source_audit(c):
    sheet_frame(c, "G-001", "Source audit & design basis", "Source geometry/readouts from the uploaded archive; not a survey or code confirmation.", "NTS")
    draw_header_bar(c, 10, 258, 88, "GROUND FLOOR | SOURCE", "")
    if GROUND_RENDER.exists():
        img = Image.open(GROUND_RENDER)
        c.drawImage(str(GROUND_RENDER), 13 * mm, 42 * mm, width=88 * mm, height=198 * mm, preserveAspectRatio=True, anchor="c", mask="auto")
    else:
        rect(c, 13, 42, 88, 198, GRID, None)
        text(c, 20, 140, "Source plan image not available", 8, False, RED)
    text(c, 13, 35, "Ground-floor source view (unmodified); room tags are not present in this plan export.", 6.3, False, MUTED)

    # Right-hand verified data: four compact, non-overlapping cards.
    draw_header_bar(c, 109, 258, 292, "SOURCE DIMENSIONS / DESIGN BASIS", "survey not supplied")
    cards = [
        ("FOOTPRINT", "12.50 x 30.00 m", "Source plan dimensions"),
        ("GRID", "A-D: 4.00 m bays", "Long axis: 5.75 + 6 + 6 + 6 + 5.75 m"),
        ("LEVELS", "+0.00 / +3.40 / +6.60", "+9.80 / +13.00; roof +16.20; parapet +17.10 m"),
        ("SOURCE CAD", "AC1032 / 2 DWGs", "12,014 plan + 2,297 facade entities"),
    ]
    for x, (heading, val, note) in zip((109, 183, 257, 331), cards):
        rect(c, x, 221, 70, 24, GRID, colors.white, 0.18)
        text(c, x + 3, 239, heading, 5.6, True, TEAL_DARK)
        text(c, x + 3, 232, val, 6.0, True, INK)
        text(c, x + 3, 226, note, 4.6, False, MUTED)

    draw_header_bar(c, 109, 210, 292, "SOURCE FILE INVENTORY", "extracted from the provided RAR")
    inventory = [
        "ALL_PLANS_COMBINED.dwg + separate floor-plan PDFs (B1, G, 1F-4F)",
        "FACADE_ELEVATION.dwg + two elevation PDFs (12.50 m and 30.00 m faces)",
        "Finishing schedule: 58 room rows (B1, ground, levels 1-4); Capture.PNG is a viewport only",
    ]
    y = 198
    for item in inventory:
        text(c, 112, y, "- " + item, 5.8, False, INK)
        y -= 6

    draw_header_bar(c, 109, 173, 292, "DESIGN DEVELOPMENT DECISIONS", "concept, not construction issue")
    notes = [
        "01  Retain the 12.50 x 30.00 m footprint and source floor datums.",
        "02  Propose a calm light-stone / warm-grey composition with bronze fins and a central glazed spine.",
        "03  Archive the 2.40 x 2.40 m L-01 sketch as unverified; no lightwell is selected or code-checked.",
        "04  Keep existing plan linework untouched; all proposed geometry is on P2-* layers.",
        "05  Requested AutoCAD 2026 DWG is not produced; current DXF/GLB/OBJ are progress files, not substitutes.",
    ]
    y = 160
    for item in notes:
        text(c, 112, y, item, 5.8, False, INK)
        y -= 8

    draw_header_bar(c, 109, 114, 292, "HOLD POINTS BEFORE TECHNICAL ISSUE", "RFI items needed")
    holds = [
        "Jurisdiction / adopted code, north arrow, street face and neighboring-property conditions are unconfirmed.",
        "Cross-marked 3.60 x 3.40 m element and two rear marks are not identified; caretaker rooms are untagged.",
        "Survey needed: axis chain totals 29.50 m while overall dimension states 30.00 m; confirm legal boundaries.",
        "Ramp 0.60 m limit and approved floor / road levels are ambiguous; no ramp geometry is being assumed.",
        "No structural calculations, column/beam/slab data, foundation scheme, or geotechnical report supplied.",
        "No coordinated MEP / fire / lighting data; facade DWG units need scale verification before cross-file use.",
    ]
    y = 101
    for item in holds:
        text(c, 112, y, "! " + item, 5.5, False, RED)
        y -= 8
    c.showPage()


def draw_facade_sheet(c):
    sheet_frame(c, "A-101", "Façade concept & elevations", "Option 01 — warm mineral palette, shaded balcony rhythm, and a quiet 30 m side plane.", "Front 1:100 / Side 1:200")
    draw_header_bar(c, 10, 258, 165, "FRONT ELEVATION", "12.50 m side; opening sizes conceptual")
    draw_front_elevation(c, x0=22, y0=77, s=9.5, show_dims=True)
    text(c, 22, 59, "Street / entry elevation assumed from supplied elevation drawing; confirm orientation.", 6.1, False, MUTED)
    draw_header_bar(c, 198, 258, 170, "LONG SIDE ELEVATION", "30.00 m side; horizontal datums retained")
    draw_side_elevation(c, x0=208, y0=113, s=5.0)
    # Right material key and concept annotations.
    draw_header_bar(c, 370, 258, 33, "KEY", "")
    key_items = [("F-01", "Ivory porcelain wall field"), ("F-02", "Warm-grey recess"), ("F-03", "Graphite plinth"),
                 ("F-04", "Bronze fins / trims"), ("F-05", "Low-E glazing"), ("F-06", "Slab edge / coping")]
    y = 242
    for code, desc in key_items:
        rect(c, 372, y - 2, 8, 6, TEAL, colors.HexColor("#D9E5E2"), 0.15)
        text(c, 373, y, code, 5.3, True, TEAL_DARK)
        text(c, 382, y, desc, 5.5, False, INK)
        y -= 12
    line(c, 370, 170, 403, 170, GRID, 0.2)
    text(c, 372, 164, "COMPOSITION", 6.4, True, TEAL_DARK)
    design = ["- F-01: large-format warm-ivory",
              "  cladding on upper solid fields.",
              "- F-02: recessed balcony planes",
              "  in warm mineral grey.",
              "- F-04: slim bronze fins frame",
              "  balconies and the glass spine.",
              "- F-05: neutral Low-E glazing",
              "  with thermally-broken frames.",
              "- F-03: durable dark plinth",
              "  around ground-floor openings."]
    y = 154
    for item in design:
        text(c, 372, y, item, 5.35, False, INK)
        y -= 7
    c.setFillColor(colors.HexColor("#FFF1E6"))
    c.roundRect(370 * mm, 68 * mm, 34 * mm, 22 * mm, 1.5 * mm, stroke=0, fill=1)
    text(c, 372, 83, "VERIFY BEFORE", 5.8, True, RED)
    text(c, 372, 76, "Solar orientation, window", 5.2, False, INK)
    text(c, 372, 70, "sizes, privacy and local code.", 5.2, False, INK)
    # Datums, concept dimensions, and limitations.
    draw_header_bar(c, 10, 49, 394, "DATUMS FROM SOURCE ELEVATION", "all openings / balcony projections in this option remain design-development dimensions")
    datum_str = "FFL 0.00 | L01 +3.40 | L02 +6.60 | L03 +9.80 | L04 +13.00 | ROOF +16.20 | PARAPET +17.10 m"
    text(c, 14, 37, datum_str, 6.3, True, INK)
    text(c, 14, 32.5, "Existing opening positions were not fully dimensioned in the source; verify against room layouts before issuing construction elevations.", 5.7, False, MUTED)
    c.showPage()


def draw_lightwell_sheet(c):
    sheet_frame(c, "A-201", "Legacy lightwell study & sections", "Archived 2.40 x 2.40 m sketch only: not verified, not selected, and not a code-compliance proposal.", "Plan 1:150 / Section 1:100")
    draw_header_bar(c, 10, 258, 137, "GROUND FLOOR | LEGACY STUDY", "unverified redline")
    if GROUND_RENDER.exists():
        img = Image.open(GROUND_RENDER)
        ix, iy, iw, ih = 13.0, 37.0, 90.0, 202.5  # ratio matches 1600 x 3600 source render
        c.drawImage(str(GROUND_RENDER), ix * mm, iy * mm, width=iw * mm, height=ih * mm, preserveAspectRatio=False, mask="auto")
        # map the proposal coordinates to the rendered image, whose source viewbox is x=19.7..32.8, y=-0.7..31.7
        px0 = ix + (LW["x0"] - 19.7) / (32.8 - 19.7) * iw
        px1 = ix + (LW["x1"] - 19.7) / (32.8 - 19.7) * iw
        py0 = iy + (LW["y0"] + 0.7) / (31.7 + 0.7) * ih
        py1 = iy + (LW["y1"] + 0.7) / (31.7 + 0.7) * ih
        c.saveState()
        c.setFillAlpha(0.20)
        c.setFillColor(RED)
        c.rect(px0 * mm, py0 * mm, (px1 - px0) * mm, (py1 - py0) * mm, stroke=0, fill=1)
        c.restoreState()
        c.setStrokeColor(RED); c.setLineWidth(0.7 * mm)
        c.rect(px0 * mm, py0 * mm, (px1 - px0) * mm, (py1 - py0) * mm, stroke=1, fill=0)
        text(c, px0 + 1.0, py1 + 1.5, "L-01", 5.5, True, RED)
    text(c, 13, 31, "Legacy redline only; no wall, room, opening or structural change is proposed in this review.", 5.7, False, RED)
    draw_header_bar(c, 157, 258, 246, "SECTION A-A | HYPOTHETICAL VOID", "not validated; floor datums from source")
    # Schematic shaft, 1:100 (10 mm per metre) within drawing sheet.
    sx, sy, s = 224.0, 82.0, 9.2
    shaft_w, shaft_h = 2.4, 17.1
    # outer wall bands
    c.setFillColor(STONE); c.setStrokeColor(INK); c.setLineWidth(0.45 * mm)
    c.rect((sx - 1.0) * mm, sy * mm, (shaft_w * s + 2.0) * mm, shaft_h * s * mm, stroke=1, fill=1)
    c.setFillColor(colors.white)
    c.rect(sx * mm, sy * mm, shaft_w * s * mm, 16.2 * s * mm, stroke=1, fill=1)
    c.setFillColor(DARK)
    c.rect((sx - 1.0) * mm, (sy + 16.2 * s) * mm, 8.0 * mm, 0.9 * s * mm, stroke=1, fill=1)
    # Shaft boundaries and floor plates terminating at opening.
    line(c, sx, sy, sx, sy + 16.2 * s, INK, 0.6)
    line(c, sx + shaft_w * s, sy, sx + shaft_w * s, sy + 16.2 * s, INK, 0.6)
    for z in (3.4, 6.6, 9.8, 13.0, 16.2):
        y = sy + z * s
        line(c, sx - 11, y, sx, y, INK, 0.7)
        line(c, sx + shaft_w * s, y, sx + shaft_w * s + 11, y, INK, 0.7)
        # conceptual opposing windows at the court, not a size commitment
        if z < 16.2:
            c.setFillColor(GLASS)
            c.rect((sx - 0.3) * mm, (y + 5.4) * mm, 3.0 * mm, 12.0 * mm, stroke=1, fill=1)
            c.rect((sx + shaft_w * s - 0.2) * mm, (y + 5.4) * mm, 3.0 * mm, 12.0 * mm, stroke=1, fill=1)
    # Top-open sky and daylight/vent arrows.
    text(c, sx + 1.2, sy + 17.1 * s + 3.5, "OPEN SKY? VERIFY", 5.7, True, TEAL_DARK, "center")
    for xx in (sx + 7.0, sx + 14.0):
        line(c, xx, sy + 15.2 * s, xx, sy + 4.0 * s, TEAL, 0.55)
        c.setFillColor(TEAL)
        p = c.beginPath(); p.moveTo(xx * mm, (sy + 4.0 * s) * mm); p.lineTo((xx - 1.2) * mm, (sy + 6.0 * s) * mm); p.lineTo((xx + 1.2) * mm, (sy + 6.0 * s) * mm); p.close()
        c.drawPath(p, stroke=0, fill=1)
    # Levels.
    for label, z in FLOOR_LEVELS:
        y = sy + z * s
        line(c, sx + shaft_w * s + 11, y, sx + shaft_w * s + 22, y, MUTED, 0.15)
        text(c, sx + shaft_w * s + 23, y - 1.2, f"{z:+.2f}  {label}", 5.4, False, MUTED)
    # Dimensions
    dim_y = sy - 8
    line(c, sx, dim_y + 2, sx, sy, MUTED, 0.15); line(c, sx + shaft_w * s, dim_y + 2, sx + shaft_w * s, sy, MUTED, 0.15)
    line(c, sx, dim_y, sx + shaft_w * s, dim_y, MUTED, 0.2)
    text(c, sx + shaft_w * s / 2, dim_y - 3, "2.40 m CLEAR", 5.6, True, INK, "center")
    line(c, sx - 9, sy, sx - 9, sy + 17.1 * s, MUTED, 0.18)
    text(c, sx - 12, sy + 8.5 * s, "17.10 m", 5.6, True, INK, "center")

    # SECTION B-B: schematic width cut through the source stair/lift core position.
    draw_header_bar(c, 315, 188, 88, "SECTION B-B", "CORE / VERIFY")
    bb_x, bb_y, bb_s = 330.0, 104.0, 4.0
    bb_w, bb_h = 12.5 * bb_s, 17.1 * bb_s
    rect(c, bb_x, bb_y, 1.4, bb_h, INK, STONE, 0.25)
    rect(c, bb_x + bb_w - 1.4, bb_y, 1.4, bb_h, INK, STONE, 0.25)
    for level_z in (3.4, 6.6, 9.8, 13.0, 16.2):
        yy = bb_y + level_z * bb_s
        line(c, bb_x, yy, bb_x + bb_w, yy, INK, 0.28)
    line(c, bb_x, bb_y + bb_h, bb_x + bb_w, bb_y + bb_h, INK, 0.35)
    # Dashed core envelope is only an orientation marker; no stair, lift or structure is designed.
    core_x0, core_x1 = bb_x + 4.45 * bb_s, bb_x + 7.05 * bb_s
    core_y0, core_y1 = bb_y + 0.25 * bb_s, bb_y + 16.2 * bb_s
    c.saveState()
    c.setStrokeColor(TEAL); c.setLineWidth(0.25 * mm); c.setDash(2 * mm, 1.5 * mm)
    c.rect(core_x0 * mm, core_y0 * mm, (core_x1 - core_x0) * mm, (core_y1 - core_y0) * mm, stroke=1, fill=0)
    c.restoreState()
    c.saveState()
    c.translate(((core_x0 + core_x1) / 2) * mm, ((core_y0 + core_y1) / 2) * mm)
    c.rotate(90); set_font(c, "Helvetica-Bold", 4.0, TEAL_DARK)
    c.drawCentredString(0, 0, "STAIR / LIFT - VERIFY")
    c.restoreState()
    bb_dim_y = bb_y - 5.0
    line(c, bb_x, bb_y - 2, bb_x, bb_dim_y, MUTED, 0.13)
    line(c, bb_x + bb_w, bb_y - 2, bb_x + bb_w, bb_dim_y, MUTED, 0.13)
    line(c, bb_x, bb_dim_y, bb_x + bb_w, bb_dim_y, MUTED, 0.15)
    text(c, bb_x + bb_w / 2, bb_dim_y - 2.3, "12.50 m", 4.8, False, INK, "center")
    bb_dim_x = bb_x + bb_w + 3.0
    line(c, bb_x + bb_w, bb_y, bb_dim_x, bb_y, MUTED, 0.13)
    line(c, bb_x + bb_w, bb_y + bb_h, bb_dim_x, bb_y + bb_h, MUTED, 0.13)
    line(c, bb_dim_x, bb_y, bb_dim_x, bb_y + bb_h, MUTED, 0.13)
    text(c, bb_dim_x + 2.0, bb_y + bb_h / 2, "17.10 m", 4.3, False, MUTED)
    text(c, 315, 92, "Core position schematic; riser, slab and structural design pending.", 4.3, False, MUTED)

    # Drain and design notes.
    text(c, 159, 68, "DRAINAGE ROUTE / DISCHARGE: TBD; NOT DESIGNED", 5.0, False, RED)
    draw_header_bar(c, 157, 55, 246, "DESIGN CHECKS", "not a code-compliance statement")
    check_lines = [
        "- Legacy 2.40 x 2.40 m sketch has no verified code basis; do not treat it as a minimum or accepted solution.",
        "- Source cross-marked 3.60 x 3.40 m rectangle changes position by floor; symbol meaning and sky exposure are unknown.",
        "- First verify lawful external openings; then compare a vertically aligned court and room-layout alternatives.",
        "- No lightwell option is selected; structure, drainage, services, privacy and local code remain hold points.",
    ]
    yy = 48
    for item in check_lines:
        text(c, 160, yy, item, 5.35, False, INK)
        yy -= 5.2
    c.showPage()


def draw_materials_and_details(c):
    sheet_frame(c, "A-601", "Façade materials & typical junctions", "Codes F-01 to F-06 match the proposed elevation callouts; build-ups shown are preliminary design intent.", "Details NTS / 1:5 indicative")
    draw_header_bar(c, 10, 258, 393, "FACADE MATERIAL SCHEDULE", "color codes are concept palette; approve physical samples")
    cols = [10, 27, 89, 142, 195, 254, 331, 403]
    headers = ["CODE", "COMPONENT / LOCATION", "FINISH / COLOR", "NOMINAL THICKNESS", "FIXING / INSTALLATION", "TECHNICAL NOTE", "STATUS"]
    table_top = 248
    c.setFillColor(colors.HexColor("#E6ECEB")); c.rect(10 * mm, (table_top - 8) * mm, 393 * mm, 8 * mm, stroke=0, fill=1)
    for i, h in enumerate(headers):
        text(c, cols[i] + 1, table_top - 5.4, h, 5.4, True, INK)
    y = table_top - 10
    # Concise, print-fit descriptions; the full technical wording is in the CSV schedule.
    pdf_rows = [
        ("F-01", "Upper wall fields", "Warm ivory / stone-look", "10 mm panel, concept", "Ventilated rail; concealed fixings", "Cavity + insulation: fire / climate design", "CONCEPT"),
        ("F-02", "Balcony recesses / reveals", "Warm grey / fine mineral", "15 mm render coat, concept", "Approved reinforced render system", "Substrate + movement joints to verify", "CONCEPT"),
        ("F-03", "Ground plinth / entry", "Graphite / honed stone-look", "20 mm panel, concept", "Mechanical fixings; drained base", "Impact + water absorption for exposure", "CONCEPT"),
        ("F-04", "Fins / screens / trims", "Champagne bronze / satin", "50 x 100 mm profile; verify", "Isolated brackets; allow movement", "Guard loads + corrosion class by code", "CONCEPT"),
        ("F-05", "Windows / glazed feature bay", "Neutral Low-E / bronze frame", "6 / 16 Ar / 6 IGU, preliminary", "Air/water seals + sill/head flashing", "U-value + safety + acoustic calculations", "CONCEPT"),
        ("F-06", "Slab edges / roof parapet", "Warm-grey concrete / bronze cap", "2 mm coping; slab by engineer", "Continuous waterproofing + drip", "Joints + upstand to product system", "CONCEPT"),
    ]
    for idx, values in enumerate(pdf_rows):
        row_h = 11.0
        if idx % 2 == 0:
            c.setFillColor(colors.HexColor("#F5F6F3")); c.rect(10 * mm, (y - 3.5) * mm, 393 * mm, row_h * mm, stroke=0, fill=1)
        for i, value in enumerate(values):
            text(c, cols[i] + 1, y + 2, value, 5.7, i == 0, TEAL_DARK if i == 0 else INK)
        line(c, 10, y - 3.7, 403, y - 3.7, GRID, 0.12)
        y -= row_h
    # Two schematic details underneath.
    draw_header_bar(c, 10, 176, 190, "D-01 | WINDOW / CLADDING SILL", "NTS; verify product system")
    # Wall build-up cross-section
    base_y = 121
    x = 20
    # Existing wall (unknown thickness)
    rect(c, x, base_y, 18, 40, INK, colors.HexColor("#C9C5BD"), 0.35)
    for i in range(10):
        line(c, x + 1, base_y + i * 4, x + 17, base_y + i * 4 + 6, colors.HexColor("#88847C"), 0.10)
    text(c, x + 9, base_y - 5, "EXISTING WALL / VERIFY", 5.2, False, MUTED, "center")
    # insulation layer (not sized)
    rect(c, x + 18, base_y, 15, 40, TEAL, colors.HexColor("#E2E9E5"), 0.25)
    text(c, x + 25.5, base_y - 5, "INSULATION - CALCULATE", 5.1, False, MUTED, "center")
    # Vent cavity and rail
    rect(c, x + 33, base_y, 8, 40, BRONZE, colors.HexColor("#F2EBDD"), 0.25)
    rect(c, x + 42, base_y, 2, 40, BRONZE, colors.HexColor("#D5B98F"), 0.15)
    # panel
    rect(c, x + 45, base_y, 5, 40, TEAL_DARK, colors.HexColor("#DDD4C3"), 0.25)
    text(c, x + 47.5, base_y - 5, "F-01 10 mm", 5.1, False, MUTED, "center")
    # window jamb/sill tray and frame
    rect(c, x + 50, base_y + 13, 21, 22, INK, GLASS, 0.35)
    rect(c, x + 48, base_y + 9, 25, 2, BRONZE, colors.HexColor("#E2D6C1"), 0.25)
    line(c, x + 48, base_y + 9, x + 73, base_y + 5, BRONZE, 0.35)
    line(c, x + 73, base_y + 5, x + 76, base_y + 5, BRONZE, 0.35)
    text(c, x + 66, base_y + 40, "THERMALLY BROKEN FRAME / F-05", 5.0, False, INK)
    text(c, x + 54, base_y + 4, "SILL PAN + DRIP", 5.0, False, INK)
    text(c, 20, 110, "Continuous air/water seal; drained cavity; flashing and end dams to selected manufacturer details.", 5.4, False, MUTED)
    text(c, 20, 104, "Insulation thickness, existing wall and fire stopping are not available in the source and are not assumed.", 5.4, False, RED)

    draw_header_bar(c, 211, 176, 192, "D-02 | BALCONY EDGE / GUARD / PARAPET", "NTS; structural design required")
    # balcony section: wall, floor build-up, slab, guard, water flow
    x0, y0 = 222, 104
    rect(c, x0, y0, 15, 42, INK, colors.HexColor("#D7D2C8"), 0.35)
    # slab projection
    rect(c, x0 + 15, y0 + 10, 95, 9, INK, colors.HexColor("#B9B7B0"), 0.35)
    # waterproofing layer and sloped screed, diagrammatic
    line(c, x0 + 15, y0 + 20, x0 + 108, y0 + 16, TEAL, 0.65)
    line(c, x0 + 15, y0 + 22, x0 + 108, y0 + 18, BRONZE, 0.28)
    # guard and glass panel
    line(c, x0 + 105, y0 + 19, x0 + 105, y0 + 58, BRONZE, 0.65)
    line(c, x0 + 105, y0 + 58, x0 + 105, y0 + 67, BRONZE, 0.65)
    rect(c, x0 + 106, y0 + 20, 2, 38, TEAL, colors.Color(0.69, 0.81, 0.83, alpha=0.5), 0.25)
    line(c, x0 + 105, y0 + 67, x0 + 122, y0 + 67, BRONZE, 0.65)
    # drip edge / downpipe symbol
    line(c, x0 + 108, y0 + 15, x0 + 114, y0 + 11, BRONZE, 0.45)
    line(c, x0 + 114, y0 + 11, x0 + 114, y0 + 4, BRONZE, 0.45)
    text(c, x0 + 16, y0 + 29, "WATERPROOFING TURN-UP", 5.0, False, INK)
    text(c, x0 + 58, y0 + 5, "SLOPE / DRAIN TO APPROVED OUTLET", 5.0, False, INK)
    text(c, x0 + 109, y0 + 59, "F-04 GUARD", 5.0, False, INK)
    text(c, x0 + 109, y0 + 52, "HEIGHT + LOAD TO LOCAL CODE", 4.8, False, RED)
    text(c, x0, 100, "Thermal-bridge detail, slab edge, anchors and guard load by structural engineer.", 5.1, False, MUTED)
    text(c, x0, 94, "Waterproofing system / upstand dimension to be set by selected product and site exposure.", 5.1, False, MUTED)

    draw_header_bar(c, 10, 82, 393, "TYPICAL PERFORMANCE / COORDINATION NOTES", "material codes match A-101")
    notes = [
        "1. F-01 / F-02 / F-03 are an architectural palette only; confirm fire classification, support, movement joints and façade access.",
        "2. F-05 glazing must be selected after orientation, energy, acoustic, safety and privacy requirements are confirmed.",
        "3. F-06 parapet coping and balcony edge must maintain continuous waterproofing, drainage, drip edges and thermal continuity.",
        "4. No structural thickness, reinforcement, anchor pull-out capacity or foundation dimensions are implied by these sketches.",
    ]
    yy = 79
    for item in notes:
        text(c, 14, yy, item, 5.8, False, INK)
        yy -= 8
    c.showPage()


def draw_finish_schedule(c, rooms: list[dict]):
    sheet_frame(c, "A-602", "Interior finish schedule", "58 source room rows re-coded for coordination; finish codes are not yet placed on the architectural plans.", "NTS")
    draw_header_bar(c, 10, 258, 393, "ROOM-BY-ROOM MATRIX", "source schedule: floor, wall and ceiling columns")
    left_x, right_x = 11, 210
    table_top = 246
    col_widths = [10, 30, 38, 25, 28, 30, 32]
    headers = ["NO", "ROOM CODE", "ROOM", "LEVEL", "FLOOR", "WALL", "CEILING"]
    # Use two equal blocks (29 rooms each) for print legibility.
    for block_index, start in enumerate((0, 29)):
        x0 = left_x if block_index == 0 else right_x
        y = table_top
        c.setFillColor(colors.HexColor("#E6ECEB"))
        c.rect(x0 * mm, (y - 7) * mm, 193 * mm, 7 * mm, stroke=0, fill=1)
        xx = x0
        for col, label in zip(col_widths, headers):
            text(c, xx + 0.7, y - 4.8, label, 5.5, True, INK)
            xx += col
        y -= 8
        for idx, record in enumerate(rooms[start:start + 29]):
            if idx % 2 == 0:
                c.setFillColor(colors.HexColor("#F5F6F3")); c.rect(x0 * mm, (y - 1.0) * mm, 193 * mm, 5.7 * mm, stroke=0, fill=1)
            raw_level = record["level"]
            if "BASEMENT" in raw_level:
                level = "B1"
            elif "GROUND" in raw_level:
                level = "G"
            else:
                level = raw_level.replace("LEVEL ", "L")
            values = [record["no"], record["room_code"], record["room"], level,
                      record["floor_code"], record["wall_code"], record["ceiling_code"]]
            xx = x0
            for col, val in zip(col_widths, values):
                short = val
                if len(short) > 11:
                    short = short[:10] + "…"
                text(c, xx + 0.7, y + 1.0, short, 5.5, False, INK)
                xx += col
            line(c, x0, y - 1.1, x0 + 193, y - 1.1, GRID, 0.10)
            y -= 5.8
    # Code key along bottom.
    draw_header_bar(c, 10, 67, 393, "MATERIAL CODE KEY", "source content retained; colors/thicknesses are not fully stated in source")
    keys = [
        "FLOORS  IF-01 Oak 12 mm  |  IF-02 Porcelain 800x800  |  IF-03 Anti-slip ceramic 300x300  |  IF-04 Porcelain 600x600  |  IF-05 Sealed concrete",
        "WALLS   IW-01 Gypsum + paint  |  IW-02 Painted exposed concrete  |  IW-03 Paint + timber  |  IW-04 Tile to 2.40 m + mosaic  |  IW-05 Tile 300x450 to 2.40 m",
        "CEILINGS  IC-01 Painted exposed concrete  |  IC-02 Exposed concrete  |  IC-03 Gypsum/plaster paint  |  IC-04 MR gypsum board paint",
        "Color selections, most product thicknesses, ceiling heights and floor transitions were not present in the source PDF; coordinate before final issue.",
    ]
    y = 55
    for i, item in enumerate(keys):
        text(c, 13, y, item, 5.8 if i < 3 else 5.5, i == 3, RED if i == 3 else INK)
        y -= 7
    c.showPage()


def draw_openings_and_status(c):
    sheet_frame(c, "G-002", "Opening schedule, QA & next inputs", "Source plan widths measured from CAD geometry; heights, products and room-by-room tags remain unresolved.", "NTS")
    draw_header_bar(c, 10, 258, 194, "OPENING / SYMBOL AUDIT SCHEDULE", "widths in plan only")
    rows = [
        ("D-01", "Internal hinged", "900", "TBD", "Plan swing; finish / frame TBD"),
        ("D-02", "Wide internal / service", "1000", "TBD", "Plan swing; use TBD until room check"),
        ("D-03", "Main entrance", "1200*", "TBD", "1.20 m dimension shown in source elevation"),
        ("D-04", "Compact wet-area", "850", "TBD", "Plan swing; room assignment TBD"),
        ("W-01", "Window group", "1800", "TBD", "Plan width measured; operation / sill / head TBD"),
        ("W-02", "Window group", "1600", "TBD", "Plan width measured; operation / sill / head TBD"),
        ("W-03", "Window group", "2200", "TBD", "Plan width measured; operation / sill / head TBD"),
        ("W-04", "Large glazed opening", "3000", "TBD", "Plan width measured; verify facade correspondence"),
        ("X-01", "Cross-marked plan element; type TBD", "3600 bbox", "3400 bbox", "On 06_WINDOWS layer; not confirmed as an opening"),
    ]
    colx = [11, 27, 59, 80, 96]
    headers = ["TYPE", "DESCRIPTION", "PLAN WIDTH mm", "HEIGHT", "SOURCE / STATUS"]
    y = 247
    c.setFillColor(colors.HexColor("#E6ECEB")); c.rect(10 * mm, (y - 8) * mm, 194 * mm, 8 * mm, stroke=0, fill=1)
    for x, h in zip(colx, headers): text(c, x, y - 5.5, h, 5.0, True, INK)
    y -= 11
    for i, row in enumerate(rows):
        if i % 2 == 0:
            c.setFillColor(colors.HexColor("#F5F6F3")); c.rect(10 * mm, (y - 2.0) * mm, 194 * mm, 8.3 * mm, stroke=0, fill=1)
        for j, (x, val) in enumerate(zip(colx, row)):
            text(c, x, y + 1.0, val[:41], 4.9, j == 0, TEAL_DARK if j == 0 else INK)
        line(c, 10, y - 2, 204, y - 2, GRID, 0.10)
        y -= 9.0
    text(c, 11, 151, "* Entrance width is shown in the existing elevation. All door heights, frame materials, glazing, opening direction and hardware require confirmation.", 5.1, False, MUTED)
    text(c, 11, 145, "Window sizes above are plan opening widths, not a fabrication schedule. X-01 is a bounding box only; its meaning is unverified.", 5.1, False, RED)

    draw_header_bar(c, 211, 258, 192, "QUALITY-CONTROL / STATUS", "at this issue")
    status = [
        ("Source DWGs", "PASS", "Parsed and preserved as converted DXF baseline"),
        ("Levels / footprint", "PASS", "Dimension strings retained in source; used in concept set"),
        ("Facade concept", "REVIEW", "2D concept and GLB share one design basis"),
        ("Lightwell", "HOLD", "Legacy 2.40 x 2.40 m sketch is unverified and not selected"),
        ("Interior finishes", "PARTIAL", "58 source rows mapped; room codes not yet placed on plans"),
        ("Ceilings / services", "HOLD", "MEP, lighting and ceiling heights not supplied"),
        ("Structure / foundation", "HOLD", "Engineer and geotechnical data required"),
        ("Native AutoCAD 2026 DWG", "HOLD", "Required DWG not produced; DXF is not a substitute"),
        ("Photorealistic render", "HOLD", "Current views are geometry-matched concept illustrations"),
    ]
    y = 245
    for i, (item, state, note) in enumerate(status):
        fill = colors.HexColor("#E8F0EC") if state == "PASS" else colors.HexColor("#F8ECE7") if state in ("HOLD", "REVIEW") else colors.HexColor("#F3F0E6")
        c.setFillColor(fill); c.roundRect(212 * mm, (y - 5.3) * mm, 190 * mm, 13 * mm, 1 * mm, stroke=0, fill=1)
        text(c, 215, y + 3.0, item, 5.4, True, INK)
        text(c, 398, y + 3.0, state, 5.2, True, RED if state in ("HOLD", "REVIEW") else TEAL_DARK, "right")
        text(c, 215, y - 1.7, note, 4.9, False, MUTED)
        y -= 15
    draw_header_bar(c, 10, 110, 393, "REQUIRED TO COMPLETE TECHNICAL PHASE 2", "please provide / confirm")
    rfis = [
        "01  Confirm city/jurisdiction, adopted code, north/street/rear boundaries, neighbor context, and the exact 60%+2 rule.",
        "02  Identify the 3.60 x 3.40 m crossed symbol and the two rear 1.80 m marks; confirm open-to-sky status and rooms served.",
        "03  Mark caretaker habitable rooms/doors/windows; send survey/site plan, legal boundaries, north arrow, levels and adjacent heights.",
        "04  Clarify ramp limit 0.60 m (total drop, per segment, or break-level difference); provide road/B1 levels and ramp geometry.",
        "05  Provide approved floor levels/max height, structural + geotechnical set, coordinated MEP/fire/lighting, and window criteria.",
    ]
    yy = 96
    for rfi in rfis:
        text(c, 13, yy, rfi, 5.8, False, INK)
        yy -= 9
    c.setFillColor(colors.HexColor("#FFF1E6")); c.roundRect(10 * mm, 43 * mm, 393 * mm, 14 * mm, 1.5 * mm, stroke=0, fill=1)
    text(c, 14, 51, "SAFETY / PROFESSIONAL LIMIT", 6.0, True, RED)
    text(c, 14, 46, "This progress package is not a permit set or construction issue. Foundation, reinforcement, code compliance and MEP coordination require the responsible licensed design team.", 5.6, False, INK)
    c.showPage()


def make_pdf(rooms: list[dict], output: Path) -> None:
    c = canvas.Canvas(str(output), pagesize=(PAGE_W, PAGE_H), pageCompression=1)
    c.setTitle("Phase 2 Architectural Design Development - Progress Set")
    c.setAuthor("Arena Agent Mode")
    draw_source_audit(c)
    draw_facade_sheet(c)
    draw_lightwell_sheet(c)
    draw_materials_and_details(c)
    draw_finish_schedule(c, rooms)
    draw_openings_and_status(c)
    c.save()


def add_box(scene: trimesh.Scene, boxes: list[dict], name: str, bounds: tuple[float, float, float, float, float, float], color: tuple[int, int, int, int], metallic: float = 0.0, roughness: float = 0.65):
    x0, y0, z0, x1, y1, z1 = bounds
    if min(x1 - x0, y1 - y0, z1 - z0) <= 0:
        return
    mesh = trimesh.creation.box(extents=[x1 - x0, y1 - y0, z1 - z0])
    mesh.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    rgba = [v / 255.0 for v in color]
    material = trimesh.visual.material.PBRMaterial(name=name.replace(" ", "_"), baseColorFactor=rgba,
                                                    metallicFactor=metallic, roughnessFactor=roughness,
                                                    alphaMode="BLEND" if color[3] < 255 else "OPAQUE")
    mesh.visual = trimesh.visual.TextureVisuals(material=material)
    scene.add_geometry(mesh, geom_name=name, node_name=name)
    boxes.append({"name": name, "bounds": bounds, "color": color, "metallic": metallic, "roughness": roughness})


def facade_boxes() -> tuple[trimesh.Scene, list[dict]]:
    scene = trimesh.Scene()
    boxes: list[dict] = []
    colors_map = {
        "wall": (218, 210, 196, 255), "recess": (157, 156, 148, 255), "plinth": (61, 67, 71, 255),
        "bronze": (140, 112, 81, 255), "glass": (126, 169, 181, 170), "slab": (177, 172, 161, 255),
        "ground": (197, 195, 187, 255), "roof": (65, 70, 74, 255), "court": (90, 113, 111, 255),
    }

    def box(name, bounds, mat, metallic=0.0, roughness=0.6):
        add_box(scene, boxes, name, bounds, colors_map[mat], metallic, roughness)

    # Concept footprint in plan: x = 12.5 m width; y = 30 m length; y=0 is an assumed front.
    # The legacy L-01 massing is a hypothetical open void only; not a selected or verified design.
    cx0, cx1, cy0, cy1 = LW["x0"] - 20.0, LW["x1"] - 20.0, LW["y0"], LW["y1"]

    def slab(z):
        t = 0.18
        for bounds in ((0, 0, 12.5, 30.0),):
            x0, y0, x1, y1 = bounds
        # Four rectangles around the lightwell keep the vertical void open.
        box(f"Floor slab {z:.2f} west", (0, 0, z - t / 2, cx0, 30, z + t / 2), "slab")
        box(f"Floor slab {z:.2f} east", (cx1, 0, z - t / 2, 12.5, 30, z + t / 2), "slab")
        box(f"Floor slab {z:.2f} south", (cx0, 0, z - t / 2, cx1, cy0, z + t / 2), "slab")
        box(f"Floor slab {z:.2f} north", (cx0, cy1, z - t / 2, cx1, 30, z + t / 2), "slab")

    for z in (0.0, 3.4, 6.6, 9.8, 13.0, 16.2):
        slab(z)

    # Helper: panelize a front wall story around rectangular openings.
    def front_wall_story(z0, z1, openings, mat="wall"):
        xs = sorted(set([0.0, 12.5] + [v for op in openings for v in (op[0], op[2])]))
        zs = sorted(set([z0, z1] + [v for op in openings for v in (op[1], op[3]) if z0 < v < z1]))
        for xa, xb in zip(xs[:-1], xs[1:]):
            for za, zb in zip(zs[:-1], zs[1:]):
                mx, mz = (xa + xb) / 2, (za + zb) / 2
                if any(ox0 <= mx <= ox1 and oz0 <= mz <= oz1 for ox0, oz0, ox1, oz1 in openings):
                    continue
                if xb - xa > 0.01 and zb - za > 0.01:
                    box(f"Front wall {z0:.1f}-{z1:.1f}", (xa, -0.20, za, xb, 0.0, zb), mat)

    ground_openings = [(0.70, 0.45, 4.70, 2.70), (5.30, 1.05, 7.10, 2.35), (8.30, 0.10, 9.50, 2.35)]
    front_wall_story(0.0, 3.4, ground_openings, "recess")
    for low, high in zip(STORY_LEVELS[1:-1], STORY_LEVELS[2:]):
        openings = [(0.78, low + 0.55, 3.68, low + 2.55),
                    (4.65, low + 0.92, 7.95, low + 2.35),
                    (9.20, low + 0.98, 10.95, low + 2.65)]
        front_wall_story(low, high, openings, "wall")
        # F-02 balcony back panel behind the glazed doors.
        box(f"Balcony recess F-02 {low}", (0.55, -0.22, low + 0.40, 3.90, -0.20, low + 2.58), "recess")
        # Balcony slab projection and glass guard.
        box(f"Balcony slab {low}", (0.40, -1.35, low + 0.18, 4.05, 0.02, low + 0.36), "slab")
        box(f"Balcony glass {low}", (0.55, -1.31, low + 0.38, 3.90, -1.27, low + 1.20), "glass", 0.05, 0.18)
        box(f"Balcony handrail {low}", (0.48, -1.34, low + 1.17, 3.98, -1.24, low + 1.23), "bronze", 0.72, 0.28)
        for fx in (0.55, 1.05, 1.55, 2.05, 2.55, 3.05, 3.55, 3.90):
            box(f"Balcony post {low}", (fx, -1.35, low + 0.32, fx + 0.045, -1.27, low + 1.22), "bronze", 0.70, 0.3)
        # Window frame divisions and shade edge.
        box(f"Center mullion {low}", (6.27, -0.24, low + 0.92, 6.33, -0.20, low + 2.35), "bronze", 0.72, 0.28)
        box(f"Center shade {low}", (4.42, -0.50, low + 2.40, 8.10, -0.18, low + 2.49), "bronze", 0.72, 0.28)
        box(f"Right window mullion vertical {low}", (10.045, -0.24, low + 0.98, 10.105, -0.20, low + 2.65), "bronze", 0.72, 0.3)
        box(f"Right window mullion horizontal {low}", (9.20, -0.24, low + 1.78, 10.95, -0.20, low + 1.84), "bronze", 0.72, 0.3)

    # Glazing behind wall openings.
    def glass_panel(name, x0, x1, z0, z1):
        box(name, (x0, -0.13, z0, x1, -0.095, z1), "glass", 0.05, 0.16)
    glass_panel("Ground glazing", 5.30, 7.10, 1.05, 2.35)
    for low in (3.4, 6.6, 9.8, 13.0):
        glass_panel(f"Balcony slider {low}", 0.78, 3.68, low + 0.55, low + 2.55)
        glass_panel(f"Central window {low}", 4.65, 7.95, low + 0.92, low + 2.35)
        glass_panel(f"Right window {low}", 9.20, 10.95, low + 0.98, low + 2.65)

    # Exterior walls on long side (right) with a central 3.40 m glazed feature bay.
    def side_wall_story(z0, z1):
        openings = [(13.3, 0.35, 16.7, 16.2)]
        ys = sorted(set([0.0, 30.0] + [v for op in openings for v in (op[0], op[2])]))
        zs = sorted(set([z0, z1] + [v for op in openings for v in (op[1], op[3]) if z0 < v < z1]))
        for ya, yb in zip(ys[:-1], ys[1:]):
            for za, zb in zip(zs[:-1], zs[1:]):
                my, mz = (ya + yb) / 2, (za + zb) / 2
                if any(oy0 <= my <= oy1 and oz0 <= mz <= oz1 for oy0, oz0, oy1, oz1 in openings):
                    continue
                box(f"Side wall {z0:.1f}-{z1:.1f}", (12.3, ya, za, 12.5, yb, zb), "wall")
    for low, high in zip(STORY_LEVELS[:-1], STORY_LEVELS[1:]):
        side_wall_story(low, high)
    # Side glazed bay panes and bronze mullions.
    for z0, z1 in zip(STORY_LEVELS[:-1], STORY_LEVELS[1:]):
        a, b = max(z0, 0.35), min(z1, 16.2)
        if b > a:
            box(f"Side glazing {z0:.1f}", (12.18, 13.3, a, 12.24, 16.7, b), "glass", 0.06, 0.18)
    for yy in (13.3, 14.15, 15.0, 15.85, 16.7):
        box(f"Side fin {yy}", (12.08, yy - 0.04, 0.35, 12.28, yy + 0.04, 16.2), "bronze", 0.72, 0.28)

    # Opposite side wall and rear wall remain simple massing, with the proposed lightwell lining.
    box("Left long wall mass", (-0.20, 0.0, 0.0, 0.0, 30.0, 16.2), "wall")
    # Rear wall with two plan windows; heights are schematic, not source dimensions.
    box("Rear wall left field", (0.0, 29.8, 0.0, 12.5, 30.0, 16.2), "wall")
    # L-01 shaft interior liner visible from a rear view; no slab across the void.
    box("Lightwell inner west wall", (cx0, cy0, 0.0, cx0 + 0.18, cy1, 16.2), "court")
    box("Lightwell inner east wall", (cx1 - 0.18, cy0, 0.0, cx1, cy1, 16.2), "court")
    box("Lightwell inner rear wall", (cx0, cy1 - 0.18, 0.0, cx1, cy1, 16.2), "court")

    # Front ground-level canopy and roof/parapet edges.
    box("Entry canopy", (0.35, -0.85, 3.12, 5.10, -0.12, 3.35), "roof", 0.4, 0.4)
    box("Front parapet cap", (0.0, -0.18, 16.2, 12.5, 0.15, 16.35), "bronze", 0.7, 0.3)
    box("Side parapet cap", (12.3, 0.0, 16.2, 12.65, 30.0, 16.35), "bronze", 0.7, 0.3)
    # Ground plane for rendering and reference context; not part of the building geometry package.
    box("Render ground context", (-15.0, -18.0, -0.12, 28.0, 44.0, 0.0), "ground")
    return scene, boxes


def export_model(scene: trimesh.Scene, boxes: list[dict]) -> None:
    glb_path = MODEL / "facade_concept.glb"
    obj_path = MODEL / "facade_concept.obj"
    glb_path.write_bytes(scene.export(file_type="glb"))
    # A compact Wavefront OBJ with one material per concept component.
    mats = {
        "wall": (218, 210, 196), "recess": (157, 156, 148), "plinth": (61, 67, 71),
        "bronze": (140, 112, 81), "glass": (126, 169, 181), "slab": (177, 172, 161),
        "ground": (197, 195, 187), "roof": (65, 70, 74), "court": (90, 113, 111),
    }
    # Material mapping inferred from box name; consistent with GLB. Faces are cuboids.
    def mat_key(name):
        l = name.lower()
        if "glass" in l or "glazing" in l or "window" in l or "mullion" in l:
            return "glass" if "glass" in l or "glazing" in l else "bronze"
        if "bronze" in l or "fin" in l or "handrail" in l or "post" in l or "cap" in l or "shade" in l:
            return "bronze"
        if "recess" in l:
            return "recess"
        if "plinth" in l:
            return "plinth"
        if "slab" in l or "canopy" in l:
            return "slab"
        if "roof" in l:
            return "roof"
        if "court" in l or "lightwell" in l:
            return "court"
        if "ground context" in l:
            return "ground"
        return "wall"
    with (MODEL / "facade_concept.mtl").open("w", encoding="utf-8") as f:
        for index, (name, rgb) in enumerate(mats.items()):
            alpha = 0.85 if name == "glass" else 1.0
            f.write(f"newmtl {name}\nKd {rgb[0]/255:.4f} {rgb[1]/255:.4f} {rgb[2]/255:.4f}\nKs 0.15 0.15 0.15\nNs 70\nd {alpha:.2f}\n")
            if index < len(mats) - 1:
                f.write("\n")
    obj_lines = ["# Editable concept massing; units metres; matches A-101 concept elevations.", "mtllib facade_concept.mtl"]
    vertex_idx = 1
    face_templates = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    current_mat = None
    for item in boxes:
        x0, y0, z0, x1, y1, z1 = item["bounds"]
        verts = [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
        material = mat_key(item["name"])
        if material != current_mat:
            obj_lines.append(f"usemtl {material}"); current_mat = material
        obj_lines.append(f"o {item['name'].replace(' ', '_')}")
        for vx, vy, vz in verts:
            obj_lines.append(f"v {vx:.5f} {vy:.5f} {vz:.5f}")
        for face in face_templates:
            obj_lines.append("f " + " ".join(str(vertex_idx + i) for i in face))
        vertex_idx += 8
    obj_path.write_text("\n".join(obj_lines) + "\n", encoding="utf-8")
    # Verify the GLB parses and has geometry.
    loaded = trimesh.load(glb_path, force="scene")
    if not isinstance(loaded, trimesh.Scene) or len(loaded.geometry) < 20:
        raise RuntimeError("GLB validation failed: expected a multi-part editable facade scene")
    loaded_obj = trimesh.load(obj_path, force="scene")
    if not isinstance(loaded_obj, trimesh.Scene) or len(loaded_obj.geometry) < 1:
        raise RuntimeError("OBJ validation failed: no editable mesh geometry found")
    (MODEL / "MODEL_VALIDATION.txt").write_text(
        f"GLB reopened with trimesh. Geometry objects: {len(loaded.geometry)}\n"
        f"OBJ reopened with trimesh. Material-group geometry objects: {len(loaded_obj.geometry)}\n"
        f"GLB scene bounds (m): {loaded.bounds.tolist()}\n"
        f"OBJ scene bounds (m): {loaded_obj.bounds.tolist()}\n"
        "OBJ/MTL and GLB are concept massing outputs; not a structural/BIM model.\n",
        encoding="utf-8")


def _font(size: int, bold=False):
    candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                  "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def render_boxes(boxes: list[dict], output: Path, camera: tuple[float,float,float], target: tuple[float,float,float], label: str, size=(2200, 1500)) -> None:
    W, H = size
    # Soft sky / paper gradient.
    top = np.array([215, 229, 233], dtype=np.float32)
    bottom = np.array([250, 247, 239], dtype=np.float32)
    mix = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    arr = (top[None, None, :] * (1 - mix) + bottom[None, None, :] * mix)
    arr = np.repeat(arr, W, axis=1).astype(np.uint8)
    image = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    target_v = np.array(target, dtype=float)
    cam_v = np.array(camera, dtype=float)
    view = cam_v - target_v
    view /= np.linalg.norm(view)
    world_up = np.array([0.0, 0.0, 1.0])
    right = np.cross(world_up, view); right /= np.linalg.norm(right)
    up_screen = np.cross(view, right); up_screen /= np.linalg.norm(up_screen)

    faces = []
    face_defs = [((0,3,7,4), (-1,0,0)), ((1,5,6,2), (1,0,0)),
                 ((0,4,5,1), (0,-1,0)), ((3,2,6,7), (0,1,0)),
                 ((0,1,2,3), (0,0,-1)), ((4,7,6,5), (0,0,1))]
    all_projected = []
    for item in boxes:
        x0,y0,z0,x1,y1,z1 = item["bounds"]
        if item["name"] == "Render ground context":
            continue
        verts = [np.array(p, dtype=float) for p in ((x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),
                                                     (x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1))]
        base = item["color"][:3]
        for ids, normal_tuple in face_defs:
            normal = np.array(normal_tuple, dtype=float)
            if float(np.dot(normal, view)) <= 0.02:
                continue
            pts3 = [verts[i] for i in ids]
            depth = float(np.mean([np.dot(p - target_v, view) for p in pts3]))
            projected = [(float(np.dot(p - target_v, right)), float(np.dot(p - target_v, up_screen))) for p in pts3]
            all_projected.extend(projected)
            sun = np.array([-0.45, -0.6, 0.8], dtype=float); sun /= np.linalg.norm(sun)
            shade = 0.58 + 0.42 * max(0.0, float(np.dot(normal, sun)))
            rgb = tuple(max(0, min(255, int(ch * shade))) for ch in base)
            alpha = item["color"][3]
            faces.append((depth, projected, (*rgb, alpha), item["name"], normal))
    if not all_projected:
        return
    us = [p[0] for p in all_projected]; vs = [p[1] for p in all_projected]
    min_u, max_u = min(us), max(us); min_v, max_v = min(vs), max(vs)
    margin_x, margin_y = 170, 155
    scale = min((W - 2 * margin_x) / max(0.1, max_u - min_u), (H - 2 * margin_y) / max(0.1, max_v - min_v))
    cx, cy = W / 2, H / 2
    u_mid, v_mid = (min_u + max_u) / 2, (min_v + max_v) / 2
    def px(p): return (int(cx + (p[0] - u_mid) * scale), int(cy - (p[1] - v_mid) * scale))

    # Ground shadow and context plane.
    footprint = [np.array(p, dtype=float) for p in ((0,0,0),(12.5,0,0),(12.5,30,0),(0,30,0))]
    shadow_offset = np.array([6.0, 3.5, 0.0])
    shadow = [px((float(np.dot(p - target_v, right)), float(np.dot(p - target_v, up_screen)))) for p in footprint + [p + shadow_offset for p in reversed(footprint)]]
    draw.polygon(shadow, fill=(75, 83, 88, 45))
    # A soft ground plane line to anchor the building.
    ground_line = [px((float(np.dot(np.array(p)-target_v, right)), float(np.dot(np.array(p)-target_v, up_screen)))) for p in ((-10,-5,0),(25,-5,0),(25,40,0),(-10,40,0))]
    draw.polygon(ground_line, fill=(204, 201, 191, 90))
    # Painter's algorithm: far faces first, near faces last.
    for depth, poly, fill, obj_name, normal in sorted(faces, key=lambda x: x[0]):
        pts = [px(p) for p in poly]
        draw.polygon(pts, fill=fill, outline=(45, 52, 55, 170))
        if "glass" in obj_name.lower() or "glazing" in obj_name.lower():
            # soft reflected sky streaks, all confined visually to the pane.
            if len(pts) >= 4:
                draw.line([pts[0], pts[2]], fill=(235, 248, 248, 90), width=4)
        if "balcony glass" in obj_name.lower():
            draw.line(pts[:2], fill=(255,255,255,110), width=2)
    # A few simplified landscape trees on the ground plane, outside the 3D geometry.
    for px_world, py_world, radius in ((-2.7, 3.5, 44), (15.0, 8.0, 55), (15.5, 26.0, 48)):
        p = np.array((px_world, py_world, 5.8))
        uv = (float(np.dot(p - target_v, right)), float(np.dot(p - target_v, up_screen)))
        tx, ty = px(uv)
        draw.ellipse((tx-radius, ty-radius, tx+radius, ty+radius), fill=(93, 123, 103, 170), outline=(70, 96, 80, 200), width=2)
        p0 = np.array((px_world, py_world, 0)); p1 = np.array((px_world, py_world, 2.6))
        uv0=(float(np.dot(p0-target_v,right)),float(np.dot(p0-target_v,up_screen)))
        uv1=(float(np.dot(p1-target_v,right)),float(np.dot(p1-target_v,up_screen)))
        draw.line([px(uv0),px(uv1)], fill=(91, 75, 58, 220), width=8)
    # Project label and scale/disclaimer.
    draw.rounded_rectangle((55, H-116, W-55, H-48), radius=18, fill=(255,255,255,210), outline=(40,55,60,100), width=2)
    draw.text((78, H-103), label, font=_font(25, True), fill=(30,42,50,255))
    draw.text((W-760, H-96), "CONCEPT MASSING | NOT PHOTOREALISTIC | GEOMETRY MATCHES GLB + DXF", font=_font(17, False), fill=(70,83,88,255))
    image.save(output, quality=95)


def make_renders(boxes: list[dict]) -> None:
    render_boxes(boxes, RENDERS / "01_front_three_quarter.png", (27, -37, 24), (6.25, 15.0, 8.0), "FAÇADE CONCEPT — FRONT / THREE-QUARTER")
    render_boxes(boxes, RENDERS / "02_entry_eye_level.png", (18, -42, 11.0), (6.25, 10.0, 7.0), "FAÇADE CONCEPT — EYE-LEVEL ENTRY VIEW")
    render_boxes(boxes, RENDERS / "03_rear_lightwell.png", (25, 42, 23), (6.2, 16.0, 8.0), "LEGACY L-01 STUDY — UNVERIFIED / NOT SELECTED")


def write_package_readme(rooms: list[dict]) -> None:
    readme = f"""# Phase 2 architectural design development — progress issue\n\n**Issue:** 2026-12-18 · Revision 00 · Status: concept / review only, not for construction.\n\n## What was inspected\n\nThe uploaded RAR was extracted and all nine items were inventoried. The two DWGs identify as AC1032 (AutoCAD 2018+ family). The converted plan and elevation DXFs contain 12,014 and 2,297 model-space entities; converter database counts also include 29 and 2 ATTRIB records, respectively. Plan units are metres; the facade DWG declares $INSUNITS=4 (millimetres) although its dimension strings read in metres, so verify scale before cross-file use. Source callouts show a 12.50 x 30.00 m footprint and a long-axis grid chain of 5.75+6+6+6+5.75=29.50 m; reconcile this against survey before fixing dimensions. Existing elevation levels are +0.00, +3.40, +6.60, +9.80, +13.00, +16.20 (roof slab) and +17.10 (parapet top). The finish schedule contains {len(rooms)} room rows.\n\n## Deliverables in this issue\n\n- `Phase2_Progress_Set.pdf` — six A3 sheets: source audit, concept elevations, archived/unverified L-01 sketch with schematic A-A/B-B sections, facade materials/details, 58-room finish matrix, opening schedule and QC/RFI status. The L-01 sketch is explicitly not selected and not code-checked.\n- `Lightwell_Audit_RFI_FA.md` — Persian source-plan audit, comparison of daylight/ventilation strategies and the blocking information request; no compliance claim or plan revision.\n- `cad/Existing_Plans_Converted.dxf` and `cad/Existing_Facades_Converted.dxf` — editable DXF conversions of the supplied DWGs; originals remain untouched inside the source archive.\n- `cad/P2_Lightwell_Overlay.dxf` — original plan linework plus a separate `P2-*` redline layer; the existing plan geometry is not erased or silently altered.\n- `cad/P2_Facade_Concept.dxf` — new, editable metre-based concept elevations/material key.\n- `model/facade_concept.glb`, `.obj`, `.mtl` — concept massing/model. `MODEL_VALIDATION.txt` records successful GLB and OBJ reopen checks.\n- `renders/*.png` — illustrated renders from the same geometry. These are concept illustrations, not photorealistic final renders.\n- `schedules/*.csv` — facade palette, source room-finish matrix, opening schedule progress and deliverable status.\n\n## Important limitations / open coordination\n\nThe RAR includes no structural model/calculations, foundation design, geotechnical report, coordinated MEP/lighting plans, ceiling heights, site north/orientation, applicable jurisdiction, or complete door/window schedule. Ground-floor rooms are not tagged. The 3.60 x 3.40 m crossed rectangle changes position between floors and its meaning/open-to-sky status is unknown. The earlier L-01 2.40 x 2.40 m sketch is retained only as an archived study; it is **not selected, not code-checked, and must not be used as a legal minimum or approved slab opening**. Section B-B is schematic; the stair/elevator and foundation are not construction details. Door/window widths are measured from plan geometry where identifiable; heights, products and handing remain TBD. Finish codes are not yet placed room-by-room because room-tag coordination is missing.\n\nNative AutoCAD 2026 DWG, a permit/construction set, and SKP were not generated. Editable DXF is not a substitute for the user's required native DWG. Do not submit these sheets as permit/construction documents. Read `Lightwell_Audit_RFI_FA.md` before relying on the historic L-01 overlay; see `schedules/deliverable_status.csv` for item status.\n\n## Rebuild\n\nInstall Python packages `ezdxf`, `PyMuPDF`, `reportlab`, `trimesh`, `numpy`, and `Pillow`; extract the supplied RAR to `./extracted/` and convert the two DWGs to DXF. Then run `python3 tools/build_phase2_progress.py`.\n"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")


def main():
    require_sources()
    # Preserve baseline DXFs before making any project overlays.
    base_plan_path = CAD / "Existing_Plans_Converted.dxf"
    base_facade_path = CAD / "Existing_Facades_Converted.dxf"
    shutil.copy2(PLAN_DXF, base_plan_path)
    shutil.copy2(FACADE_DXF, base_facade_path)
    # Remove malformed non-geometric DXF dictionary/group entries from the editable facade copy.
    applied_repairs = {}
    for baseline in (base_plan_path, base_facade_path):
        baseline_doc = ezdxf.readfile(baseline)
        baseline_audit = baseline_doc.audit()
        if baseline_audit.fixes:
            applied_repairs[baseline.name] = len(baseline_audit.fixes)
            baseline_doc.saveas(baseline)

    rooms = extract_finish_schedule()
    write_schedules(rooms)

    # Editable plan redline: all new entities are on P2-prefixed layers.
    plan_doc = ezdxf.readfile(PLAN_DXF)
    add_lw_proposal(plan_doc, CAD / "P2_Lightwell_Overlay.dxf")

    # New concept elevations and schematic build-up in a clean metre-based DXF.
    create_facade_concept_dxf(CAD / "P2_Facade_Concept.dxf")

    # Build matching GLB/OBJ geometry and illustrated views.
    scene, boxes = facade_boxes()
    export_model(scene, boxes)
    make_renders(boxes)

    # Six-sheet A3 progress PDF.
    make_pdf(rooms, OUT / "Phase2_Progress_Set.pdf")
    write_package_readme(rooms)

    # Validate file readability, drawing audits, page layout, schedules and model exports.
    validation = {
        "source_dwgs": {}, "dxf": {}, "pdf": {}, "schedules": {}, "models": {}, "renders": {},
        "lightwell_review": {
            "status": "HOLD - no option selected or code-checked",
            "source_cross_mark_bbox_m": [3.60, 3.40],
            "legacy_overlay_clear_size_m": [2.40, 2.40],
            "symbol_meaning_open_to_sky_and_vertical_alignment_confirmed": False,
            "plan_geometry_modified": False,
        },
    }
    for src in (SRC / "ALL_PLANS_COMBINED.dwg", SRC / "FACADE_ELEVATION.dwg"):
        validation["source_dwgs"][src.name] = {"sha256": hashlib.sha256(src.read_bytes()).hexdigest()}
    for name in ("Existing_Plans_Converted.dxf", "Existing_Facades_Converted.dxf", "P2_Lightwell_Overlay.dxf", "P2_Facade_Concept.dxf"):
        d = ezdxf.readfile(CAD / name)
        audit = d.audit()
        entry = {"version": d.dxfversion, "modelspace_entities": len(d.modelspace()),
                 "units": d.header.get("$INSUNITS"), "layers": len(d.layers),
                 "audit_errors": len(audit.errors), "audit_fixes": len(audit.fixes)}
        if name in applied_repairs:
            entry["audit_repairs_applied_to_output_copy"] = applied_repairs[name]
        if name == "Existing_Facades_Converted.dxf":
            entry["unit_review"] = "Source header declares millimetres; dimension labels read in metres; verify scale before cross-file use."
        if name == "P2_Lightwell_Overlay.dxf":
            entry["proposal_layers"] = [layer.dxf.name for layer in d.layers if layer.dxf.name.startswith("P2-")]
        validation["dxf"][name] = entry
    pdf_doc = fitz.open(OUT / "Phase2_Progress_Set.pdf")
    validation["pdf"] = {"pages": len(pdf_doc), "page_size_pt": [round(pdf_doc[0].rect.width, 1), round(pdf_doc[0].rect.height, 1)],
                         "text_chars_by_page": [len(page.get_text()) for page in pdf_doc]}
    for schedule in sorted(SCHEDULES.glob("*.csv")):
        with schedule.open(encoding="utf-8-sig", newline="") as fh:
            row_count = sum(1 for _ in csv.DictReader(fh))
        validation["schedules"][schedule.name] = {"rows": row_count}
    glb_scene = trimesh.load(MODEL / "facade_concept.glb", force="scene")
    obj_scene = trimesh.load(MODEL / "facade_concept.obj", force="scene")
    validation["models"] = {
        "facade_concept.glb": {"geometry_objects": len(glb_scene.geometry), "bounds_m": glb_scene.bounds.tolist()},
        "facade_concept.obj": {"geometry_objects": len(obj_scene.geometry), "bounds_m": obj_scene.bounds.tolist()},
        "mtl_glass_alpha": next(line.split()[1] for line in (MODEL / "facade_concept.mtl").read_text().splitlines() if line.strip() == "d 0.85"),
    }
    for render in sorted(RENDERS.glob("*.png")):
        with Image.open(render) as im:
            validation["renders"][render.name] = {"pixels": list(im.size), "mode": im.mode}
    (OUT / "QC_VALIDATION.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")
    print(json.dumps({"rooms": len(rooms), "outputs": validation}, indent=2))


if __name__ == "__main__":
    main()
