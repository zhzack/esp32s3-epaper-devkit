"""Export a complete JLCPCB manufacturing release package for `esp32s3-epaper-devkit`.

Produces inside `../manufacturing/`:
  - gerbers/               (F.Cu, B.Cu, F.Mask, B.Mask, F.SilkS, B.SilkS, F.Paste, B.Paste, Edge.Cuts + PTH/NPTH drill)
  - gerbers_jlcpcb.zip     (ready to upload directly to JLCPCB / PCBWay)
  - bom_jlcpcb.csv         (Comment, Designator, Footprint, Quantity — JLCPCB SMT format)
  - cpl_jlcpcb.csv         (Designator, Mid X, Mid Y, Layer, Rotation — JLCPCB SMT format)
  - esp32s3_epaper_devboard.step  (KiCad 9 3D board STEP export)
  - pcb_3d_top.png / pcb_3d_bottom.png
"""

from __future__ import annotations

import csv
import os
import re
import shutil
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KICAD_DIR = Path(__file__).resolve().parent
PCB_PATH = KICAD_DIR / "esp32s3_epaper_devboard.kicad_pcb"
SCH_PATH = KICAD_DIR / "esp32s3_epaper_devboard.kicad_sch"
PRO_PATH = KICAD_DIR / "esp32s3_epaper_devboard.kicad_pro"
NET_PATH = KICAD_DIR / "esp32s3_epaper_devboard.net"
MFG_DIR = ROOT / "manufacturing"
GERBER_DIR = MFG_DIR / "gerbers"

# Live-verified LCSC part numbers (checked via lceda-pro 4.1.128 LIB_Device.getByLcscIds, 3D=YES)
LCSC_VERIFIED_MAP: dict[str, str] = {
    "U1": "C2913202",
    "U2": "C16581",
    "U3": "C78988",
    "U4": "C84817",
    "U5": "C7519",
    "Q1": "C15127", "Q3": "C15127", "Q4": "C15127",
    "Q2": "C20917", "Q5": "C20917",
    "D1": "C8678", "D6": "C8678",
    "D2": "C2983233", "D3": "C2983233", "D4": "C2983233",
    "D5": "C357965",
    "F1": "C20800",
    "L1": "C83423", "L2": "C83423",
    "L3": "C83427",
    "J1": "C165948",
    "J2": "C173752",
    "J3": "C2856805",
    "J5": "C160404",
    "SW4": "C2985910",
}


def resolve_kicad_cli() -> str:
    found = shutil.which("kicad-cli")
    if found:
        return found
    for cand in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "9.0" / "bin" / "kicad-cli.exe",
        Path("C:/Program Files/KiCad/9.0/bin/kicad-cli.exe"),
    ):
        if cand.is_file():
            return str(cand)
    raise RuntimeError("kicad-cli not found on PATH or standard KiCad 9 install directories")


KICAD_CLI = resolve_kicad_cli()


def run(cmd: list[str]) -> None:
    if cmd and cmd[0] == "kicad-cli":
        cmd = [KICAD_CLI, *cmd[1:]]
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def export_bom() -> Path:
    txt = NET_PATH.read_text(encoding="utf-8")
    comps = re.findall(
        r'\(comp \(ref "([^"]+)"\)\s+\(value "([^"]+)"\)\s+\(footprint "([^"]+)"\)', txt
    )
    grouped: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for ref, val, fp in comps:
        if ref.startswith("MH"):
            continue
        lcsc = LCSC_VERIFIED_MAP.get(ref, "")
        grouped[(val, fp.split(":", 1)[-1], lcsc)].append(ref)

    bom_path = MFG_DIR / "bom_jlcpcb.csv"
    with bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "Quantity", "LCSC Part #"])
        for (val, fp_short, lcsc), refs in sorted(grouped.items(), key=lambda kv: kv[1][0]):
            w.writerow([val, ",".join(sorted(refs)), fp_short, len(refs), lcsc])
    print(f"Wrote {bom_path} ({len(grouped)} unique BOM lines)")
    return bom_path


def export_cpl() -> Path:
    raw_pos = MFG_DIR / "_raw_pos.csv"
    run([
        "kicad-cli", "pcb", "export", "pos",
        "--format", "csv", "--units", "mm", "--side", "both",
        "--exclude-dnp",
        "-o", str(raw_pos), str(PCB_PATH),
    ])
    cpl_path = MFG_DIR / "cpl_jlcpcb.csv"
    with raw_pos.open("r", encoding="utf-8") as fin, cpl_path.open("w", newline="", encoding="utf-8") as fout:
        r = csv.DictReader(fin)
        w = csv.writer(fout)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        count = 0
        for row in r:
            ref = row.get("Ref", "").strip()
            if not ref or ref.startswith("MH"):
                continue
            side = "Top" if row.get("Side", "top").lower() == "top" else "Bottom"
            w.writerow([
                ref,
                f"{float(row['PosX']):.4f}mm",
                f"{float(row['PosY']):.4f}mm",
                side,
                f"{float(row['Rot']):.1f}",
            ])
            count += 1
    raw_pos.unlink(missing_ok=True)
    print(f"Wrote {cpl_path} ({count} SMT/THT placements)")
    return cpl_path


def main() -> None:
    if GERBER_DIR.exists():
        shutil.rmtree(GERBER_DIR)
    GERBER_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Gerbers (JLCPCB 2-layer standard set)
    run([
        "kicad-cli", "pcb", "export", "gerbers",
        "--layers", "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts",
        "--subtract-soldermask",
        "--use-drill-file-origin",
        "-o", str(GERBER_DIR), str(PCB_PATH),
    ])

    # 2. Excellon Drill Files
    run([
        "kicad-cli", "pcb", "export", "drill",
        "--format", "excellon", "--drill-origin", "plot", "--excellon-units", "mm",
        "--generate-map", "--map-format", "gerberx2",
        "-o", str(GERBER_DIR) + "/", str(PCB_PATH),
    ])

    # 3. Zip Gerbers + Drills for one-click upload to JLCPCB
    zip_path = MFG_DIR / "gerbers_jlcpcb.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(GERBER_DIR.iterdir()):
            if p.is_file():
                zf.write(p, p.name)
    print(f"Wrote {zip_path} ({zip_path.stat().st_size} bytes)")

    # 4. BOM + CPL
    export_bom()
    export_cpl()

    # 5. Official KiCad 3D STEP Board Export
    step_path = MFG_DIR / "esp32s3_epaper_devboard.step"
    run([
        "kicad-cli", "pcb", "export", "step",
        "--subst-models", "--force",
        "-o", str(step_path), str(PCB_PATH),
    ])
    print(f"Wrote {step_path} ({step_path.stat().st_size} bytes)")

    # 6. Top & Bottom 3D Renders
    for side in ("top", "bottom"):
        run([
            "kicad-cli", "pcb", "render",
            "--side", side, "--width", "1400", "--height", "900", "--background", "opaque",
            "-o", str(KICAD_DIR / f"pcb_3d_{side}.png"), str(PCB_PATH),
        ])

    # 7. JLCEDA Pro Import Bundle (.kicad_pro + .kicad_sch + .kicad_pcb)
    lceda_zip = MFG_DIR / "kicad_project_for_lceda_import.zip"
    with zipfile.ZipFile(lceda_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in (PRO_PATH, SCH_PATH, PCB_PATH):
            if p.is_file():
                zf.write(p, p.name)
    print(f"Wrote {lceda_zip} ({lceda_zip.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
