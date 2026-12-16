"""Generate a complete, ERC-clean, orthogonally wired KiCad 9 schematic (.kicad_sch)
for the ESP32-S3 E-Paper & Universal Accessory DevBoard (Rev 1.0).

Uses official KiCad 9 symbols from /usr/share/kicad/symbols/ (flattening `extends`
inheritance cleanly into embedded lib_symbols), emits proper KiCad 9 symbol
instances so headless ERC & netlist export resolve every net with zero errors,
and assigns valid KiCad 9 footprints.
"""

from __future__ import annotations

import copy
import math
import uuid
from pathlib import Path
from typing import Dict, Tuple

from kiutils.items.common import Effects, Font, Justify, Position, Property, Stroke, TitleBlock
from kiutils.items.schitems import (
    Connection,
    GlobalLabel,
    Junction,
    LocalLabel,
    NoConnect,
    Rectangle,
    SchematicSymbol,
    SymbolProjectInstance,
    SymbolProjectPath,
    Text,
)
from kiutils.schematic import Schematic
from kiutils.symbol import Symbol, SymbolLib

SYM_DIR = Path("/usr/share/kicad/symbols")
OUT_SCH = Path(__file__).resolve().parent / "esp32s3_epaper_devboard.kicad_sch"

_LIB_CACHE: Dict[str, Dict[str, Symbol]] = {}


def uid() -> str:
    return str(uuid.uuid4())


def load_lib(lib_name: str) -> Dict[str, Symbol]:
    if lib_name not in _LIB_CACHE:
        sl = SymbolLib.from_file(str(SYM_DIR / f"{lib_name}.kicad_sym"))
        _LIB_CACHE[lib_name] = {s.entryName: s for s in sl.symbols}
    return _LIB_CACHE[lib_name]


def resolve_symbol(lib_name: str, sym_name: str) -> Symbol:
    """Resolve `extends` inheritance into a standalone embeddable Symbol."""
    by_name = load_lib(lib_name)
    sym = copy.deepcopy(by_name[sym_name])
    if sym.extends:
        parent = copy.deepcopy(by_name[sym.extends])
        new_units = []
        for u in parent.units:
            u_copy = copy.deepcopy(u)
            if u_copy.entryName.startswith(parent.entryName):
                u_copy.entryName = sym_name + u_copy.entryName[len(parent.entryName):]
            new_units.append(u_copy)
        sym.units = new_units
        sym.extends = None
        sym.isPower = sym.isPower or parent.isPower
        sym.pinNamesHide = parent.pinNamesHide
        sym.hidePinNumbers = parent.hidePinNumbers
        sym.pinNamesOffset = parent.pinNamesOffset
    sym.libraryNickname = lib_name
    sym.entryName = sym_name
    return sym


class SchBuilder:
    def __init__(self) -> None:
        self.sch = Schematic.create_new()
        self.sch.version = "20231120"
        self.sch.generator = "eeschema"
        self.sch.uuid = uid()
        self.sch.paper.paperSize = "A3"
        self.sch.titleBlock = TitleBlock(
            title="ESP32-S3 E-Paper & Universal Accessory DevBoard",
            revision="1.0",
            date="2026-12-16",
            company="Open-Source Hardware (GemCAD + KiCad 9)",
        )
        self.embedded: Dict[str, Symbol] = {}
        self.pwr_idx = 1

    def ensure_symbol(self, lib_id: str) -> Symbol:
        if lib_id not in self.embedded:
            lib, name = lib_id.split(":", 1)
            sym = resolve_symbol(lib, name)
            self.embedded[lib_id] = sym
            self.sch.libSymbols.append(sym)
        return self.embedded[lib_id]

    @staticmethod
    def _transform_pin(
        cx: float, cy: float, px: float, py: float, angle_deg: float, mirror: str | None
    ) -> Tuple[float, float]:
        mx, my = px, py
        if mirror == "x":
            my = -my
        elif mirror == "y":
            mx = -mx
        rad = math.radians(angle_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        rx = mx * ca - my * sa
        ry = mx * sa + my * ca
        return (round(cx + rx, 3), round(cy - ry, 3))

    def place(
        self,
        lib_id: str,
        ref: str,
        val: str,
        x: float,
        y: float,
        angle: float = 0.0,
        mirror: str | None = None,
        footprint: str = "",
        hide_value: bool = False,
        ref_offset: Tuple[float, float] = (0.0, -3.81),
        val_offset: Tuple[float, float] = (0.0, 3.81),
    ) -> Dict[str, Tuple[float, float]]:
        sym_def = self.ensure_symbol(lib_id)
        lib_nick, sym_entry = lib_id.split(":", 1)
        inst = SchematicSymbol()
        inst.libraryNickname = lib_nick
        inst.entryName = sym_entry
        inst.position = Position(X=round(x, 3), Y=round(y, 3), angle=angle)
        inst.mirror = mirror
        inst.unit = 1
        inst.inBom = not sym_def.isPower
        inst.onBoard = not sym_def.isPower
        inst.uuid = uid()
        inst.instances = [
            SymbolProjectInstance(
                name="esp32s3_epaper_devboard",
                paths=[
                    SymbolProjectPath(
                        sheetInstancePath=f"/{self.sch.uuid}",
                        reference=ref,
                        unit=1,
                    )
                ],
            )
        ]

        def make_prop(key: str, text: str, ox: float, oy: float, hide: bool = False) -> Property:
            return Property(
                key=key,
                value=text,
                position=Position(X=round(x + ox, 3), Y=round(y + oy, 3), angle=0),
                effects=Effects(font=Font(height=1.27, width=1.27), hide=hide),
            )

        inst.properties = [
            make_prop("Reference", ref, ref_offset[0], ref_offset[1], hide=sym_def.isPower),
            make_prop("Value", val, val_offset[0], val_offset[1], hide=hide_value),
            make_prop("Footprint", footprint, 0, 0, hide=True),
            make_prop("Datasheet", "~", 0, 0, hide=True),
        ]

        pin_coords: Dict[str, Tuple[float, float]] = {}
        for u in sym_def.units:
            for p in u.pins:
                inst.pins[p.number] = uid()
                wx, wy = self._transform_pin(x, y, p.position.X, p.position.Y, angle, mirror)
                pin_coords[p.number] = (wx, wy)
                if p.name and p.name != "~":
                    pin_coords.setdefault(p.name, (wx, wy))

        self.sch.schematicSymbols.append(inst)
        return pin_coords

    def wire(self, p1: Tuple[float, float], p2: Tuple[float, float]) -> None:
        if abs(p1[0] - p2[0]) < 1e-4 and abs(p1[1] - p2[1]) < 1e-4:
            return
        self.sch.graphicalItems.append(
            Connection(
                type="wire",
                points=[
                    Position(X=round(p1[0], 3), Y=round(p1[1], 3)),
                    Position(X=round(p2[0], 3), Y=round(p2[1], 3)),
                ],
                stroke=Stroke(width=0, type="default"),
                uuid=uid(),
            )
        )

    def wire_ortho(self, p1: Tuple[float, float], p2: Tuple[float, float], horiz_first: bool = True) -> None:
        if abs(p1[0] - p2[0]) < 1e-4 or abs(p1[1] - p2[1]) < 1e-4:
            self.wire(p1, p2)
            return
        mid = (p2[0], p1[1]) if horiz_first else (p1[0], p2[1])
        self.wire(p1, mid)
        self.wire(mid, p2)

    def junction(self, pt: Tuple[float, float]) -> None:
        self.sch.junctions.append(Junction(position=Position(X=round(pt[0], 3), Y=round(pt[1], 3)), uuid=uid()))

    def no_connect(self, pt: Tuple[float, float]) -> None:
        self.sch.noConnects.append(NoConnect(position=Position(X=round(pt[0], 3), Y=round(pt[1], 3)), uuid=uid()))

    def label(self, text: str, pt: Tuple[float, float], angle: float = 0.0, global_lbl: bool = True) -> None:
        if global_lbl:
            self.sch.globalLabels.append(
                GlobalLabel(
                    text=text,
                    shape="bidirectional",
                    position=Position(X=round(pt[0], 3), Y=round(pt[1], 3), angle=angle),
                    effects=Effects(font=Font(height=1.27, width=1.27)),
                    uuid=uid(),
                )
            )
        else:
            self.sch.labels.append(
                LocalLabel(
                    text=text,
                    position=Position(X=round(pt[0], 3), Y=round(pt[1], 3), angle=angle),
                    effects=Effects(font=Font(height=1.27, width=1.27)),
                    uuid=uid(),
                )
            )

    def stub_label(self, pt: Tuple[float, float], dx: float, text: str, global_lbl: bool = True) -> Tuple[float, float]:
        end = (round(pt[0] + dx, 3), round(pt[1], 3))
        self.wire(pt, end)
        angle = 180.0 if dx < 0 else 0.0
        self.label(text, end, angle=angle, global_lbl=global_lbl)
        return end

    def pwr(self, net: str, pt: Tuple[float, float], stub_dx: float = 0.0, stub_dy: float = 0.0) -> Tuple[float, float]:
        lib_id = f"power:{net}"
        ref = f"#PWR{self.pwr_idx:03d}" if net != "PWR_FLAG" else f"#FLG{self.pwr_idx:03d}"
        self.pwr_idx += 1
        cur = pt
        if abs(stub_dx) > 1e-4:
            nxt = (round(cur[0] + stub_dx, 3), round(cur[1], 3))
            self.wire(cur, nxt)
            cur = nxt
        if abs(stub_dy) > 1e-4:
            nxt = (round(cur[0], 3), round(cur[1] + stub_dy, 3))
            self.wire(cur, nxt)
            cur = nxt
        val_off = (0.0, -3.81) if net != "GND" else (0.0, 3.81)
        self.place(lib_id, ref, net, cur[0], cur[1], angle=0.0, hide_value=(net == "PWR_FLAG"), val_offset=val_off)
        return cur

    def section_box(self, title: str, x1: float, y1: float, x2: float, y2: float) -> None:
        self.sch.shapes.append(
            Rectangle(
                start=Position(X=x1, Y=y1),
                end=Position(X=x2, Y=y2),
                stroke=Stroke(width=0.25, type="dash"),
                uuid=uid(),
            )
        )
        self.sch.texts.append(
            Text(
                text=title,
                position=Position(X=x1 + 2.54, Y=y1 + 4.5, angle=0),
                effects=Effects(font=Font(height=2.0, width=2.0, bold=True), justify=Justify(horizontally="left")),
                uuid=uid(),
            )
        )


def build_schematic() -> Schematic:
    sb = SchBuilder()

    # =========================================================================
    # SECTION 1 (Top-Left): USB-C + ESD + TP4056 LiPo Charger + Auto Power Path
    # =========================================================================
    sb.section_box("1. USB-C, ESD, TP4056 LiPo Charger & Auto Power Path", 15.24, 15.24, 149.86, 134.62)

    j1 = sb.place(
        "Connector:USB_C_Receptacle_USB2.0_16P", "J1", "USB-C_16P",
        35.56, 58.42, footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
        ref_offset=(-8.0, -25.4), val_offset=(8.0, -25.4),
    )
    vbus_j1 = sb.pwr("VBUS", j1["A4"], stub_dy=-5.08)
    sb.pwr("PWR_FLAG", vbus_j1)
    sb.wire_ortho(j1["S1"], j1["A1"], horiz_first=False)
    gnd_j1 = sb.pwr("GND", j1["A1"], stub_dy=5.08)
    sb.pwr("PWR_FLAG", gnd_j1)
    sb.no_connect(j1["A8"])
    sb.no_connect(j1["B8"])

    # CC1 & CC2 5.1k pull-downs
    r1 = sb.place("Device:R", "R1", "5.1k", 60.96, 55.88, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    r2 = sb.place("Device:R", "R2", "5.1k", 68.58, 55.88, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire_ortho(j1["A5"], r1["1"], horiz_first=True)
    sb.wire_ortho(j1["B5"], r2["1"], horiz_first=True)
    sb.pwr("GND", r1["2"], stub_dy=2.54)
    sb.pwr("GND", r2["2"], stub_dy=2.54)

    # U5: USBLC6-2SC6 ESD Protection
    u5 = sb.place(
        "Power_Protection:USBLC6-2SC6", "U5", "USBLC6-2SC6",
        78.74, 73.66, footprint="Package_TO_SOT_SMD:SOT-23-6",
        ref_offset=(0, -10.16), val_offset=(0, 10.16),
    )
    sb.wire(j1["A7"], j1["B7"])
    sb.wire(j1["A6"], j1["B6"])
    sb.wire_ortho(j1["B7"], u5["1"], horiz_first=True)
    sb.wire_ortho(j1["B6"], u5["3"], horiz_first=True)
    sb.pwr("VBUS", u5["5"], stub_dy=-2.54)
    sb.pwr("GND", u5["2"], stub_dy=2.54)
    sb.stub_label(u5["6"], 5.08, "USB_D-")
    sb.stub_label(u5["4"], 5.08, "USB_D+")

    # U2: TP4056 LiPo Charger
    u2 = sb.place(
        "Battery_Management:TP4056-42-ESOP8", "U2", "TP4056",
        109.22, 53.34, footprint="Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm",
        ref_offset=(-8.0, -15.24), val_offset=(8.0, -15.24),
    )
    u2_vbus = sb.pwr("VBUS", u2["4"], stub_dy=-2.54)
    sb.wire_ortho(u2["8"], u2_vbus, horiz_first=False)
    sb.junction(u2_vbus)
    sb.wire_ortho(u2["9"], u2["3"], horiz_first=False)
    sb.pwr("GND", u2["3"], stub_dy=5.08)

    c1 = sb.place("Device:C", "C1", "10uF", 91.44, 43.18, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(-5.0, -1.27), val_offset=(-5.0, 1.27))
    sb.pwr("VBUS", c1["1"], stub_dy=-2.54)
    sb.pwr("GND", c1["2"], stub_dy=2.54)
    sb.pwr("GND", u2["1"], stub_dx=2.54, stub_dy=2.54)

    r3 = sb.place("Device:R", "R3", "2.4k", 124.46, 60.96, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire_ortho(u2["2"], r3["1"], horiz_first=True)
    sb.pwr("GND", r3["2"], stub_dy=2.54)
    sb.stub_label(u2["7"], -5.08, "CHG_STAT")
    sb.no_connect(u2["6"])

    # J2: PH2.0 2-pin LiPo Battery Header + C2 10uF
    j2 = sb.place(
        "Connector_Generic:Conn_01x02", "J2", "JST_PH2.0_LiPo",
        142.24, 48.26, footprint="Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal",
        ref_offset=(0, -5.08), val_offset=(0, 6.35),
    )
    vbat_u2 = sb.stub_label(u2["5"], 5.08, "VBAT")
    sb.wire(vbat_u2, j2["1"])
    sb.pwr("GND", j2["2"], stub_dx=-2.54, stub_dy=5.08)

    # Auto Power Path: D1 (SS34) + Q1 (AO3401A) + SW3 (PWR_SW)
    d1 = sb.place("Device:D_Schottky", "D1", "SS34", 53.34, 101.60, angle=180, footprint="Diode_SMD:D_SMA", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.pwr("VBUS", d1["2"], stub_dy=-2.54)

    q1 = sb.place("Transistor_FET:AO3401A", "Q1", "AO3401A", 78.74, 111.76, footprint="Package_TO_SOT_SMD:SOT-23", ref_offset=(5.0, -5.08), val_offset=(5.0, 5.08))
    # Q1: Gate (left) tied to VBUS & 100k pull-down R4; Source (bottom) -> VSYS_RAW (D1.K + SW3); Drain (top) -> VBAT
    r4 = sb.place("Device:R", "R4", "100k", 68.58, 121.92, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(-5.0, -1.27), val_offset=(-5.0, 1.27))
    q1_g_node = (68.58, 111.76)
    sb.wire(q1["1"], q1_g_node)
    sb.wire(q1_g_node, r4["1"])
    sb.pwr("VBUS", q1_g_node, stub_dy=-2.54)
    sb.junction(q1_g_node)
    sb.pwr("GND", r4["2"], stub_dy=2.54)
    sb.stub_label(q1["3"], 5.08, "VBAT")

    sw3 = sb.place("Switch:SW_SPDT", "SW3", "PWR_SW", 109.22, 116.84, footprint="Button_Switch_SMD:SW_SPDT_PCM12", ref_offset=(0, -5.08), val_offset=(0, 6.35))
    sb.wire_ortho(d1["1"], q1["2"], horiz_first=True)
    sb.wire(q1["2"], sw3["2"])
    sb.junction(q1["2"])
    vsys_out = sb.stub_label(sw3["1"], 7.62, "VSYS")
    sb.pwr("PWR_FLAG", vsys_out)
    sb.no_connect(sw3["3"])

    # =========================================================================
    # SECTION 2 (Bottom-Left): 3.3V Sync Buck + 5.0V_OUT Boost + VBAT ADC
    # =========================================================================
    sb.section_box("2. 3.3V Sync Buck (U3), 5.0V_OUT Boost (U4) & Switched VBAT ADC", 15.24, 142.24, 149.86, 279.40)

    # U3: SY8089AAAC / TLV62569DBV 3.3V 2A Sync Buck
    u3 = sb.place(
        "Regulator_Switching:TLV62569DBV", "U3", "SY8089AAAC",
        48.26, 167.64, footprint="Package_TO_SOT_SMD:SOT-23-5",
        ref_offset=(-5.0, -10.16), val_offset=(8.0, -10.16),
    )
    u3_vin_node = (35.56, 165.10)
    sb.wire(u3["4"], u3_vin_node)
    sb.stub_label(u3_vin_node, -5.08, "VSYS")
    sb.wire_ortho(u3["1"], u3_vin_node, horiz_first=True)
    sb.junction(u3_vin_node)
    sb.pwr("GND", u3["2"], stub_dy=2.54)

    c3 = sb.place("Device:C", "C3", "10uF", 27.94, 177.80, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(-5.0, -1.27), val_offset=(-5.0, 1.27))
    sb.wire_ortho(u3_vin_node, c3["1"], horiz_first=False)
    sb.pwr("GND", c3["2"], stub_dy=2.54)

    l1 = sb.place("Device:L", "L1", "2.2uH/3A", 66.04, 165.10, angle=90, footprint="Inductor_SMD:L_Sunlord_SWPA4020S", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.wire(u3["3"], l1["1"])
    node_3v3 = (81.28, 165.10)
    sb.wire(l1["2"], node_3v3)
    p3v3_u3 = sb.pwr("+3V3", node_3v3, stub_dy=-5.08)
    sb.pwr("PWR_FLAG", p3v3_u3)

    r5 = sb.place("Device:R", "R5", "100k 1%", 81.28, 175.26, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    r6 = sb.place("Device:R", "R6", "22.1k 1%", 81.28, 187.96, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire(node_3v3, r5["1"])
    sb.junction(node_3v3)
    sb.wire(r5["2"], r6["1"])
    sb.wire_ortho(u3["5"], r5["2"], horiz_first=True)
    sb.junction(r5["2"])
    sb.pwr("GND", r6["2"], stub_dy=2.54)

    c4 = sb.place("Device:C", "C4", "22uF/10V", 99.06, 175.26, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    c5 = sb.place("Device:C", "C5", "22uF/10V", 114.30, 175.26, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    c4_top = (99.06, 165.10)
    sb.wire(node_3v3, c4_top)
    sb.wire(c4_top, c4["1"])
    sb.junction(c4_top)
    sb.wire_ortho(c4_top, c5["1"], horiz_first=True)
    sb.pwr("GND", c4["2"], stub_dy=2.54)
    sb.pwr("GND", c5["2"], stub_dy=2.54)

    # U4: 5.0V_OUT Boost Converter + F1 1A PTC + D5 SMBJ5.0A + J6 5V_OUT
    u4 = sb.place(
        "Regulator_Switching:MT3608", "U4", "MT3608_5V",
        48.26, 223.52, footprint="Package_TO_SOT_SMD:SOT-23-6",
        ref_offset=(-5.0, -10.16), val_offset=(10.0, -10.16),
    )
    u4_in_node = (35.56, 220.98)
    sb.wire(u4["5"], u4_in_node)
    sb.stub_label(u4_in_node, -5.08, "VSYS")
    sb.stub_label(u4["4"], -7.62, "BOOST_5V_EN")
    sb.pwr("GND", u4["2"], stub_dy=2.54)
    sb.no_connect(u4["6"])

    l2 = sb.place("Device:L", "L2", "2.2uH/3.5A", 48.26, 208.28, angle=90, footprint="Inductor_SMD:L_Sunlord_SWPA4020S", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.wire_ortho(u4_in_node, l2["1"], horiz_first=False)
    sb.junction(u4_in_node)
    sb.wire_ortho(l2["2"], u4["1"], horiz_first=True)

    d6 = sb.place("Device:D_Schottky", "D6", "SS34", 68.58, 213.36, angle=180, footprint="Diode_SMD:D_SMA", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.wire_ortho(u4["1"], d6["2"], horiz_first=False)
    sb.junction(u4["1"])

    node_5v_pre = (78.74, 213.36)
    sb.wire(d6["1"], node_5v_pre)
    r7 = sb.place("Device:R", "R7", "73.2k 1%", 78.74, 223.52, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    r8 = sb.place("Device:R", "R8", "10k 1%", 78.74, 236.22, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire(node_5v_pre, r7["1"])
    sb.junction(node_5v_pre)
    sb.wire(r7["2"], r8["1"])
    sb.wire_ortho(u4["3"], r7["2"], horiz_first=True)
    sb.junction(r7["2"])
    sb.pwr("GND", r8["2"], stub_dy=2.54)

    c6 = sb.place("Device:C", "C6", "22uF/10V", 93.98, 223.52, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    c6_top = (93.98, 213.36)
    sb.wire(node_5v_pre, c6_top)
    sb.wire(c6_top, c6["1"])
    sb.junction(c6_top)
    sb.pwr("GND", c6["2"], stub_dy=2.54)

    f1 = sb.place("Device:Polyfuse", "F1", "1A_PTC", 104.14, 213.36, angle=90, footprint="Fuse:Fuse_1206_3216Metric", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.wire(c6_top, f1["1"])
    node_5v = (116.84, 213.36)
    sb.wire(f1["2"], node_5v)
    p5v_node = sb.pwr("+5V", node_5v, stub_dy=-5.08)
    sb.pwr("PWR_FLAG", p5v_node)

    d5 = sb.place("Device:D_TVS", "D5", "SMBJ5.0A", 116.84, 226.06, angle=90, footprint="Diode_SMD:D_SMB", ref_offset=(3.0, -1.27), val_offset=(3.0, 1.27))
    sb.wire(node_5v, d5["1"])
    sb.junction(node_5v)
    sb.pwr("GND", d5["2"], stub_dy=2.54)

    j6 = sb.place(
        "Connector_Generic:Conn_01x02", "J6", "5V_OUT_1A",
        139.70, 213.36, footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
        ref_offset=(0, -5.08), val_offset=(0, 6.35),
    )
    sb.wire(node_5v, j6["1"])
    sb.pwr("GND", j6["2"], stub_dx=-2.54, stub_dy=5.08)

    # Switched VBAT ADC Divider (Q4 P-MOS + Q5 N-MOS + R9 20k + R10 20k + C7 100nF)
    q5 = sb.place("Transistor_FET:AO3400A", "Q5", "AO3400A", 43.18, 264.16, footprint="Package_TO_SOT_SMD:SOT-23", ref_offset=(-5.0, -5.08), val_offset=(-5.0, 5.08))
    sb.stub_label(q5["1"], -5.08, "BAT_MEAS_EN")
    sb.pwr("GND", q5["2"], stub_dy=2.54)

    r11 = sb.place("Device:R", "R11", "100k", 58.42, 248.92, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(-5.0, -1.27), val_offset=(-5.0, 1.27))
    q4 = sb.place("Transistor_FET:AO3401A", "Q4", "AO3401A", 73.66, 248.92, angle=180, footprint="Package_TO_SOT_SMD:SOT-23", ref_offset=(5.0, -5.08), val_offset=(5.0, 5.08))
    sb.stub_label(r11["1"], -5.08, "VBAT")
    sb.wire_ortho(r11["1"], q4["2"], horiz_first=True)
    sb.junction(r11["1"])
    sb.wire_ortho(q5["3"], r11["2"], horiz_first=False)
    sb.wire_ortho(r11["2"], q4["1"], horiz_first=True)
    sb.junction(r11["2"])

    r9 = sb.place("Device:R", "R9", "20k 1%", 91.44, 259.08, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    r10 = sb.place("Device:R", "R10", "20k 1%", 91.44, 270.51, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    c7 = sb.place("Device:C", "C7", "100nF", 109.22, 270.51, footprint="Capacitor_SMD:C_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire_ortho(q4["3"], r9["1"], horiz_first=True)
    sb.wire(r9["2"], r10["1"])
    sb.wire_ortho(r9["2"], c7["1"], horiz_first=True)
    sb.junction(r9["2"])
    sb.stub_label(c7["1"], 7.62, "VBAT_ADC")
    sb.junction(c7["1"])
    sb.pwr("GND", r10["2"], stub_dy=2.54)
    sb.pwr("GND", c7["2"], stub_dy=2.54)

    # =========================================================================
    # SECTION 3 (Center): ESP32-S3-WROOM-1-N16R8 Core, Decoupling, RST & BOOT
    # =========================================================================
    sb.section_box("3. ESP32-S3-WROOM-1-N16R8 Core (16MB/8MB PSRAM)", 157.48, 15.24, 266.70, 175.26)

    u1 = sb.place(
        "RF_Module:ESP32-S3-WROOM-1", "U1", "ESP32-S3-WROOM-1-N16R8",
        210.82, 91.44, footprint="RF_Module:ESP32-S3-WROOM-1",
        ref_offset=(-12.7, -30.48), val_offset=(12.7, -30.48),
    )
    sb.pwr("+3V3", u1["2"], stub_dy=-5.08)
    sb.pwr("GND", u1["1"], stub_dy=5.08)

    c8 = sb.place("Device:C", "C8", "10uF", 228.60, 58.42, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    c9 = sb.place("Device:C", "C9", "100nF", 243.84, 58.42, footprint="Capacitor_SMD:C_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.pwr("+3V3", c8["1"], stub_dy=-2.54)
    sb.pwr("+3V3", c9["1"], stub_dy=-2.54)
    sb.pwr("GND", c8["2"], stub_dy=2.54)
    sb.pwr("GND", c9["2"], stub_dy=2.54)

    # EN RC Delay + SW1 (RST) + SW2 (BOOT)
    r12 = sb.place("Device:R", "R12", "10k", 180.34, 55.88, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(-4.0, -1.27), val_offset=(-4.0, 1.27))
    sb.pwr("+3V3", r12["1"], stub_dy=-2.54)
    en_node = (180.34, u1["3"][1])
    sb.wire(r12["2"], en_node)
    sb.wire(en_node, u1["3"])
    c10 = sb.place("Device:C", "C10", "1uF", 180.34, 76.20, footprint="Capacitor_SMD:C_0603_1608Metric", ref_offset=(-4.0, -1.27), val_offset=(-4.0, 1.27))
    sb.wire(en_node, c10["1"])
    sb.junction(en_node)
    sb.pwr("GND", c10["2"], stub_dy=2.54)
    sw1 = sb.place("Switch:SW_Push", "SW1", "RST", 167.64, 68.58, footprint="Button_Switch_SMD:SW_SPST_TL3342", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.wire(sw1["2"], en_node)
    sb.pwr("GND", sw1["1"], stub_dy=5.08)

    sw2 = sb.place("Switch:SW_Push", "SW2", "BOOT", 167.64, 149.86, footprint="Button_Switch_SMD:SW_SPST_TL3342", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    r13 = sb.place("Device:R", "R13", "10k", 180.34, 142.24, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.pwr("+3V3", r13["1"], stub_dy=-2.54)
    sb.wire_ortho(sw2["2"], r13["2"], horiz_first=True)
    sb.stub_label(r13["2"], 5.08, "GPIO0_BOOT")
    sb.junction(r13["2"])
    sb.pwr("GND", sw2["1"], stub_dy=5.08)

    left_nets = {
        "27": "GPIO0_BOOT",
        "39": "VBAT_ADC",
        "38": "BAT_MEAS_EN",
        "4":  "BOOST_5V_EN",
        "5":  "CHG_STAT",
        "6":  "GPIO6",
        "7":  "GPIO7",
        "12": "I2C_SDA",
        "17": "EPD_DC",
        "18": "EPD_CS",
        "19": "EPD_MOSI",
        "20": "EPD_SCK",
        "21": "EPD_BUSY",
        "22": "EPD_RST",
        "8":  "GPIO15",
        "9":  "GPIO16",
    }
    for pnum, net in left_nets.items():
        sb.stub_label(u1[pnum], -10.16, net)
    sb.no_connect(u1["15"])  # IO3 strapping

    right_nets = {
        "37": "UART0_TX",
        "36": "UART0_RX",
        "10": "GPIO17",
        "11": "I2C_SCL",
        "13": "USB_D-",
        "14": "USB_D+",
        "23": "EPD_PWR_EN",
        "31": "GPIO38",
        "32": "TFT_BL",
        "33": "TFT_CS",
        "34": "TFT_DC",
        "35": "TFT_RST",
        "24": "GPIO47",
        "25": "GPIO48",
    }
    for pnum, net in right_nets.items():
        sb.stub_label(u1[pnum], 10.16, net)

    # Octal PSRAM reserved pins (IO35/36/37) + Strapping IO45/46
    for reserved in ("28", "29", "30", "26", "16"):
        sb.no_connect(u1[reserved])

    # =========================================================================
    # SECTION 4 (Top-Right): 24-Pin 0.5mm E-Paper FPC + HV Boost + RESE Switch
    # =========================================================================
    sb.section_box("4. 24-Pin E-Paper FPC (J3), HV Boost & RESE Switch", 274.32, 15.24, 403.86, 175.26)

    # High-side +3V3_EPD power switch (Q3 AO3401A)
    q3 = sb.place("Transistor_FET:AO3401A", "Q3", "AO3401A", 297.18, 43.18, angle=180, footprint="Package_TO_SOT_SMD:SOT-23", ref_offset=(0, -6.35), val_offset=(0, 6.35))
    sb.pwr("+3V3", q3["2"], stub_dy=-2.54)
    r14 = sb.place("Device:R", "R14", "100k", 312.42, 38.10, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.pwr("+3V3", r14["1"], stub_dy=-2.54)
    sb.wire_ortho(q3["1"], r14["2"], horiz_first=True)
    sb.stub_label(r14["2"], 5.08, "EPD_PWR_EN")
    sb.junction(r14["2"])
    sb.stub_label(q3["3"], -7.62, "EPD_3V3")

    # J3: 24-pin 0.5mm FPC Connector
    j3 = sb.place(
        "Connector_Generic:Conn_01x24", "J3", "FPC_24P_0.5mm_EPD",
        388.62, 76.20, footprint="Connector_FFC-FPC:Hirose_FH12-24S-0.5SH_1x24-1MP_P0.50mm_Horizontal",
        ref_offset=(2.54, -33.02), val_offset=(2.54, 33.02),
    )
    for nc_pin in ("1", "6", "7", "19"):
        sb.no_connect(j3[nc_pin])
    sb.pwr("GND", j3["8"], stub_dx=-7.62, stub_dy=2.54)   # BS1=GND (4-wire SPI)
    sb.pwr("GND", j3["17"], stub_dx=-7.62, stub_dy=2.54)  # VSS=GND

    epd_sigs = {
        "2":  ("EPD_GDR", True),
        "3":  ("EPD_RESE", True),
        "4":  ("EPD_VGL", False),
        "5":  ("EPD_VGH", False),
        "9":  ("EPD_BUSY", True),
        "10": ("EPD_RST", True),
        "11": ("EPD_DC", True),
        "12": ("EPD_CS", True),
        "13": ("EPD_SCK", True),
        "14": ("EPD_MOSI", True),
        "15": ("EPD_3V3", True),
        "16": ("EPD_3V3", True),
        "18": ("EPD_VDD1V8", False),
        "20": ("EPD_VSH1", False),
        "21": ("EPD_PREVGH", True),
        "22": ("EPD_VSL", False),
        "23": ("EPD_PREVGL", True),
        "24": ("EPD_VCOM", False),
    }
    for pnum, (net, is_glob) in epd_sigs.items():
        sb.stub_label(j3[pnum], -10.16, net, global_lbl=is_glob)

    # Clean EPD HV/Rail Decoupling Cap Bank at bottom of Section 4 (no wires crossing J3!)
    cap_bank = [
        ("C11", "1uF/50V", "EPD_VGL"),
        ("C12", "1uF/50V", "EPD_VGH"),
        ("C13", "1uF/10V", "EPD_VDD1V8"),
        ("C14", "1uF/25V", "EPD_VSH1"),
        ("C15", "1uF/25V", "EPD_VSL"),
        ("C16", "1uF/25V", "EPD_VCOM"),
    ]
    for idx, (cref, cval, net) in enumerate(cap_bank):
        cx = 284.48 + idx * 19.05
        cy = 160.02
        cap = sb.place("Device:C", cref, cval, cx, cy, footprint="Capacitor_SMD:C_0603_1608Metric", ref_offset=(2.0, -1.27), val_offset=(2.0, 1.27))
        sb.stub_label(cap["1"], -2.54, net, global_lbl=False)
        sb.pwr("GND", cap["2"], stub_dy=2.54)

    # EPD Boost Inductor L3=47uH + Q2 AO3400A + SW4 RESE (0.47R / 3.0R) + D2/D3/D4 MBR0530 Charge Pump
    l3 = sb.place("Device:L", "L3", "47uH", 292.10, 71.12, angle=90, footprint="Inductor_SMD:L_Sunlord_SWPA4020S", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.stub_label(l3["1"], -5.08, "EPD_3V3")
    q2 = sb.place("Transistor_FET:AO3400A", "Q2", "AO3400A", 307.34, 88.90, footprint="Package_TO_SOT_SMD:SOT-23", ref_offset=(-5.0, -5.08), val_offset=(-5.0, 5.08))
    sb.wire_ortho(l3["2"], q2["3"], horiz_first=True)

    q2_g_tap = (q2["1"][0] - 2.54, q2["1"][1])
    sb.wire(q2["1"], q2_g_tap)
    sb.stub_label(q2_g_tap, -5.08, "EPD_GDR")
    r15 = sb.place("Device:R", "R15", "10k", q2_g_tap[0], 99.06, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(-4.0, -1.27), val_offset=(-4.0, 1.27))
    sb.wire(q2_g_tap, r15["1"])
    sb.junction(q2_g_tap)
    sb.pwr("GND", r15["2"], stub_dy=2.54)

    # RESE 2-bit DIP Switch SW4 selecting 0.47R or 3.0R
    sw4 = sb.place("Switch:SW_DIP_x02", "SW4", "RESE_0R47_3R", 309.88, 127.00, footprint="Button_Switch_SMD:SW_DIP_SPSTx02_Slide_6.7x6.64mm_W8.61mm_P2.54mm_LowProfile", ref_offset=(0, -6.35), val_offset=(0, 6.35))
    sb.wire_ortho(q2["2"], sw4["1"], horiz_first=False)
    sb.wire(sw4["1"], sw4["2"])
    sb.junction(sw4["1"])
    sb.stub_label(sw4["2"], -7.62, "EPD_RESE")
    r16 = sb.place("Device:R", "R16", "0.47R 1%", 327.66, 134.62, footprint="Resistor_SMD:R_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    r17 = sb.place("Device:R", "R17", "3.0R 1%", 342.90, 134.62, footprint="Resistor_SMD:R_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire_ortho(sw4["4"], r16["1"], horiz_first=True)
    sb.wire_ortho(sw4["3"], r17["1"], horiz_first=True)
    sb.pwr("GND", r16["2"], stub_dy=2.54)
    sb.pwr("GND", r17["2"], stub_dy=2.54)

    # Positive & Negative Charge Pump D2, D3, D4 (MBR0530) + C17, C18, C19
    d2 = sb.place("Device:D_Schottky", "D2", "MBR0530", 327.66, 71.12, angle=180, footprint="Diode_SMD:D_SOD-123", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sw_epd_node = (q2["3"][0], 71.12)
    sb.wire(sw_epd_node, d2["2"])
    sb.junction(sw_epd_node)
    sb.stub_label(d2["1"], 5.08, "EPD_PREVGH")
    c17 = sb.place("Device:C", "C17", "4.7uF/25V", 335.28, 83.82, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire_ortho(d2["1"], c17["1"], horiz_first=True)
    sb.junction(d2["1"])
    sb.pwr("GND", c17["2"], stub_dy=2.54)

    # Negative charge pump: Q2.D -> C18 -> node -> D3(K->GND) & D4(K->A->PREVGL)
    c18 = sb.place("Device:C", "C18", "4.7uF/25V", 322.58, 96.52, angle=90, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.wire_ortho(q2["3"], c18["1"], horiz_first=False)
    sb.junction(q2["3"])
    d3 = sb.place("Device:D_Schottky", "D3", "MBR0530", 332.74, 106.68, angle=90, footprint="Diode_SMD:D_SOD-123", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    d4 = sb.place("Device:D_Schottky", "D4", "MBR0530", 342.90, 96.52, angle=0, footprint="Diode_SMD:D_SOD-123", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    neg_pump_node = (332.74, 96.52)
    sb.wire(c18["2"], neg_pump_node)
    sb.wire(neg_pump_node, d3["1"])
    sb.wire(neg_pump_node, d4["1"])  # D4 Cathode (1) on left, Anode (2) on right -> negative output!
    sb.junction(neg_pump_node)
    sb.pwr("GND", d3["2"], stub_dy=2.54)
    sb.stub_label(d4["2"], 5.08, "EPD_PREVGL")
    c19 = sb.place("Device:C", "C19", "4.7uF/25V", 350.52, 109.22, footprint="Capacitor_SMD:C_0805_2012Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.wire_ortho(d4["2"], c19["1"], horiz_first=True)
    sb.junction(d4["2"])
    sb.pwr("GND", c19["2"], stub_dy=2.54)

    # =========================================================================
    # SECTION 5 (Bottom-Right): Universal Accessories (Qwiic I2C, SPI TFT, GPIO, Mounts)
    # =========================================================================
    sb.section_box("5. Universal Interfaces: Qwiic I2C (J5), SPI TFT (J4), GPIO (J7) & Mounts", 157.48, 182.88, 403.86, 279.40)

    j5 = sb.place(
        "Connector_Generic:Conn_01x04", "J5", "QWIIC_SH1.0_I2C",
        193.04, 213.36, footprint="Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal",
        ref_offset=(0, -7.62), val_offset=(0, 10.16),
    )
    sb.pwr("GND", j5["1"], stub_dx=-5.08, stub_dy=2.54)
    sb.pwr("+3V3", j5["2"], stub_dx=-10.16, stub_dy=-5.08)
    sb.stub_label(j5["3"], -10.16, "I2C_SDA")
    sb.stub_label(j5["4"], -10.16, "I2C_SCL")

    r18 = sb.place("Device:R", "R18", "4.7k", 213.36, 208.28, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    r19 = sb.place("Device:R", "R19", "4.7k", 228.60, 208.28, footprint="Resistor_SMD:R_0603_1608Metric", ref_offset=(2.5, -1.27), val_offset=(2.5, 1.27))
    sb.pwr("+3V3", r18["1"], stub_dy=-2.54)
    sb.pwr("+3V3", r19["1"], stub_dy=-2.54)
    sb.stub_label(r18["2"], 5.08, "I2C_SDA")
    sb.stub_label(r19["2"], 5.08, "I2C_SCL")

    j4 = sb.place(
        "Connector_Generic:Conn_01x08", "J4", "SPI_TFT_8P",
        276.86, 215.90, footprint="Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
        ref_offset=(0, -12.7), val_offset=(0, 15.24),
    )
    sb.pwr("GND", j4["1"], stub_dx=-5.08, stub_dy=2.54)
    sb.pwr("+3V3", j4["2"], stub_dx=-10.16, stub_dy=-5.08)
    for pnum, net in [("3", "EPD_SCK"), ("4", "EPD_MOSI"), ("5", "TFT_RST"), ("6", "TFT_DC"), ("7", "TFT_CS"), ("8", "TFT_BL")]:
        sb.stub_label(j4[pnum], -10.16, net)

    j7 = sb.place(
        "Connector_Generic:Conn_01x14", "J7", "GPIO_DEBUG_14P",
        335.28, 226.06, footprint="Connector_PinHeader_2.54mm:PinHeader_1x14_P2.54mm_Vertical",
        ref_offset=(0, -20.32), val_offset=(0, 22.86),
    )
    sb.pwr("+5V", j7["1"], stub_dx=-10.16, stub_dy=-7.62)
    sb.pwr("+3V3", j7["2"], stub_dx=-5.08, stub_dy=-5.08)
    sb.pwr("GND", j7["3"], stub_dx=-5.08, stub_dy=2.54)
    for pnum, net in [
        ("4", "UART0_TX"), ("5", "UART0_RX"), ("6", "GPIO6"), ("7", "GPIO7"),
        ("8", "GPIO15"), ("9", "GPIO16"), ("10", "GPIO17"), ("11", "GPIO38"),
        ("12", "GPIO47"), ("13", "GPIO48"), ("14", "I2C_SDA"),
    ]:
        sb.stub_label(j7[pnum], -10.16, net)

    # 4x M2.5 Mounting Holes (MH1..MH4)
    for idx in range(1, 5):
        sb.place(
            "Mechanical:MountingHole", f"MH{idx}", "M2.5",
            365.76 + (idx - 1) * 10.16, 210.82,
            footprint="MountingHole:MountingHole_2.7mm_M2.5",
            ref_offset=(0, -3.81), val_offset=(0, 3.81),
        )

    return sb.sch


if __name__ == "__main__":
    sch = build_schematic()
    sch.to_file(str(OUT_SCH))
    print(f"Wrote {OUT_SCH} ({OUT_SCH.stat().st_size} bytes)")
