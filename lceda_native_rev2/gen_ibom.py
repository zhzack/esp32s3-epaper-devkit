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
    "LED1": "0603 红灯 (CHG)：⚠️ 背面绿色 T/三角箭头指向阴极（负极），对照丝印缺口/圆点",
    "LED2": "0603 绿灯 (DONE)：⚠️ 背面绿色箭头指向阴极，对照丝印",
    "LED3": "0603 绿灯 (+3V3)：⚠️ 背面绿色箭头指向阴极，对照丝印",
    "LED4": "0603 黄灯 (+5V)：⚠️ 背面绿色箭头指向阴极，对照丝印",
    "LED5": "0603 蓝灯 (UART ACT)：⚠️ 背面绿色箭头指向阴极，对照丝印",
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

    data_json = json.dumps({
        "imgW": img_w,
        "imgH": img_h,
        "parts": parts,
        "groups": groups,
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
  <button id="sopBtn" style="background:#7c2d12;border-color:#f97316;color:#ffedd5;">⚠️ 首板上电防冒烟 SOP</button>
  <div class="progress-wrap">
    <span id="progText" style="font-size:12px;font-weight:600;">0 / 116</span>
    <div class="bar"><div id="progBar"></div></div>
    <button id="resetBoardBtn" title="清空当前板子的勾选进度">重置本板</button>
  </div>
</header>

<div class="main">
  <div class="left">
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

  <div class="right">
    <div class="toolbar">
      <button id="zoomIn">放大 +</button>
      <button id="zoomOut">缩小 -</button>
      <button id="zoomFit">适应窗口</button>
      <button id="toggleLabels" class="active">显示位号</button>
      <button id="togglePin1" class="active">红点标示 Pin1/阴极</button>
      <button id="hideDoneBtn">隐藏已焊</button>
      <span class="hint" style="margin-left:auto;">滚轮缩放 · 拖拽平移 · 点击行或板面标记联动</span>
    </div>
    <div class="canvas-wrap" id="canvasWrap">
      <div id="viewport">
        <svg id="pcb-svg" width="{img_w}" height="{img_h}" viewBox="0 0 {img_w} {img_h}">
          <image href="data:image/jpeg;base64,{img_b64}" x="0" y="0" width="{img_w}" height="{img_h}" />
          <g id="layerMarkers"></g>
          <g id="layerHighlight"></g>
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
let showLabels = true;
let showPin1 = true;
let hideDone = false;
let boardId = 'b1';

// Transform state
let scale = 0.6, tx = 20, ty = 20, dragging = false, sx = 0, sy = 0;

function storageKey() {{ return 'esp32s3_rev2_ibom_' + boardId; }}
function loadDone() {{
  try {{ return new Set(JSON.parse(localStorage.getItem(storageKey()) || '[]')); }}
  catch {{ return new Set(); }}
}}
function saveDone(set) {{
  localStorage.setItem(storageKey(), JSON.stringify([...set]));
}}
let doneSet = loadDone();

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

  const selGroup = DATA.groups.find(g => g.id === selectedGroupId);
  const selSet = new Set(selGroup ? selGroup.designators : []);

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
document.getElementById('boardSel').onchange = (e) => {{
  boardId = e.target.value;
  doneSet = loadDone();
  updateProgress(); renderTable(); renderMarkers();
}};
document.getElementById('resetBoardBtn').onclick = () => {{
  if (confirm('确定清空当前所选板子的勾选进度吗？')) {{
    doneSet = new Set(); saveDone(doneSet);
    updateProgress(); renderTable(); renderMarkers();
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
renderMarkers();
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
