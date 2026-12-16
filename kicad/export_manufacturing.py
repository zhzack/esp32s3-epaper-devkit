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
import re
import shutil
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KICAD_DIR = Path(__file__).resolve().parent
PCB_PATH = KICAD_DIR / "esp32s3_epaper_devboard.kicad_pcb"
NET_PATH = KICAD_DIR / "esp32s3_epaper_devboard.net"
MFG_DIR = ROOT / "manufacturing"
GERBER_DIR = MFG_DIR / "gerbers"


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def export_bom() -> Path:
    txt = NET_PATH.read_text(encoding="utf-8")
    comps = re.findall(
        r'\(comp \(ref "([^"]+)"\)\s+\(value "([^"]+)"\)\s+\(footprint "([^"]+)"\)', txt
    )
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    for ref, val, fp in comps:
        if ref.startswith("MH"):
            continue
        grouped[(val, fp.split(":", 1)[-1])].append(ref)

    bom_path = MFG_DIR / "bom_jlcpcb.csv"
    with bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "Quantity"])
        for (val, fp_short), refs in sorted(grouped.items(), key=lambda kv: kv[1][0]):
            w.writerow([val, ",".join(sorted(refs)), fp_short, len(refs)])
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


if __name__ == "__main__":
    main()
