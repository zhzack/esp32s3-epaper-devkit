#!/usr/bin/env python3
"""
Generate a 100% offline, single-file Interactive Soldering Helper (iBOM)
for ESP32-S3 Universal Display & Debug DevKit Rev2.0.

Reads:
  - lceda_native_rev2/bom_rev2_jlcpcb.csv
  - lceda_native_rev2/cpl_rev2_jlcpcb.csv
  - lceda_native_rev2/pcb_2d_preview.png

Writes:
  - lceda_native_rev2/rev2_ibom_soldering_helper.html
"""
import base64
import csv
import io
import json
from pathlib import Path
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
BOM_CSV = BASE_DIR / "bom_rev2_jlcpcb.csv"
CPL_CSV = BASE_DIR / "cpl_rev2_jlcpcb.csv"
PCB_PNG = BASE_DIR / "pcb_2d_preview.png"
OUT_HTML = BASE_DIR / "rev2_ibom_soldering_helper.html"

# Calibrated exact board outline in pcb_2d_preview.png (2160x1780)
# Board is 100.0 x 95.0 mm -> x=[455..1705] (w=1250 -> 12.50 px/mm), y=[296..1484] (h=1188 -> 12.505 px/mm)
BOARD_X0, BOARD_Y0, BOARD_X1, BOARD_Y1 = 455, 296, 1705, 1484
CROP_PAD = 24
BOARD_W_MM = 100.0
BOARD_H_MM = 95.0


def read_tab_csv(path: Path):
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    delim = "\t" if "\t" in lines[0] else ","
    return list(csv.DictReader(lines, delimiter=delim))


def mm_to_crop_px(x_mm: float, y_mm: float):
    board_w_px = BOARD_X1 - BOARD_X0
    board_h_px = BOARD_Y1 - BOARD_Y0
    px_x = CROP_PAD + (x_mm / BOARD_W_MM) * board_w_px
    # PCB Y=0 is at bottom edge (BOARD_Y1), Y=95 is at top edge (BOARD_Y0)
    px_y = CROP_PAD + ((BOARD_H_MM - y_mm) / BOARD_H_MM) * board_h_px
    return round(px_x, 1), round(px_y, 1)


POLARITY_NOTES = {
    "U1": "ESP32-S3 模组：PCB 天线朝右伸出禁铺铜区，红点为 Pin1 (GND)",
    "U2": "TP4056 (ESOP-8)：缺口/圆点朝左下方（红点=Pin1 TEMP），底部有散热焊盘需上锡",
    "U3": "SY8089AAAC (SOT-23-5)：丝印 KV，注意 3 脚侧与 2 脚侧防装反，红点=Pin1",
    "U4": "MT3608 (SOT-23-6, 5V升压)：丝印 B628，红点=Pin1 (SW) 在左下",
    "U7": "MT3608 (SOT-23-6, RGB背光升压)：丝印 B628，红点=Pin1 (SW) 在左下",
    "U5": "USBLC6-2SC6 (SOT-23-6, USB1 ESD)：圆点/斜边对准红点 Pin1",
    "U6": "USBLC6-2SC6 (SOT-23-6, USB2 ESD)：圆点/斜边对准红点 Pin1",
    "U8": "CH343P (TQFN-16)：⚠️ 3×3mm 密脚+底部散热盘！圆点对准红点 Pin1，务必薄刷低温锡膏",
    "U9": "UMH3N (SC-70-6)：丝印 H3，圆点对准红点 Pin1",
    "Q1": "AO3401A (SOT-23 P-MOS)：单脚朝上、双脚朝下，丝印防混淆",
    "Q2": "AO3400A (SOT-23 N-MOS)：注意别与 AO3401A 混贴！",
    "Q3": "AO3401A (SOT-23 P-MOS, EPD 开关)：注意别与 AO3400A 混贴！",
    "D1": "SS34 (SMA)：⚠️ 白色竖杠（阴极 K）朝左对准丝印横杠（红点侧）",
    "D6": "SS34 (SMA)：⚠️ 白色竖杠（阴极 K）对准红点/丝印阴极标记",
    "D7": "SS34 (SMA)：⚠️ 白色竖杠（阴极 K）对准红点/丝印阴极标记",
    "D8": "SS34 (SMA)：⚠️ 白色竖杠（阴极 K）对准红点/丝印阴极标记",
    "D9": "SS34 (SMA)：⚠️ 白色竖杠（阴极 K）对准红点/丝印阴极标记",
    "D2": "MBR0530 (SOD-123)：⚠️ 白色阴极杠朝右对准红点/丝印 K 端（电荷泵方向错会无高压）",
    "D3": "MBR0530 (SOD-123)：⚠️ 白色阴极杠朝右对准红点/丝印 K 端",
    "D4": "MBR0530 (SOD-123)：⚠️ 白色阴极杠朝右对准红点/丝印 K 端",
    "D5": "SMBJ5.0A (SMB 单向 TVS)：⚠️ 白色阴极杠朝左对准红点（接 +5V 正极），焊反会短路！",
    "LED1": "0603 红灯 (CHG)：⚠️ 【左负右正】背面绿点/绿色T字箭头指向左边（朝向 Type-C 一侧）",
    "LED2": "0603 绿灯 (DONE)：⚠️ 【左负右正】背面绿点/绿色T字箭头指向左边",
    "LED3": "0603 绿灯 (+3V3)：⚠️ 【左负右正】背面绿点/绿色T字箭头指向左边",
    "LED4": "0603 黄灯 (+5V)：⚠️ 【左负右正】背面绿点/绿色T字箭头指向左边",
    "LED5": "0603 蓝灯 (UART ACT)：⚠️ 【左负右正】背面绿点/绿色T字箭头指向左边",
    "LED6": "WS2812B-2020：⚠️ 缺角位对准丝印/红点 Pin1，138℃ 低温快焊防爆灯！",
    "J1": "TYPE-C-31-M-12 (Native USB)：开口朝左，先贴片再烙铁补焊 4 个插板外壳脚",
    "J8": "TYPE-C-31-M-12 (CH343P UART)：开口朝左，补焊 4 个插板外壳脚",
    "J3": "FPC-05F-24PH20 (墨水屏)：⚠️ 0.5mm 翻盖下接，排线入口朝上边，控温 ≤185℃防翻盖变形",
    "J9": "FPC-05F-12PH20 (QSPI 屏)：⚠️ 0.5mm 翻盖下接，排线入口朝上边",
    "J11": "FPC-05F-40PH20 (RGB40 屏)：⚠️ 0.5mm 翻盖下接，排线入口朝下边",
    "J14": "FPC-05F-6PH20 (电容触摸)：⚠️ 0.5mm 翻盖下接，排线入口朝上边",
    "J10": "TF-01A 卡座：卡槽开口朝上边，轻放防锡珠短接",
    "J5": "SH1.0-4P (Qwiic I2C)：插口朝上边，低温回流",
    "J2": "PH2.0-2P 锂电座（最后手焊）：⚠️ 红点 Pin1（下方）= VBAT(+)，上方 Pin2 = GND(-)，插电池前必测线序！",
    "J18": "PH2.0-4P (Grove I2C，最后手焊)：开口朝右边",
    "SW3": "K3-1296S-E1 侧拨开关（最后手焊）：拨柄朝左伸出板边，补焊 4 个固定脚",
    "SW4": "DS-02R 2位拨码（最后手焊）：1 档 = 0.47Ω（常用小屏），2 档 = 3Ω（大屏/三色屏）",
    "J12": "RGB40 背光使能跳线（最后手焊）：⚠️ 平时不要插跳线帽！仅接 40P RGB 屏时短接",
}


def classify_stage(des: str, fp: str, smd_flag: str):
    """Return (stage_id, stage_label) for recommended assembly order."""
    prefix = "".join(c for c in des if c.isalpha())
    # Stage 4: Through-hole hand-soldering (LAST!)
    if prefix in ("J", "SW") and (
        des in ("J2", "J18", "SW3", "SW4")
        or fp.startswith("CONN-TH")
        or fp.startswith("HDR-TH")
        or fp.startswith("SW-TH")
    ):
        return 4, "4. 最后烙铁手焊直插件"
    # Stage 3: Precision SMD connectors & ESP32 module (reflow together with SMD, place carefully)
    if des in ("U1", "J1", "J8", "J3", "J9", "J11", "J14", "J10"):
        return 3, "3. 精密 SMD 座 & 主控模组"
    # Stage 1: Low-profile passive SMDs & LEDs (place first on paste!)
    if prefix in ("R", "C", "F", "LED"):
        return 1, "1. 贴片阻容 / PTC / LED"
    # Stage 2: ICs, MOSFETs, Diodes, Inductors, SMD Switches, SH1.0
    return 2, "2. 贴片芯片 / MOS / 二极管 / 电感"


def build():
    bom_rows = read_tab_csv(BOM_CSV)
    cpl_rows = read_tab_csv(CPL_CSV)

    # Map designator -> BOM metadata
    bom_by_des = {}
    for idx, b in enumerate(bom_rows, start=1):
        lcsc = (b.get("Supplier Part") or "").strip()
        mfr_part = (b.get("Manufacturer Part") or "").strip()
        val = (b.get("Value") or "").strip()
        comment = (b.get("Comment") or "").strip()
        fp = (b.get("Footprint") or "").strip()
        display_val = val or comment or mfr_part
        for d in [x.strip() for x in b["Designator"].split(",") if x.strip()]:
            bom_by_des[d] = {
                "bom_no": idx,
                "lcsc": lcsc,
                "mfr_part": mfr_part,
                "display_val": display_val,
                "comment": comment,
                "bom_fp": fp,
                "bom_qty": int(b["Quantity"]),
            }

    # Build enriched parts list
    parts = []
    for c in cpl_rows:
        des = c["Designator"].strip()
        x_mm = float(c["Mid X"].replace("mm", "").strip())
        y_mm = float(c["Mid Y"].replace("mm", "").strip())
        pad_x_mm = float(c["Pad X"].replace("mm", "").strip())
        pad_y_mm = float(c["Pad Y"].replace("mm", "").strip())
        rot = float(c["Rotation"].strip() or "0")
        fp = c["Footprint"].strip()
        smd = c["SMD"].strip()
        ds_url = (c.get("Datasheet") or "").strip()
        bm = bom_by_des.get(des, {})

        px, py = mm_to_crop_px(x_mm, y_mm)
        p1x, p1y = mm_to_crop_px(pad_x_mm, pad_y_mm)
        stage_id, stage_label = classify_stage(des, fp, smd)
        pol_note = POLARITY_NOTES.get(des, "")
        is_polarized = bool(pol_note)

        # Clean human label
        val_txt = bm.get("display_val") or c.get("Value") or c.get("Comment") or c.get("Device")
        if des == "U1":
            val_txt = "ESP32-S3-WROOM-1-N16R8"
        elif des == "LED1":
            val_txt = "0603 红色 LED (CHG)"
        elif des in ("LED2", "LED3"):
            val_txt = "0603 绿色 LED (DONE/3V3)"
        elif des == "LED4":
            val_txt = "0603 黄色 LED (5V)"
        elif des == "LED5":
            val_txt = "0603 蓝色 LED (UART)"
        elif val_txt == "CC0603KRX7R9BB104":
            val_txt = "100nF (104) 50V"
        elif val_txt == "0603WAF1003T5E":
            val_txt = "100kΩ 1%"

        parts.append({
            "des": des,
            "val": val_txt,
            "mfr": bm.get("mfr_part", c.get("Device", "")),
            "fp": fp,
            "lcsc": bm.get("lcsc", ""),
            "x_mm": round(x_mm, 2),
            "y_mm": round(y_mm, 2),
            "px": px,
            "py": py,
            "p1x": p1x,
            "p1y": p1y,
            "rot": rot,
            "stage": stage_id,
            "stage_label": stage_label,
            "pol": is_polarized,
            "note": pol_note,
            "ds": ds_url,
        })

    # Group BOM rows for table
    groups_map = {}
    for p in parts:
        gkey = f"{p['stage']}|{p['lcsc']}|{p['val']}|{p['fp']}"
        if gkey not in groups_map:
            groups_map[gkey] = {
                "id": gkey,
                "stage": p["stage"],
                "stage_label": p["stage_label"],
                "val": p["val"],
                "mfr": p["mfr"],
                "fp": p["fp"],
                "lcsc": p["lcsc"],
                "pol": p["pol"],
                "note": p["note"],
                "ds": p["ds"],
                "designators": [],
            }
        groups_map[gkey]["designators"].append(p["des"])
        if p["pol"]:
            groups_map[gkey]["pol"] = True
        if p["note"] and not groups_map[gkey]["note"]:
            groups_map[gkey]["note"] = p["note"]

    # Sort groups by stage, then designator prefix/number
    def sort_key(g):
        first = g["designators"][0]
        pref = "".join(c for c in first if c.isalpha())
        num = int("".join(c for c in first if c.isdigit()) or "0")
        return (g["stage"], pref, num)

    groups = sorted(groups_map.values(), key=sort_key)

    # Crop & encode pcb_2d_preview.png cleanly as inline base64 PNG
    img = Image.open(PCB_PNG).convert("RGB")
    crop_box = (
        BOARD_X0 - CROP_PAD,
        BOARD_Y0 - CROP_PAD,
        BOARD_X1 + CROP_PAD,
        BOARD_Y1 + CROP_PAD,
    )
    cropped = img.crop(crop_box)
    img_w, img_h = cropped.size
    buf = io.BytesIO()
    cropped.save(buf, format="JPEG", quality=92, optimize=True)
    img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    # Build interactive bring-up & short-circuit troubleshooting steps with exact physical probe coordinates!
    def pt_mm(x_mm: float, y_mm: float, label: str, kind: str = "red"):
        px, py = mm_to_crop_px(x_mm, y_mm)
        return {"x_mm": x_mm, "y_mm": y_mm, "px": px, "py": py, "label": label, "kind": kind}

    test_steps = [
        # Phase 0: Existing-parts substitutions & safety pre-check
        {
            "id": "t0_1", "phase": "阶段 0 · 现有器件平替与防烧核对（上电前必看）",
            "title": "0-1. 3.3V 降压反馈电阻平替（R5=4.7kΩ，R6=1kΩ）",
            "badge": "必改", "level": "warn",
            "refs": ["R5", "R6", "U3", "L1"],
            "probes": [pt_mm(31.25, 37.5, "R5 改 4.7kΩ", "hot"), pt_mm(35.25, 37.5, "R6 改 1kΩ", "hot")],
            "meter": "核对丝印", "expect": "R5 丝印 472/4701，R6 丝印 102/1001 → 输出 3.42V",
            "detail": "缺 22.1kΩ 时切勿空焊 R6！改用现有料 R5=4.7kΩ + R6=1kΩ（单颗直焊），输出 0.6×(1+4.7/1)=3.42V，安全覆盖 ESP32-S3 与全部外设。"
        },
        {
            "id": "t0_2", "phase": "阶段 0 · 现有器件平替与防烧核对（上电前必看）",
            "title": "0-2. 5V 升压暂不启用（R7 + U4 + L2 三件同时空焊！）",
            "badge": "防烧", "level": "danger",
            "refs": ["R7", "U4", "L2"],
            "probes": [pt_mm(30.5, 56.0, "R7 空焊", "hot"), pt_mm(30.5, 51.5, "U4 务必空焊", "hot"), pt_mm(36.0, 51.5, "L2 务必空焊", "hot")],
            "meter": "目检空焊", "expect": "R7、U4、L2 均未上锡/未贴装",
            "detail": "⚠️ 缺 R7(73.2kΩ) 时绝不能焊上 U4+L2 通电，否则失控升压会瞬间烧毁 C6 和 D5！空焊这 3 颗完全不影响 3.3V 系统及所有屏幕测试。"
        },
        {
            "id": "t0_3", "phase": "阶段 0 · 现有器件平替与防烧核对（上电前必看）",
            "title": "0-3. 充电电阻 R3 处理 & J12 跳线帽保持拔掉",
            "badge": "必查", "level": "warn",
            "refs": ["R3", "J12", "LED1", "LED2", "LED3", "LED4", "LED5"],
            "probes": [pt_mm(15.25, 48.0, "R3 空焊或2×4.7k叠焊", "hot"), pt_mm(77.5, 24.0, "J12 保持断开!", "hot")],
            "meter": "目检核对", "expect": "暂不插电池可空焊 R3；J12 跳线帽拔掉；LED1~5 全部左负右正",
            "detail": "不插锂电池时 R3 空焊零风险（要充电可 2 颗 4.7kΩ 叠焊并联得 510mA，或单颗 4.7kΩ 得 255mA）。未接 40P RGB 屏时务必拔掉 J12。"
        },

        # Phase 1: Unpowered 4-rail resistance tests (Exact Black & Red probe spots!)
        {
            "id": "t1_1", "phase": "阶段 1 · 不上电 · 4 路电源对地电阻测试（万用表 200Ω/2kΩ 档）",
            "title": "1-1. 测 +3V3 对 GND 阻值（最关键！）",
            "badge": "必测", "level": "info",
            "refs": ["J25", "J26"],
            "probes": [pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"), pt_mm(62.5, 19.5, "红笔 +3V3 (J26)", "red")],
            "meter": "电阻档 200Ω / 2kΩ（停留 2 秒）", "expect": "稳定 > 300Ω ~ 数kΩ（刚碰会因 65uF 电容闪响属正常；稳定 < 5Ω 才是死短路！）",
            "detail": "黑表笔顶住 J25 (12xGND) 任意一孔，红表笔顶住 J26 (6x3V3) 任意一孔。若稳定读数 < 5Ω，立刻进入「阶段 2」逐项排查 +3V3 短路高危点！"
        },
        {
            "id": "t1_2", "phase": "阶段 1 · 不上电 · 4 路电源对地电阻测试（万用表 200Ω/2kΩ 档）",
            "title": "1-2. 测 VBUS 对 GND 阻值（J27 最左第 1 孔）",
            "badge": "必测", "level": "info",
            "refs": ["J25", "J27"],
            "probes": [pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"), pt_mm(42.2, 27.0, "红笔 VBUS (J27-1方孔)", "red")],
            "meter": "电阻档 2kΩ", "expect": "稳定 > 1kΩ（不能 < 10Ω）",
            "detail": "黑表笔接 J25，红表笔扎 J27 (PWR TAP) 最左边第 1 个方孔。若此处短路，重点查 J1/J8 Type-C、U5/U6 ESD、D7/D8、U2(TP4056) 和 C1。"
        },
        {
            "id": "t1_3", "phase": "阶段 1 · 不上电 · 4 路电源对地电阻测试（万用表 200Ω/2kΩ 档）",
            "title": "1-3. 测 VBAT 对 GND 阻值（J27 左数第 2 孔）",
            "badge": "必测", "level": "info",
            "refs": ["J25", "J27"],
            "probes": [pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"), pt_mm(44.7, 27.0, "红笔 VBAT (J27-2)", "red")],
            "meter": "电阻档 2kΩ", "expect": "稳定 > 1kΩ（不能 < 10Ω）",
            "detail": "黑表笔接 J25，红表笔扎 J27 左数第 2 孔。若此处短路，重点查 J2 电池座、U2 第 5 脚、Q1 (AO3401A) 和 R9/R10。"
        },
        {
            "id": "t1_4", "phase": "阶段 1 · 不上电 · 4 路电源对地电阻测试（万用表 200Ω/2kΩ 档）",
            "title": "1-4. 测 VSYS 对 GND 阻值（J27 左数第 3 孔）",
            "badge": "必测", "level": "info",
            "refs": ["J25", "J27"],
            "probes": [pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"), pt_mm(47.3, 27.0, "红笔 VSYS (J27-3)", "red")],
            "meter": "电阻档 2kΩ", "expect": "稳定 > 500Ω（不能 < 10Ω）",
            "detail": "黑表笔接 J25，红表笔扎 J27 左数第 3 孔。若此处短路，重点查 SW3 拨动开关、C3(10uF)、U3(SY8089) 输入脚和 U7(RGB背光升压)。"
        },

        # Phase 2: Exact +3V3 <-> GND Short-Circuit Hotspots (Ranked by probability!)
        {
            "id": "t2_1", "phase": "阶段 2 · +3V3 ↔ GND 死短路逐点定位（按连锡概率排序）",
            "title": "2-1. [高危 #1] J11 (40P RGB565 FPC) 上侧最左第 3-4-5 脚",
            "badge": "最高危", "level": "danger",
            "refs": ["J11"],
            "probes": [pt_mm(68.5, 7.3, "查 J11 上侧最左 3-4-5 脚!", "hot")],
            "meter": "手机微距目检 + 烙铁助焊剂拖清", "expect": "3脚(GND)—4脚(+3V3)—5脚(GND) 之间完全无锡桥",
            "detail": "J11 第 4 脚(+3V3) 左右紧贴全是 GND，0.5mm 细间距低温锡膏极易桥连！手机微距放大右下角 J11 上排最左侧 5 根脚，有连锡上助焊剂用刀头一拖即开。"
        },
        {
            "id": "t2_2", "phase": "阶段 2 · +3V3 ↔ GND 死短路逐点定位（按连锡概率排序）",
            "title": "2-2. [高危 #2] J14 (6P 触摸) & J9 (12P QSPI) 下侧最右 2 脚",
            "badge": "最高危", "level": "danger",
            "refs": ["J14", "J9"],
            "probes": [pt_mm(34.5, 88.7, "J14 下侧最右 1-2 脚", "hot"), pt_mm(47.0, 88.7, "J9 下侧最右 1-2 脚", "hot")],
            "meter": "手机微距目检 + 烙铁拖清", "expect": "两座子下排最右侧 2 根针脚无锡桥",
            "detail": "⚠️ 顶部座子旋转了 180°，1脚与2脚都在下排【最右侧】！J14 最右 1(+3V3)-2(GND)、J9 最右 1(GND)-2(+3V3) 均为 0.5mm 紧挨，务必微距检查。"
        },
        {
            "id": "t2_3", "phase": "阶段 2 · +3V3 ↔ GND 死短路逐点定位（按连锡概率排序）",
            "title": "2-3. [高危 #3] U8 (CH343P QFN-16) 底边最左 1-2 脚及底盘",
            "badge": "隐藏连锡", "level": "danger",
            "refs": ["U8"],
            "probes": [pt_mm(21.0, 72.5, "U8 底边最左 1-2 脚 + 中心GND盘", "hot")],
            "meter": "检查挤锡 → 怀疑时风枪吹下复测", "expect": "吹下 U8 后若不再短路，即为芯片底面 1脚(VIO) 与中心 GND 盘粘连",
            "detail": "CH343P 是无引脚 QFN-16，1脚(VIO=+3V3) 紧挨 2脚(GND) 与中心大散热盘(GND)。锡膏刷厚极易在芯片底下看不见处连锡，拖完 FPC 仍短路优先吹下 U8 验证！"
        },
        {
            "id": "t2_4", "phase": "阶段 2 · +3V3 ↔ GND 死短路逐点定位（按连锡概率排序）",
            "title": "2-4. [高危 #4] LED6 (WS2812B-2020) 底面 & J5 (Qwiic) 最右 2 脚",
            "badge": "易连锡", "level": "warn",
            "refs": ["LED6", "J5"],
            "probes": [pt_mm(29.5, 26.5, "LED6 极小底面焊盘", "hot"), pt_mm(87.5, 88.1, "J5 下侧最右 1-2 脚", "hot")],
            "meter": "目检 J5 / 必要时吹下 LED6 复测", "expect": "J5 下排最右 1(GND)-2(+3V3) 无锡桥，LED6 底部无粘连",
            "detail": "WS2812B-2020 仅 2×2mm，底面 4脚(+3V3) 与 2脚(GND) 非常近，且过温容易内部击穿短路；J5(SH1.0) 下排最右 2 脚也是 GND/+3V3 相邻。"
        },
        {
            "id": "t2_5", "phase": "阶段 2 · +3V3 ↔ GND 死短路逐点定位（按连锡概率排序）",
            "title": "2-5. [高危 #5] U1 (ESP32-S3) 上排最右 1-2 脚 & 7 颗退耦电容",
            "badge": "逐个扫查", "level": "warn",
            "refs": ["U1", "C4", "C5", "C8", "C9", "C22", "C23", "C24"],
            "probes": [pt_mm(91.3, 56.8, "U1 上排最右 1(GND)-2(+3V3)", "hot")],
            "meter": "目检焊脚 + 排针背面", "expect": "U1 最右上 2 脚无连锡、7 颗电容无歪斜/锡珠、已焊排针 1-2 脚无连锡",
            "detail": "重点看 ESP32-S3 模组右上角紧挨天线那一端的第 1 脚(GND) 和第 2 脚(+3V3)，同时扫一遍跨接在 3V3-GND 的 7 颗电容（C4/C5/C8/C9/C22/C23/C24）。"
        },
        {
            "id": "t2_6", "phase": "阶段 2 · +3V3 ↔ GND 死短路逐点定位（按连锡概率排序）",
            "title": "2-6. [终极二分法] 吹下电感 L1 区分电源芯片 U3 vs 后级负载",
            "badge": "二分隔离", "level": "info",
            "refs": ["L1", "U3", "J25", "J26"],
            "probes": [
                pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"),
                pt_mm(35.1, 42.0, "L1 左盘 (U3 电源侧)", "red"),
                pt_mm(38.4, 42.0, "L1 右盘 (3V3 负载侧)", "hot")
            ],
            "meter": "吹下 L1 后分别测左右两盘对 J25 阻值", "expect": "哪一侧 < 5Ω，短路就在哪一侧！",
            "detail": "断开 L1 一刀切开 3.3V 电源与负载：① L1 左盘短 → 故障在 U3(SY8089) 焊反或连锡；② L1 右盘短 → 故障在 3V3 后级负载（若有可调电源可给 J26 加 1.0V/0.5A 限流+酒精滴定，发烫/先干点即真凶）。"
        },

        # Phase 2B: VSYS Short-Circuit Hotspots
        {
            "id": "t2b_1", "phase": "阶段 2B · VSYS (J27-3) 短路精准排查（全板仅 5 处）",
            "title": "2B-1. 检查 U3 (SY8089) 1-2脚、U7 (MT3608) 1-2脚、SW3、J27-3/4 与 C3",
            "badge": "VSYS短路", "level": "danger",
            "refs": ["U3", "U7", "L4", "C3", "SW3", "J27"],
            "probes": [
                pt_mm(30.5, 42.0, "U3 1(VSYS)-2(GND)", "hot"),
                pt_mm(83.5, 24.0, "U7 1(SW)-2(GND)经L4通VSYS", "hot"),
                pt_mm(26.5, 42.0, "C3(10uF)", "hot"),
                pt_mm(3.0, 25.5, "SW3下脚与外壳", "hot")
            ],
            "meter": "目检微距 / 逐个吹下 L4 → C3 → U3 复测 J27-3", "expect": "J27-3 (VSYS) 对 J25 > 500Ω；注意 J27 第 4 孔本身就是 GND（导通正常！）",
            "detail": "VSYS 全板只连 U3、U7(经L4)、U4(经L2)、C3、SW3、J27-3。肉眼看不出时按顺序吹下 L2/U4 → L4 → C3 → U3，每吹一颗测一次 J27-3 对地阻值即可锁定真凶。"
        },

        # Phase 3: Powered 0V Voltage-Tracing 4-Station Workflow (DC 20V!)
        {
            "id": "t3_1", "phase": "阶段 3 · 上电 0V 供电链路 4 站逐级追查（通电 · 直流电压档 DC 20V）",
            "title": "3-1. [第 1 站] 测 D8 右焊盘（插 J8 时）或 D7 右焊盘（插 J1 时）",
            "badge": "应≈5.0V", "level": "info",
            "refs": ["J8", "D8", "J1", "D7", "R20", "R21", "R1", "R2", "J25"],
            "probes": [
                pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"),
                pt_mm(16.7, 67.5, "红笔 D8 右焊盘 ≈5.0V", "red"),
                pt_mm(23.7, 55.0, "或 D7 右焊盘 ≈5.0V", "hot")
            ],
            "meter": "直流电压档 DC 20V（插 USB-A 转 C 线！）", "expect": "≈ 5.0V（若此处即 0V，换 A-to-C 线或换插另一 Type-C 口排查虚焊/CC 5.1kΩ）",
            "detail": "⚠️ 若用双头 C-to-C 线，CC 电阻(R20/R21 或 R1/R2)虚焊会导致充电头/电脑不输出 5V！请优先换 USB-A 转 Type-C 线插电脑 USB-A 口排查。"
        },
        {
            "id": "t3_2", "phase": "阶段 3 · 上电 0V 供电链路 4 站逐级追查（通电 · 直流电压档 DC 20V）",
            "title": "3-2. [第 2 站] 测 VBUS：J27 最左第 1 孔（方孔）或 D8/D7 左焊盘",
            "badge": "应≈4.7V", "level": "info",
            "refs": ["J27", "D8", "D7", "J25"],
            "probes": [
                pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"),
                pt_mm(42.2, 27.0, "红笔 VBUS (J27-1) ≈4.7V", "red"),
                pt_mm(12.3, 67.5, "D8 左端(白杠朝左!)", "hot")
            ],
            "meter": "直流电压档 DC 20V", "expect": "≈ 4.6V ~ 4.8V（前站 5V 而本站 0V → 99% 是 D8/D7 焊反或虚焊！）",
            "detail": "核对二极管方向：D8、D7、D1 这 3 颗 SS34 的白色阴极竖杠必须全部朝【左边】！焊反 180° 会完全阻断电压。"
        },
        {
            "id": "t3_3", "phase": "阶段 3 · 上电 0V 供电链路 4 站逐级追查（通电 · 直流电压档 DC 20V）",
            "title": "3-3. [第 3 站] 测 D1 左焊盘（≈4.4V）与 VSYS：J27 左数第 3 孔",
            "badge": "应≈4.3V", "level": "warn",
            "refs": ["D1", "SW3", "J27", "J25"],
            "probes": [
                pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"),
                pt_mm(47.3, 27.0, "红笔 VSYS (J27-3) ≈4.3V", "red"),
                pt_mm(19.3, 39.0, "D1 左端 ≈4.4V (白杠朝左)", "hot"),
                pt_mm(3.0, 25.5, "确认 SW3 已焊且拨到 ON!", "hot")
            ],
            "meter": "直流电压档 DC 20V", "expect": "D1 左端 ≈4.4V，拨开 SW3 后 J27-3 ≈4.2V~4.5V",
            "detail": "⚠️ 若 VBUS 有 4.7V 但 VSYS 为 0V：① 确认 SW3 电源开关已焊上并试拨另一档（未焊 SW3 时 VPATH_SW→VSYS 断开，需焊上或短接 SW3 右侧下方两脚）；② 测 D1 左焊盘，若 0V 则 D1 焊反/虚焊。"
        },
        {
            "id": "t3_4", "phase": "阶段 3 · 上电 0V 供电链路 4 站逐级追查（通电 · 直流电压档 DC 20V）",
            "title": "3-4. [第 4 站] 测 +3V3：J26 任意一孔 & 看 LED3 绿灯与 CH343 串口",
            "badge": "通电验收", "level": "ok",
            "refs": ["U3", "L1", "R5", "R6", "LED3", "J25", "J26", "U8"],
            "probes": [
                pt_mm(46.0, 20.5, "黑笔 GND (J25)", "blk"),
                pt_mm(62.5, 19.5, "红笔 +3V3 (J26) ≈3.42V", "red"),
                pt_mm(30.5, 42.0, "若0V查 U3(KV)/L1/R5/R6", "hot")
            ],
            "meter": "直流电压档 DC 20V + 设备管理器", "expect": "LED3(绿灯)亮，J26 ≈ 3.42V（改4.7k/1k）或 3.31V；识别 CH343 串口，芯片不烫手",
            "detail": "若 VSYS 有 4.3V 而 J26 为 0V：查 U3(SY8089, 丝印KV) 是否虚焊或 1 脚圆点(右下角)焊反、电感 L1 虚焊、或 R5/R6 漏焊。电压正常即可烧录 firmware/rev2_bringup 自检固件！"
        },
    ]

    data_json = json.dumps({
        "imgW": img_w,
        "imgH": img_h,
        "parts": parts,
        "groups": groups,
        "testSteps": test_steps,
    }, ensure_ascii=False)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ESP32-S3 Rev2.0 交互式贴片焊接助手 (iBOM)</title>
<style>
  :root {{
    --bg: #0f172a; --panel: #1e293b; --panel2: #0b1220; --border: #334155;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8; --ok: #22c55e;
    --warn: #f59e0b; --danger: #ef4444; --hi: #fde047;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); height: 100vh; display: flex; flex-direction: column; overflow: hidden; }}
  header {{ display: flex; align-items: center; gap: 12px; padding: 8px 14px; background: var(--panel2); border-bottom: 1px solid var(--border); flex-wrap: wrap; }}
  header h1 {{ font-size: 15px; margin: 0; color: #f8fafc; white-space: nowrap; }}
  .badge {{ font-size: 12px; padding: 2px 8px; border-radius: 999px; background: #1e3a5f; color: #7dd3fc; border: 1px solid #0284c7; }}
  .progress-wrap {{ display: flex; align-items: center; gap: 8px; margin-left: auto; }}
  .bar {{ width: 140px; height: 10px; background: #1e293b; border-radius: 99px; overflow: hidden; border: 1px solid var(--border); }}
  .bar > div {{ height: 100%; background: linear-gradient(90deg, #22c55e, #38bdf8); width: 0%; transition: width .2s; }}
  select, button, input[type=text] {{ background: #1e293b; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 5px 9px; font-size: 12px; cursor: pointer; }}
  button:hover {{ border-color: var(--accent); }}
  button.active {{ background: #0369a1; border-color: #38bdf8; color: #fff; }}
  .main {{ flex: 1; display: flex; min-height: 0; }}
  .left {{ width: 47%; min-width: 400px; display: flex; flex-direction: column; border-right: 1px solid var(--border); background: var(--panel); }}
  .filters {{ padding: 8px 10px; display: flex; gap: 6px; flex-wrap: wrap; border-bottom: 1px solid var(--border); background: #162033; }}
  .filters input[type=text] {{ flex: 1; min-width: 140px; cursor: text; }}
  .table-wrap {{ flex: 1; overflow-y: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  thead th {{ position: sticky; top: 0; background: #0f172a; padding: 7px 6px; text-align: left; border-bottom: 1px solid var(--border); color: var(--muted); z-index: 2; }}
  tbody tr {{ border-bottom: 1px solid #263349; cursor: pointer; transition: background .1s; }}
  tbody tr:hover {{ background: #263650; }}
  tbody tr.selected {{ background: #1d4ed8 !important; color: #fff; }}
  tbody tr.done {{ opacity: 0.48; }}
  tbody tr.done td {{ text-decoration: line-through; }}
  tbody tr.done td:first-child {{ text-decoration: none; }}
  td {{ padding: 6px; vertical-align: top; }}
  .des-list {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; color: #7dd3fc; font-weight: 600; word-break: break-word; }}
  tr.selected .des-list {{ color: #fef08a; }}
  .pol-tag {{ display: inline-block; font-size: 10px; padding: 1px 5px; border-radius: 4px; background: #7f1d1d; color: #fecaca; border: 1px solid #ef4444; margin-left: 4px; vertical-align: middle; }}
  .st-tag {{ display: inline-block; font-size: 10px; padding: 1px 5px; border-radius: 4px; background: #1e293b; color: #94a3b8; border: 1px solid #475569; }}
  .right {{ flex: 1; display: flex; flex-direction: column; background: #05080f; position: relative; min-width: 0; }}
  .toolbar {{ display: flex; align-items: center; gap: 6px; padding: 7px 10px; background: #0f172a; border-bottom: 1px solid var(--border); flex-wrap: wrap; }}
  .canvas-wrap {{ flex: 1; overflow: hidden; position: relative; cursor: grab; user-select: none; }}
  .canvas-wrap:active {{ cursor: grabbing; }}
  #viewport {{ transform-origin: 0 0; position: absolute; left: 0; top: 0; }}
  #pcb-svg {{ display: block; }}
  .marker-dot {{ cursor: pointer; transition: r .12s; }}
  .marker-pulse {{ animation: pulse 1.1s infinite ease-in-out; }}
  @keyframes pulse {{ 0% {{ stroke-width: 4; opacity: 1; }} 50% {{ stroke-width: 10; opacity: 0.5; }} 100% {{ stroke-width: 4; opacity: 1; }} }}
  .inspector {{ padding: 10px 14px; background: var(--panel2); border-top: 1px solid var(--border); font-size: 12px; min-height: 82px; }}
  .inspector .title {{ font-size: 14px; font-weight: 700; color: #fef08a; margin-bottom: 4px; }}
  .inspector .warn {{ color: #fca5a5; background: #450a0a; border: 1px solid #dc2626; padding: 5px 8px; border-radius: 6px; margin-top: 6px; }}
  .modal-bg {{ display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.72); z-index: 99; align-items: center; justify-content: center; }}
  .modal-bg.open {{ display: flex; }}
  .modal {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; max-width: 680px; width: 92%; max-height: 86vh; overflow-y: auto; padding: 18px 22px; line-height: 1.65; font-size: 13px; }}
  .modal h2 {{ margin-top: 0; font-size: 16px; color: #7dd3fc; }}
  .modal label {{ display: block; padding: 6px 8px; border-radius: 6px; background: #0f172a; margin-bottom: 6px; cursor: pointer; }}
  .modal label:hover {{ background: #162238; }}
  .hint {{ color: var(--muted); font-size: 11px; }}
  .mode-tabs {{ display: flex; background: #0b1220; border-bottom: 1px solid var(--border); }}
  .mode-tab {{ flex: 1; padding: 9px 10px; border: none; border-radius: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--muted); font-weight: 700; font-size: 13px; }}
  .mode-tab.active {{ color: #38bdf8; border-bottom-color: #38bdf8; background: #162033; }}
  .test-wrap {{ flex: 1; overflow-y: auto; padding: 10px; display: none; }}
  .test-phase {{ font-size: 12px; font-weight: 700; color: #7dd3fc; margin: 12px 0 6px; padding: 4px 8px; background: #0f172a; border-left: 3px solid #38bdf8; border-radius: 4px; }}
  .test-phase:first-child {{ margin-top: 0; }}
  .test-card {{ display: flex; gap: 8px; align-items: flex-start; padding: 8px 10px; margin-bottom: 6px; background: #162238; border: 1px solid #2b3c58; border-radius: 7px; cursor: pointer; transition: all .12s; }}
  .test-card:hover {{ border-color: var(--accent); background: #1c2c47; }}
  .test-card.selected {{ border-color: #fde047; background: #1d4ed8; color: #fff; }}
  .test-card.done {{ opacity: 0.52; }}
  .test-card.done .tc-title {{ text-decoration: line-through; }}
  .tc-body {{ flex: 1; min-width: 0; }}
  .tc-title {{ font-size: 12.5px; font-weight: 700; line-height: 1.35; }}
  .tc-meta {{ font-size: 11px; color: #cbd5e1; margin-top: 3px; }}
  .tbadge {{ display: inline-block; font-size: 10px; padding: 1px 6px; border-radius: 4px; margin-left: 5px; font-weight: 700; }}
  .tbadge.danger {{ background: #7f1d1d; color: #fecaca; border: 1px solid #ef4444; }}
  .tbadge.warn {{ background: #78350f; color: #fde68a; border: 1px solid #f59e0b; }}
  .tbadge.info {{ background: #1e3a5f; color: #bae6fd; border: 1px solid #38bdf8; }}
  .tbadge.ok {{ background: #14532d; color: #bbf7d0; border: 1px solid #22c55e; }}
</style>
</head>
<body>
<header>
  <h1>ESP32-S3 Rev2.0 贴片焊接助手</h1>
  <span class="badge">100×95mm · 116 颗 / 56 种</span>
  <select id="boardSel" title="按块独立记录焊接进度">
    <option value="b1">第 1 块板（首板验证）</option>
    <option value="b2">第 2 块板</option>
    <option value="b3">第 3 块板</option>
    <option value="b4">第 4 块板</option>
    <option value="b5">第 5 块板</option>
    <option value="b6">第 6 块板（备用）</option>
  </select>
  <button id="testModeQuickBtn" style="background:#991b1b;border-color:#ef4444;color:#fee2e2;font-weight:700;">⚡ 短路/上电测试流程</button>
  <button id="sopBtn" style="background:#7c2d12;border-color:#f97316;color:#ffedd5;">⚠️ 首板 SOP</button>
  <div class="progress-wrap">
    <span id="progText" style="font-size:12px;font-weight:600;">0 / 116</span>
    <div class="bar"><div id="progBar"></div></div>
    <button id="resetBoardBtn" title="清空当前板子的勾选进度">重置本板</button>
  </div>
</header>

<div class="main">
  <div class="left">
    <div class="mode-tabs">
      <button class="mode-tab active" id="tabBom">📋 贴片 BOM 清单</button>
      <button class="mode-tab" id="tabTest">⚡ 上电与短路排查流程 (18步)</button>
    </div>
    <div id="bomPane" style="display:flex;flex-direction:column;flex:1;min-height:0;">
      <div class="filters">
        <button class="st-btn active" data-stage="all">全部 (116)</button>
        <button class="st-btn" data-stage="1">① 阻容/LED</button>
        <button class="st-btn" data-stage="2">② 芯片/MOS/二极/电感</button>
        <button class="st-btn" data-stage="3">③ 精密SMD座/主控</button>
        <button class="st-btn" data-stage="4">④ 最后手焊直插</button>
        <button class="st-btn" data-stage="pol" style="border-color:#ef4444;color:#fecaca;">🔴 仅极性/方向件</button>
        <input type="text" id="searchBox" placeholder="搜位号 / 阻值 / 封装 / C编号...">
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th style="width:28px;">✓</th>
              <th style="width:125px;">位号</th>
              <th>型号 / 规格</th>
              <th style="width:92px;">封装</th>
              <th style="width:36px;">数</th>
              <th style="width:74px;">立创号</th>
            </tr>
          </thead>
          <tbody id="bomBody"></tbody>
        </table>
      </div>
    </div>
    <div class="test-wrap" id="testPane"></div>
  </div>

  <div class="right">
    <div class="toolbar">
      <button id="zoomIn">放大 +</button>
      <button id="zoomOut">缩小 -</button>
      <button id="zoomFit">适应窗口</button>
      <button id="toggleLabels" class="active">显示位号</button>
      <button id="togglePin1" class="active">红点标示 Pin1/阴极</button>
      <button id="hideDoneBtn">隐藏已焊</button>
      <span class="hint" style="margin-left:auto;">滚轮缩放 · 拖拽平移 · 点击行或测试步骤看精确表笔落点</span>
    </div>
    <div class="canvas-wrap" id="canvasWrap">
      <div id="viewport">
        <svg id="pcb-svg" width="{img_w}" height="{img_h}" viewBox="0 0 {img_w} {img_h}">
          <image href="data:image/jpeg;base64,{img_b64}" x="0" y="0" width="{img_w}" height="{img_h}" />
          <g id="layerMarkers"></g>
          <g id="layerHighlight"></g>
          <g id="layerProbes"></g>
        </svg>
      </div>
    </div>
    <div class="inspector" id="inspector">
      <div class="title">点击左侧 BOM 行或右侧 PCB 标记查看位置与极性</div>
      <div class="hint">推荐顺序：① 刷 138℃ 低温锡膏摆好 1~3 阶段全部贴片件 → 170~185℃ 一次性回流焊 → ④ 最后用电烙铁手焊直插件（PH2.0、拨码、侧拨开关、排针）。</div>
    </div>
  </div>
</div>

<div class="modal-bg" id="sopModal">
  <div class="modal">
    <h2>⚠️ ESP32-S3 Rev2.0 首板焊接与上电防冒烟检查清单</h2>
    <label><input type="checkbox"> <b>1. 先只贴 1 块板并测通，再批量贴剩下 4 块！</b> 切忌 5 块一起焊完才发现极性问题。</label>
    <label><input type="checkbox"> <b>2. 低温锡膏控温 ≤ 185℃：</b> 刚买的 Sn42Bi58 138℃ 低温锡膏，加热台设 170~185℃ 见锡全亮后保持 10~15 秒即可降温，保护 0.5mm FPC 塑料翻盖与 WS2812B-2020。</label>
    <label><input type="checkbox"> <b>3. 必查极性（点击筛选「🔴 仅极性/方向件」）：</b> 重点核对 <code>D1,D6~D9 (SS34)</code>、<code>D2~D4 (MBR0530)</code>、<code>D5 (SMBJ5.0A 焊反必短路!)</code>、<code>LED1~LED6</code>、<code>U1~U9</code> 的 Pin1 圆点与红点一致。</label>
    <label><input type="checkbox"> <b>4. 不上电先测 5 组电源对地阻值：</b> 万用表通断档测 <code>VBUS</code>、<code>VBAT</code>、<code>VSYS</code>、<code>+3V3</code>、<code>+5V</code> 对 <code>GND</code>，<b>全部不能蜂鸣短路！</b></label>
    <label><input type="checkbox"> <b>5. <code>J12</code>（RGB40 背光使能跳线）先不要插！</b> 仅在接入 40P RGB 屏后才短接 J12，防止 U7 空载过压。</label>
    <label><input type="checkbox"> <b>6. 插锂电池前必测 PH2.0 线序：</b> 本板 <code>J2</code> <b>下方 Pin1 = VBAT(+)</b>、<b>上方 Pin2 = GND(-)</b>，市面电池插头有正反两种，插反瞬间烧 TP4056 / AO3401A！</label>
    <label><input type="checkbox"> <b>7. 首次通电验证：</b> 先只插 Type-C #2 (<code>J8</code> CH343P)，拨开 <code>SW3</code>，确认 <code>LED3</code>(3.3V绿)、<code>LED4</code>(5V黄)亮起，万用表测 <code>J26 (+3V3)</code> ≈ 3.30V、<code>J6 (+5V)</code> ≈ 5.0V，再烧录 <code>firmware/rev2_bringup</code> 自检固件！</label>
    <div style="text-align:right;margin-top:12px;">
      <button id="closeSop" class="active">知道了，关闭</button>
    </div>
  </div>
</div>

<script>
const DATA = {data_json};
const partsByDes = Object.fromEntries(DATA.parts.map(p => [p.des, p]));
let currentStage = 'all';
let selectedGroupId = null;
let selectedDes = null;
let currentMode = 'bom'; // 'bom' | 'test'
let selectedTestId = null;
let showLabels = true;
let showPin1 = true;
let hideDone = false;
let boardId = 'b1';

// Transform state
let scale = 0.6, tx = 20, ty = 20, dragging = false, sx = 0, sy = 0;

function storageKey() {{ return 'esp32s3_rev2_ibom_' + boardId; }}
function testStorageKey() {{ return 'esp32s3_rev2_test_' + boardId; }}
function loadDone() {{
  try {{ return new Set(JSON.parse(localStorage.getItem(storageKey()) || '[]')); }}
  catch {{ return new Set(); }}
}}
function loadTestDone() {{
  try {{ return new Set(JSON.parse(localStorage.getItem(testStorageKey()) || '[]')); }}
  catch {{ return new Set(); }}
}}
function saveDone(set) {{ localStorage.setItem(storageKey(), JSON.stringify([...set])); }}
function saveTestDone(set) {{ localStorage.setItem(testStorageKey(), JSON.stringify([...set])); }}
let doneSet = loadDone();
let testDoneSet = loadTestDone();

function setMode(mode) {{
  currentMode = mode;
  document.getElementById('tabBom').classList.toggle('active', mode === 'bom');
  document.getElementById('tabTest').classList.toggle('active', mode === 'test');
  document.getElementById('bomPane').style.display = mode === 'bom' ? 'flex' : 'none';
  document.getElementById('testPane').style.display = mode === 'test' ? 'block' : 'none';
  if (mode === 'test' && !selectedTestId && DATA.testSteps.length) {{
    selectTestStep(DATA.testSteps[3]); // Default highlight 1-1 (+3V3 vs GND!)
  }} else {{
    renderTestList();
    renderMarkers();
    renderProbes();
  }}
}}

function renderTestList() {{
  const pane = document.getElementById('testPane');
  pane.innerHTML = '';
  let lastPhase = '';
  for (const step of DATA.testSteps) {{
    if (step.phase !== lastPhase) {{
      const ph = document.createElement('div');
      ph.className = 'test-phase';
      ph.textContent = step.phase;
      pane.appendChild(ph);
      lastPhase = step.phase;
    }}
    const card = document.createElement('div');
    card.className = 'test-card' + (selectedTestId === step.id ? ' selected' : '') + (testDoneSet.has(step.id) ? ' done' : '');
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = testDoneSet.has(step.id);
    cb.onclick = (e) => {{
      e.stopPropagation();
      if (cb.checked) testDoneSet.add(step.id); else testDoneSet.delete(step.id);
      saveTestDone(testDoneSet);
      renderTestList();
    }};
    const body = document.createElement('div');
    body.className = 'tc-body';
    body.innerHTML = `<div class="tc-title">${{step.title}}<span class="tbadge ${{step.level}}">${{step.badge}}</span></div>` +
      `<div class="tc-meta">仪表/方法：<b>${{step.meter}}</b> &nbsp;|&nbsp; 期望：${{step.expect}}</div>`;
    card.append(cb, body);
    card.onclick = () => selectTestStep(step);
    pane.appendChild(card);
  }}
}}

function selectTestStep(step) {{
  selectedTestId = step.id;
  renderTestList();
  renderMarkers();
  renderProbes();
  const insp = document.getElementById('inspector');
  const probeDesc = (step.probes || []).map(p => {{
    const icon = p.kind === 'blk' ? '⚫' : (p.kind === 'red' ? '🔴' : '🟡');
    return `${{icon}} <b>${{p.label}}</b> (${{p.x_mm}}, ${{p.y_mm}}mm)`;
  }}).join(' &nbsp;&nbsp; ');
  insp.innerHTML = `
    <div class="title">${{step.title}}</div>
    <div><b>表笔 / 检查落点：</b>${{probeDesc}}</div>
    <div style="margin-top:3px;"><b>测试方法：</b>${{step.meter}} &nbsp;|&nbsp; <b>正常判断：</b>${{step.expect}}</div>
    <div class="warn" style="margin-top:6px;">💡 <b>操作说明：</b>${{step.detail}}</div>
  `;
}}

function renderProbes() {{
  const ns = 'http://www.w3.org/2000/svg';
  const gP = document.getElementById('layerProbes');
  gP.innerHTML = '';
  if (currentMode !== 'test' || !selectedTestId) return;
  const step = DATA.testSteps.find(s => s.id === selectedTestId);
  if (!step || !step.probes || !step.probes.length) return;

  // Draw dashed probe connection line if black + red probes both exist
  const blk = step.probes.find(p => p.kind === 'blk');
  const reds = step.probes.filter(p => p.kind !== 'blk');
  if (blk && reds.length) {{
    for (const r of reds) {{
      const ln = document.createElementNS(ns, 'line');
      ln.setAttribute('x1', blk.px); ln.setAttribute('y1', blk.py);
      ln.setAttribute('x2', r.px); ln.setAttribute('y2', r.py);
      ln.setAttribute('stroke', '#f8fafc');
      ln.setAttribute('stroke-width', 3);
      ln.setAttribute('stroke-dasharray', '10 6');
      ln.setAttribute('opacity', '0.85');
      gP.appendChild(ln);
    }}
  }}

  for (const pr of step.probes) {{
    const fill = pr.kind === 'blk' ? '#0f172a' : (pr.kind === 'red' ? '#dc2626' : '#f59e0b');
    const stroke = pr.kind === 'blk' ? '#f8fafc' : (pr.kind === 'red' ? '#fef08a' : '#fef08a');

    // Outer pulsing target ring
    const ring = document.createElementNS(ns, 'circle');
    ring.setAttribute('cx', pr.px); ring.setAttribute('cy', pr.py);
    ring.setAttribute('r', 22);
    ring.setAttribute('fill', pr.kind === 'blk' ? 'rgba(15,23,42,0.45)' : (pr.kind === 'red' ? 'rgba(239,68,68,0.35)' : 'rgba(245,158,11,0.32)'));
    ring.setAttribute('stroke', stroke);
    ring.setAttribute('stroke-width', 4);
    ring.classList.add('marker-pulse');
    gP.appendChild(ring);

    // Crosshair center dot
    const dot = document.createElementNS(ns, 'circle');
    dot.setAttribute('cx', pr.px); dot.setAttribute('cy', pr.py);
    dot.setAttribute('r', 7);
    dot.setAttribute('fill', fill);
    dot.setAttribute('stroke', '#fff');
    dot.setAttribute('stroke-width', 2.5);
    gP.appendChild(dot);

    // Clear pill label above probe point
    const txtW = Math.max(110, pr.label.length * 14 + 20);
    const ly = pr.py < 70 ? pr.py + 32 : pr.py - 34;
    const lx = Math.max(txtW/2 + 8, Math.min(DATA.imgW - txtW/2 - 8, pr.px));

    const rect = document.createElementNS(ns, 'rect');
    rect.setAttribute('x', lx - txtW/2); rect.setAttribute('y', ly - 15);
    rect.setAttribute('width', txtW); rect.setAttribute('height', 26);
    rect.setAttribute('rx', 6);
    rect.setAttribute('fill', fill);
    rect.setAttribute('stroke', stroke);
    rect.setAttribute('stroke-width', 2);
    gP.appendChild(rect);

    const t = document.createElementNS(ns, 'text');
    t.setAttribute('x', lx); t.setAttribute('y', ly + 3);
    t.setAttribute('text-anchor', 'middle');
    t.setAttribute('font-size', 15);
    t.setAttribute('font-weight', '800');
    t.setAttribute('fill', '#ffffff');
    t.textContent = pr.label;
    gP.appendChild(t);
  }}
}}

function updateProgress() {{
  const total = DATA.parts.length;
  const done = DATA.parts.filter(p => doneSet.has(p.des)).length;
  document.getElementById('progText').textContent = `${{done}} / ${{total}} (${{Math.round(done*100/total)}}%)`;
  document.getElementById('progBar').style.width = `${{done*100/total}}%`;
}}

function renderTable() {{
  const q = document.getElementById('searchBox').value.trim().toLowerCase();
  const tbody = document.getElementById('bomBody');
  tbody.innerHTML = '';
  for (const g of DATA.groups) {{
    if (currentStage === 'pol' && !g.pol) continue;
    if (currentStage !== 'all' && currentStage !== 'pol' && String(g.stage) !== currentStage) continue;
    const text = `${{g.designators.join(' ')}} ${{g.val}} ${{g.mfr}} ${{g.fp}} ${{g.lcsc}} ${{g.note}}`.toLowerCase();
    if (q && !text.includes(q)) continue;

    const allDone = g.designators.every(d => doneSet.has(d));
    const tr = document.createElement('tr');
    if (allDone) tr.classList.add('done');
    if (selectedGroupId === g.id) tr.classList.add('selected');

    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = allDone;
    cb.onclick = (e) => {{
      e.stopPropagation();
      for (const d of g.designators) {{
        if (cb.checked) doneSet.add(d); else doneSet.delete(d);
      }}
      saveDone(doneSet);
      updateProgress();
      renderTable();
      renderMarkers();
    }};

    const td0 = document.createElement('td'); td0.appendChild(cb);
    const td1 = document.createElement('td');
    td1.innerHTML = `<div class="des-list">${{g.designators.join(', ')}}</div><span class="st-tag">阶段${{g.stage}}</span>`;
    const td2 = document.createElement('td');
    td2.innerHTML = `<div>${{g.val}}${{g.pol ? '<span class="pol-tag">极性/方向</span>' : ''}}</div>` +
      (g.mfr && g.mfr !== g.val ? `<div class="hint">${{g.mfr}}</div>` : '');
    const td3 = document.createElement('td'); td3.textContent = g.fp.split('_')[0]; td3.title = g.fp;
    const td4 = document.createElement('td'); td4.textContent = g.designators.length; td4.style.fontWeight = '700';
    const td5 = document.createElement('td'); td5.textContent = g.lcsc || '-'; td5.style.fontFamily = 'monospace';

    tr.append(td0, td1, td2, td3, td4, td5);
    tr.onclick = () => selectGroup(g);
    tbody.appendChild(tr);
  }}
}}

function selectGroup(g, focusDes = null) {{
  selectedGroupId = g.id;
  selectedDes = focusDes;
  renderTable();
  renderMarkers();
  const insp = document.getElementById('inspector');
  const desList = g.designators.map(d => {{
    const p = partsByDes[d];
    return `<b>${{d}}</b> (${{p.x_mm}}, ${{p.y_mm}}mm, ${{p.rot}}°)`;
  }}).join(' · ');
  insp.innerHTML = `
    <div class="title">[${{g.stage_label}}] ${{g.val}} × ${{g.designators.length}} &nbsp;|&nbsp; ${{g.fp}} &nbsp;|&nbsp; ${{g.lcsc || '无编号'}}</div>
    <div>位号坐标：${{desList}}</div>
    ${{g.ds ? `<div class="hint" style="margin-top:3px;">规格书：<a href="${{g.ds}}" target="_blank" style="color:#38bdf8;">${{g.ds}}</a></div>` : ''}}
    ${{g.note ? `<div class="warn">⚠️ <b>焊接与极性提醒：</b>${{g.note}}</div>` : ''}}
  `;
}}

function renderMarkers() {{
  const ns = 'http://www.w3.org/2000/svg';
  const gBase = document.getElementById('layerMarkers');
  const gHi = document.getElementById('layerHighlight');
  gBase.innerHTML = '';
  gHi.innerHTML = '';

  const selGroup = currentMode === 'bom' ? DATA.groups.find(g => g.id === selectedGroupId) : null;
  const selTest = currentMode === 'test' ? DATA.testSteps.find(s => s.id === selectedTestId) : null;
  const selSet = new Set(selTest ? selTest.refs : (selGroup ? selGroup.designators : []));

  for (const p of DATA.parts) {{
    const isDone = doneSet.has(p.des);
    const isSel = selSet.has(p.des);
    if (hideDone && isDone && !isSel) continue;
    if (currentStage === 'pol' && !p.pol && !isSel) continue;
    if (currentStage !== 'all' && currentStage !== 'pol' && String(p.stage) !== currentStage && !isSel) continue;

    const targetLayer = isSel ? gHi : gBase;
    const grp = document.createElementNS(ns, 'g');
    grp.style.cursor = 'pointer';
    grp.onclick = (e) => {{
      e.stopPropagation();
      const owner = DATA.groups.find(g => g.designators.includes(p.des));
      if (owner) selectGroup(owner, p.des);
    }};

    const color = isDone ? '#22c55e' : (p.pol ? '#f97316' : '#38bdf8');
    const c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', p.px); c.setAttribute('cy', p.py);
    c.setAttribute('r', isSel ? 16 : 7);
    c.setAttribute('fill', isSel ? 'rgba(253,224,71,0.35)' : (isDone ? 'rgba(34,197,94,0.45)' : 'rgba(15,23,42,0.55)'));
    c.setAttribute('stroke', isSel ? '#fde047' : color);
    c.setAttribute('stroke-width', isSel ? 4 : 2);
    if (isSel) c.classList.add('marker-pulse');
    grp.appendChild(c);

    // Pin 1 / Polarity red indicator from real Pad X / Pad Y
    if (showPin1 && (p.pol || isSel)) {{
      const line = document.createElementNS(ns, 'line');
      line.setAttribute('x1', p.px); line.setAttribute('y1', p.py);
      line.setAttribute('x2', p.p1x); line.setAttribute('y2', p.p1y);
      line.setAttribute('stroke', '#ef4444');
      line.setAttribute('stroke-width', isSel ? 3.5 : 2);
      grp.appendChild(line);

      const p1 = document.createElementNS(ns, 'circle');
      p1.setAttribute('cx', p.p1x); p1.setAttribute('cy', p.p1y);
      p1.setAttribute('r', isSel ? 6.5 : 4);
      p1.setAttribute('fill', '#ef4444');
      p1.setAttribute('stroke', '#fff');
      p1.setAttribute('stroke-width', 1.5);
      grp.appendChild(p1);
    }}

    if (showLabels || isSel) {{
      const t = document.createElementNS(ns, 'text');
      t.setAttribute('x', p.px);
      t.setAttribute('y', p.py - (isSel ? 20 : 10));
      t.setAttribute('text-anchor', 'middle');
      t.setAttribute('font-size', isSel ? 18 : 11);
      t.setAttribute('font-weight', '700');
      t.setAttribute('fill', isSel ? '#fef08a' : '#f8fafc');
      t.setAttribute('stroke', '#000');
      t.setAttribute('stroke-width', isSel ? 3.5 : 2.2);
      t.setAttribute('paint-order', 'stroke');
      t.textContent = p.des;
      grp.appendChild(t);
    }}

    targetLayer.appendChild(grp);
  }}
}}

function applyTransform() {{
  document.getElementById('viewport').style.transform = `translate(${{tx}}px, ${{ty}}px) scale(${{scale}})`;
}}
function fitView() {{
  const wrap = document.getElementById('canvasWrap');
  const s = Math.min((wrap.clientWidth - 20) / DATA.imgW, (wrap.clientHeight - 20) / DATA.imgH);
  scale = Math.max(0.25, Math.min(2.5, s));
  tx = (wrap.clientWidth - DATA.imgW * scale) / 2;
  ty = (wrap.clientHeight - DATA.imgH * scale) / 2;
  applyTransform();
}}

// Events
document.querySelectorAll('.st-btn').forEach(btn => {{
  btn.onclick = () => {{
    document.querySelectorAll('.st-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentStage = btn.dataset.stage;
    renderTable();
    renderMarkers();
  }};
}});
document.getElementById('searchBox').oninput = renderTable;
document.getElementById('tabBom').onclick = () => setMode('bom');
document.getElementById('tabTest').onclick = () => setMode('test');
document.getElementById('testModeQuickBtn').onclick = () => setMode('test');
document.getElementById('boardSel').onchange = (e) => {{
  boardId = e.target.value;
  doneSet = loadDone();
  testDoneSet = loadTestDone();
  updateProgress(); renderTable(); renderTestList(); renderMarkers(); renderProbes();
}};
document.getElementById('resetBoardBtn').onclick = () => {{
  if (confirm('确定清空当前所选板子的焊接与测试勾选进度吗？')) {{
    doneSet = new Set(); saveDone(doneSet);
    testDoneSet = new Set(); saveTestDone(testDoneSet);
    updateProgress(); renderTable(); renderTestList(); renderMarkers(); renderProbes();
  }}
}};
document.getElementById('zoomIn').onclick = () => {{ scale *= 1.25; applyTransform(); }};
document.getElementById('zoomOut').onclick = () => {{ scale /= 1.25; applyTransform(); }};
document.getElementById('zoomFit').onclick = fitView;
document.getElementById('toggleLabels').onclick = (e) => {{
  showLabels = !showLabels; e.target.classList.toggle('active', showLabels); renderMarkers();
}};
document.getElementById('togglePin1').onclick = (e) => {{
  showPin1 = !showPin1; e.target.classList.toggle('active', showPin1); renderMarkers();
}};
document.getElementById('hideDoneBtn').onclick = (e) => {{
  hideDone = !hideDone; e.target.classList.toggle('active', hideDone); renderMarkers();
}};
document.getElementById('sopBtn').onclick = () => document.getElementById('sopModal').classList.add('open');
document.getElementById('closeSop').onclick = () => document.getElementById('sopModal').classList.remove('open');

const wrap = document.getElementById('canvasWrap');
wrap.addEventListener('wheel', (e) => {{
  e.preventDefault();
  const rect = wrap.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  const factor = e.deltaY < 0 ? 1.15 : 1 / 1.15;
  const ns = Math.max(0.25, Math.min(4.0, scale * factor));
  tx = mx - (mx - tx) * (ns / scale);
  ty = my - (my - ty) * (ns / scale);
  scale = ns;
  applyTransform();
}}, {{ passive: false }});
wrap.addEventListener('mousedown', (e) => {{ dragging = true; sx = e.clientX - tx; sy = e.clientY - ty; }});
window.addEventListener('mousemove', (e) => {{ if (!dragging) return; tx = e.clientX - sx; ty = e.clientY - sy; applyTransform(); }});
window.addEventListener('mouseup', () => {{ dragging = false; }});

window.addEventListener('resize', fitView);
updateProgress();
renderTable();
renderTestList();
renderMarkers();
renderProbes();
setTimeout(fitView, 50);
</script>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Generated {OUT_HTML} ({OUT_HTML.stat().st_size / 1024:.1f} KB)")
    print(f"  Total components: {len(parts)} | BOM groups: {len(groups)} | Polarized flagged: {sum(p['pol'] for p in parts)}")
    for st in (1, 2, 3, 4):
        cnt = sum(1 for p in parts if p["stage"] == st)
        print(f"  Stage {st}: {cnt} pcs")


if __name__ == "__main__":
    build()
