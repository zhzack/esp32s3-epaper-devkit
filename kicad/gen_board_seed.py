"""Generate synchronized KiCad PCB outline, mounting holes, RF keepout, and placement markers
directly from `board_mechanics.json` using `kiutils`.
"""

import json
import math
from pathlib import Path
from kiutils.board import Board
from kiutils.items.common import Position, Effects, Font
from kiutils.items.gritems import GrLine, GrArc, GrRect, GrText
from kiutils.items.zones import Zone, KeepoutSettings, ZonePolygon
from kiutils.footprint import Footprint, Pad, DrillDefinition

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "board_mechanics.json").read_text(encoding="utf-8"))

W = float(SPEC["pcb"]["width_mm"])
H = float(SPEC["pcb"]["height_mm"])
R = float(SPEC["pcb"]["corner_radius_mm"])


def to_kicad(x: float, y_up: float) -> Position:
    """Map mechanical bottom-left (x, y_up) to KiCad top-left (x, H - y_up)."""
    return Position(X=round(x, 3), Y=round(H - y_up, 3))


board = Board.create_new()

# 1. Rounded rectangle Edge.Cuts outline (W x H, corner radius R)
edges = [
    ((R, 0), (W - R, 0)),
    ((W, R), (W, H - R)),
    ((W - R, H), (R, H)),
    ((0, H - R), (0, R)),
]
for (x1, y1), (x2, y2) in edges:
    board.graphicItems.append(
        GrLine(start=to_kicad(x1, y1), end=to_kicad(x2, y2), layer="Edge.Cuts", width=0.1)
    )

d = R * (1.0 - math.sqrt(0.5))
corners = [
    ((0, R), (d, d), (R, 0)),
    ((W - R, 0), (W - d, d), (W, R)),
    ((W, H - R), (W - d, H - d), (W - R, H)),
    ((R, H), (d, H - d), (0, H - R)),
]
for p1, pm, p2 in corners:
    board.graphicItems.append(
        GrArc(start=to_kicad(*p1), mid=to_kicad(*pm), end=to_kicad(*p2), layer="Edge.Cuts", width=0.1)
    )

# 2. Title & Revision Silkscreen
board.graphicItems.append(
    GrText(
        text="ESP32-S3 E-Paper DevBoard Rev1.0",
        position=to_kicad(35.0, 22.0),
        layer="F.SilkS",
        effects=Effects(font=Font(height=1.2, width=1.2, thickness=0.18)),
    )
)

# 3. Component placement courtyards & reference labels (F.Fab)
for comp in SPEC["components"]:
    cx, cy = float(comp["x"]), float(comp["y"])
    sx, sy = float(comp["size_x"]), float(comp["size_y"])
    p1 = to_kicad(cx - sx / 2.0, cy + sy / 2.0)
    p2 = to_kicad(cx + sx / 2.0, cy - sy / 2.0)
    board.graphicItems.append(GrRect(start=p1, end=p2, layer="F.Fab", width=0.12))
    board.graphicItems.append(
        GrText(
            text=comp["ref"],
            position=to_kicad(cx, cy),
            layer="F.Fab",
            effects=Effects(font=Font(height=0.9, width=0.9, thickness=0.14)),
        )
    )

# 4. 4x M2.5 NPTH Mounting Holes
for mh in SPEC["mounting_holes"]:
    fp = Footprint.create_new(
        library_id="MountingHole:MountingHole_2.7mm_M2.5",
        value="M2.5_Mount",
        reference=mh["id"],
    )
    fp.position = to_kicad(float(mh["x"]), float(mh["y"]))
    drill_d = float(mh["drill_d"])
    fp.pads.append(
        Pad(
            number="",
            type="np_thru_hole",
            shape="circle",
            position=Position(X=0, Y=0),
            size=Position(X=drill_d, Y=drill_d),
            drill=DrillDefinition(oval=False, diameter=drill_d),
            layers=["*.Cu", "*.Mask"],
        )
    )
    board.footprints.append(fp)

# 5. RF Antenna Keepout Zone under ESP32-S3 antenna (X=71.0..78.0, Y=15.0..35.0)
kz = Zone()
kz.layers = ["F.Cu", "B.Cu"]
kz.keepoutSettings = KeepoutSettings(
    tracks="not_allowed",
    vias="not_allowed",
    pads="not_allowed",
    copperpour="not_allowed",
    footprints="allowed",
)
kz.polygons = [
    ZonePolygon(
        coordinates=[
            to_kicad(71.0, 35.0),
            to_kicad(78.0, 35.0),
            to_kicad(78.0, 15.0),
            to_kicad(71.0, 15.0),
        ]
    )
]
board.zones.append(kz)

out_path = Path(__file__).resolve().parent / "esp32s3_epaper_devboard.kicad_pcb"
board.to_file(str(out_path))
print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")
