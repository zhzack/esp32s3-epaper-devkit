"""Parametric ECAD-MCAD 3D Enclosure & PCB Assembly for ESP32-S3 E-Paper DevBoard.

Reads `board_mechanics.json` as the single source of truth so KiCad PCB layout
and Build123d 3D-printable enclosure stay 100% dimensionally synchronized.
"""

import json
from pathlib import Path
from build123d import *

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "board_mechanics.json").read_text(encoding="utf-8"))

# --- Parametric dimensions driven by board_mechanics.json ---
PCB_W = float(SPEC["pcb"]["width_mm"])          # 78.0
PCB_H = float(SPEC["pcb"]["height_mm"])         # 50.0
PCB_T = float(SPEC["pcb"]["thickness_mm"])      # 1.6
PCB_R = float(SPEC["pcb"]["corner_radius_mm"])  # 2.5

EP = SPEC["enclosure_params"]
WALL = float(EP["wall_thickness_mm"])           # 2.0
XY_CLR = float(EP["pcb_xy_clearance_mm"])       # 0.4
FLOOR_T = 2.0
STANDOFF_H = float(EP["bottom_standoff_h_mm"])  # 3.5
LIP_H = 1.6
LIP_CLR = float(EP["lip_clearance_mm"])         # 0.25
ROOF_T = 2.0

Z_PCB_BOT = FLOOR_T + STANDOFF_H                # 5.5
Z_PCB_TOP = Z_PCB_BOT + PCB_T                   # 7.1
Z_SPLIT = 14.0                                  # Bottom tray rim height
Z_LID_INNER = Z_SPLIT + LIP_H                   # 15.6
Z_LID_TOP = Z_LID_INNER + ROOF_T                # 17.6

IN_W = PCB_W + 2.0 * XY_CLR                     # 78.8
IN_H = PCB_H + 2.0 * XY_CLR                     # 50.8
OUT_W = IN_W + 2.0 * WALL                       # 82.8
OUT_H = IN_H + 2.0 * WALL                       # 54.8
CX = PCB_W / 2.0                                # 39.0
CY = PCB_H / 2.0                                # 25.0
OUT_R = PCB_R + XY_CLR + WALL                   # 4.9
IN_R = PCB_R + XY_CLR                           # 2.9

MOUNT_HOLES = [(float(h["x"]), float(h["y"])) for h in SPEC["mounting_holes"]]
COMPS = {c["ref"]: c for c in SPEC["components"]}


def make_pcb_assembly():
    """Create color-coded PCB substrate + key mechanical envelope components."""
    # 1. FR-4 PCB Substrate (Z = Z_PCB_BOT .. Z_PCB_TOP)
    with BuildPart() as pcb_bp:
        with BuildSketch(Plane.XY.offset(Z_PCB_BOT)):
            with Locations((CX, CY)):
                RectangleRounded(PCB_W, PCB_H, PCB_R)
            with Locations(MOUNT_HOLES):
                Circle(radius=2.7 / 2.0, mode=Mode.SUBTRACT)
        extrude(amount=PCB_T)
    pcb = pcb_bp.part
    pcb.label = "PCB_FR4_78x50"
    pcb.color = Color(0.08, 0.42, 0.18)

    # 2. Key components seated flush on Z_PCB_TOP
    comp_solids = []
    color_map = {
        "U1": Color(0.76, 0.78, 0.80),   # ESP32-S3 metal RF shield
        "J1": Color(0.72, 0.74, 0.76),   # USB-C metal shell
        "J2": Color(0.95, 0.94, 0.90),   # PH2.0 white housing
        "J3": Color(0.92, 0.90, 0.85),   # 24-pin FPC beige/black
        "J5": Color(0.95, 0.94, 0.90),   # Qwiic SH1.0
        "SW4": Color(0.82, 0.18, 0.18),  # Red RESE DIP switch
        "SW3": Color(0.20, 0.20, 0.22),  # Power slide switch
        "J4": Color(0.15, 0.15, 0.17),   # Black header
        "J6": Color(0.15, 0.15, 0.17),
        "J7": Color(0.15, 0.15, 0.17),
    }
    for ref, c in COMPS.items():
        sx, sy, sz = float(c["size_x"]), float(c["size_y"]), float(c["height_z"])
        x, y = float(c["x"]), float(c["y"])
        with BuildPart() as cp:
            with Locations((x, y, Z_PCB_TOP + sz / 2.0)):
                Box(sx, sy, sz)
        part = cp.part
        part.label = f"{ref}_{c['name']}"
        part.color = color_map.get(ref, Color(0.22, 0.24, 0.28))
        comp_solids.append(part)

    return pcb, comp_solids


def make_bottom_tray():
    """3D-printable bottom enclosure tray with standoffs, heat-set pockets, lip, and port cutouts."""
    with BuildPart() as bot:
        # Outer body from Z=0 to Z_SPLIT
        with BuildSketch(Plane.XY):
            with Locations((CX, CY)):
                RectangleRounded(OUT_W, OUT_H, OUT_R)
        extrude(amount=Z_SPLIT)

        # Hollow interior cavity from Z=FLOOR_T to Z_SPLIT
        with BuildSketch(Plane.XY.offset(FLOOR_T)):
            with Locations((CX, CY)):
                RectangleRounded(IN_W, IN_H, IN_R)
        extrude(amount=Z_SPLIT - FLOOR_T + 1.0, mode=Mode.SUBTRACT)

        # Inner alignment lip rising from Z_SPLIT to Z_SPLIT + LIP_H (1.0 mm wall thickness)
        lip_out_w = IN_W + 2.0 * (WALL * 0.5)
        lip_out_h = IN_H + 2.0 * (WALL * 0.5)
        lip_out_r = IN_R + WALL * 0.5
        with BuildSketch(Plane.XY.offset(Z_SPLIT)):
            with Locations((CX, CY)):
                RectangleRounded(lip_out_w, lip_out_h, lip_out_r)
                RectangleRounded(IN_W, IN_H, IN_R, mode=Mode.SUBTRACT)
        extrude(amount=LIP_H)

        # 4x Corner PCB standoff bosses with M2.5 heat-set insert pockets (OD 6.2mm, pocket d=3.6mm)
        with BuildSketch(Plane.XY.offset(FLOOR_T)):
            with Locations(MOUNT_HOLES):
                Circle(radius=3.1)
        extrude(amount=STANDOFF_H)

        # Heat-set insert pockets (depth 4.0mm from Z_PCB_BOT down to Z=1.5)
        with BuildSketch(Plane.XY.offset(Z_PCB_BOT)):
            with Locations(MOUNT_HOLES):
                Circle(radius=3.6 / 2.0)
        extrude(amount=-4.0, mode=Mode.SUBTRACT)

        # --- Left-edge cutouts (X = -2.4 .. +1.0) ---
        # J1 USB-C
        c_usb = COMPS["J1"]["enclosure_cutout"]
        with Locations((-1.4, c_usb["center_y"], Z_PCB_TOP + c_usb["z_above_pcb"])):
            Box(5.0, c_usb["width"], c_usb["height"], mode=Mode.SUBTRACT)

        # J2 PH2.0 Battery
        c_bat = COMPS["J2"]["enclosure_cutout"]
        with Locations((-1.4, c_bat["center_y"], Z_PCB_TOP + c_bat["z_above_pcb"])):
            Box(5.0, c_bat["width"], c_bat["height"], mode=Mode.SUBTRACT)

        # SW3 Power Slide Switch
        c_sw = COMPS["SW3"]["enclosure_cutout"]
        with Locations((-1.4, c_sw["center_y"], Z_PCB_TOP + c_sw["z_above_pcb"])):
            Box(5.0, c_sw["width"], c_sw["height"], mode=Mode.SUBTRACT)

        # --- Top-edge cutouts (Y = 49.0 .. 53.5) ---
        # J3 24-pin E-Paper FPC Ribbon Exit Slot
        c_epd = COMPS["J3"]["enclosure_cutout"]
        with Locations((c_epd["center_x"], PCB_H + XY_CLR + WALL / 2.0, Z_PCB_TOP + c_epd["z_above_pcb"])):
            Box(c_epd["width"], WALL + 2.0, c_epd["height"], mode=Mode.SUBTRACT)

        # J5 Qwiic SH1.0 I2C Port
        c_i2c = COMPS["J5"]["enclosure_cutout"]
        with Locations((c_i2c["center_x"], PCB_H + XY_CLR + WALL / 2.0, Z_PCB_TOP + c_i2c["z_above_pcb"])):
            Box(c_i2c["width"], WALL + 2.0, c_i2c["height"], mode=Mode.SUBTRACT)

        # Bottom outer chamfer for clean 3D print bed adhesion (no elephant's foot)
        bottom_edges = bot.edges().filter_by(lambda e: abs(e.center().Z) < 0.05)
        chamfer(bottom_edges, length=0.6)

    tray = bot.part
    tray.label = "Enclosure_Bottom_Tray"
    tray.color = Color(0.18, 0.22, 0.28)
    return tray


def make_top_lid():
    """3D-printable top lid with mating skirt, PCB clamp standoffs, header/DIP windows, and vents."""
    with BuildPart() as top:
        # Outer lid shell from Z_SPLIT to Z_LID_TOP
        with BuildSketch(Plane.XY.offset(Z_SPLIT)):
            with Locations((CX, CY)):
                RectangleRounded(OUT_W, OUT_H, OUT_R)
        extrude(amount=Z_LID_TOP - Z_SPLIT)

        # Underside recess to receive bottom tray alignment lip (with LIP_CLR FDM clearance)
        recess_w = IN_W + 2.0 * (WALL * 0.5 + LIP_CLR)
        recess_h = IN_H + 2.0 * (WALL * 0.5 + LIP_CLR)
        recess_r = IN_R + WALL * 0.5 + LIP_CLR
        with BuildSketch(Plane.XY.offset(Z_SPLIT)):
            with Locations((CX, CY)):
                RectangleRounded(recess_w, recess_h, recess_r)
        extrude(amount=LIP_H + 0.05, mode=Mode.SUBTRACT)

        # 4x Clamp standoffs from lid underside (Z_LID_INNER) down to PCB top (Z_PCB_TOP)
        with BuildSketch(Plane.XY.offset(Z_PCB_TOP)):
            with Locations(MOUNT_HOLES):
                Circle(radius=2.7)
        extrude(amount=Z_LID_INNER - Z_PCB_TOP + 0.1)

        # M2.5 screw clearance holes through lid + standoffs
        with BuildSketch(Plane.XY.offset(Z_LID_TOP)):
            with Locations(MOUNT_HOLES):
                Circle(radius=2.8 / 2.0)
        extrude(amount=-(Z_LID_TOP - Z_PCB_TOP + 0.5), mode=Mode.SUBTRACT)

        # M2.5 socket-head counterbores on top surface
        with BuildSketch(Plane.XY.offset(Z_LID_TOP)):
            with Locations(MOUNT_HOLES):
                Circle(radius=5.2 / 2.0)
        extrude(amount=-2.0, mode=Mode.SUBTRACT)

        # --- Top access cutouts for headers, DIP switch, and buttons ---
        for ref in ("J7", "J4", "J6", "SW4"):
            cut = COMPS[ref]["enclosure_cutout"]
            with BuildSketch(Plane.XY.offset(Z_LID_INNER - 0.5)):
                with Locations((cut["center_x"], cut["center_y"])):
                    RectangleRounded(cut["width"], cut["height"], 0.8)
            extrude(amount=ROOF_T + 1.5, mode=Mode.SUBTRACT)

        # RST & BOOT tactile button access holes (d=4.5 mm)
        for ref in ("SW1", "SW2"):
            c = COMPS[ref]
            with BuildSketch(Plane.XY.offset(Z_LID_INNER - 0.5)):
                with Locations((float(c["x"]), float(c["y"]))):
                    Circle(radius=2.25)
            extrude(amount=ROOF_T + 1.5, mode=Mode.SUBTRACT)

        # Power-section thermal ventilation slots (3 slots above U2/U3/U4)
        with BuildSketch(Plane.XY.offset(Z_LID_INNER - 0.5)):
            for idx in range(3):
                with Locations((25.0, 26.5 + idx * 4.5)):
                    SlotOverall(width=16.0, height=2.0)
        extrude(amount=ROOF_T + 1.5, mode=Mode.SUBTRACT)

        # Top outer perimeter chamfer (entire closed outer wire of top face)
        top_face = top.faces().sort_by(Axis.Z)[-1]
        chamfer(top_face.outer_wire().edges(), length=0.6)

    lid = top.part
    lid.label = "Enclosure_Top_Lid"
    lid.color = Color(0.78, 0.81, 0.85)
    return lid


pcb, comp_solids = make_pcb_assembly()
tray = make_bottom_tray()
lid = make_top_lid()

# Export standalone 3D-printable STLs for slicer
OUT_DIR = Path(__file__).resolve().parent
export_stl(tray, str(OUT_DIR / "enclosure_bottom.stl"), tolerance=0.05)
export_stl(lid, str(OUT_DIR / "enclosure_top.stl"), tolerance=0.05)

# Final multi-solid assembly (tray=0, lid=1, pcb=2, components=3..)
result = Compound(label="ESP32S3_EPaper_DevBoard_Enclosure", children=[tray, lid, pcb] + comp_solids)
