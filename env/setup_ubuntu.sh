#!/usr/bin/env bash
# Reproducible Ubuntu CAD / ECAD / SPICE environment setup for esp32s3-epaper-devkit
# Usage: bash env/setup_ubuntu.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${GEMCAD_OS_VENV:-$HOME/.gemini/antigravity/plugin_data/cad/venv}"

echo "=== 1. Installing uv (for standalone Python 3.12 on Ubuntu 24.04/26.04) ==="
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "=== 2. Creating Python 3.12 CAD/ECAD virtual environment at $VENV_DIR ==="
uv venv --python 3.12 "$VENV_DIR"
uv pip install --python "$VENV_DIR/bin/python" -r "$SCRIPT_DIR/requirements-cad.txt"

mkdir -p "$HOME/.local/bin"
ln -sf "$VENV_DIR/bin/easyeda2kicad" "$HOME/.local/bin/easyeda2kicad"

echo "=== 3. System EDA / SPICE packages (KiCad 9 + 3D models + Ngspice) ==="
cat <<'EOF'
Run the following command manually with sudo (Tip: switch to Tsinghua/Aliyun Ubuntu mirror first if slow):

  sudo apt update && sudo apt install -y kicad kicad-symbols kicad-footprints kicad-packages3d ngspice

Optional — JLCEDA Pro (嘉立创EDA专业版) Desktop Client & Built-in CLI (`lceda-pro` v4.1.70+):
  1. Download Linux .deb from: https://lceda.cn/page/download
  2. Install: sudo apt install -y ./lceda-pro-*.deb
  3. Verify CLI: lceda-pro --help && lceda-pro doctor
EOF

echo "=== Done! Python CAD venv ready at: $VENV_DIR ==="
