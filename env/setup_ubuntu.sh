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

Optional — JLCEDA Pro (嘉立创EDA专业版) Desktop Client & Built-in CLI (`lceda-pro` v4.1.128+, zero-sudo user-space install):
  1. Download portable Linux x64 ZIP from https://lceda.cn/page/download:
       curl -L -o ~/Downloads/lceda-pro-linux-x64-4.1.128.zip https://image.lceda.cn/files/lceda-pro-linux-x64-4.1.128.zip
  2. Extract to ~/.local/share/lceda-pro and create ~/.local/bin/lceda-pro wrapper with ELECTRON_DISABLE_SANDBOX=1
     (required on Ubuntu 24.04/26.04 AppArmor when chrome-sandbox is not root-SUID):
       unzip -q ~/Downloads/lceda-pro-linux-x64-4.1.128.zip -d /tmp/lceda-unpack
       mv /tmp/lceda-unpack/lceda-pro ~/.local/share/lceda-pro
       printf '#!/usr/bin/env bash\nexport ELECTRON_DISABLE_SANDBOX=1\nexec "$HOME/.local/share/lceda-pro/lceda-pro" "$@"\n' > ~/.local/bin/lceda-pro
       chmod +x ~/.local/bin/lceda-pro
  3. Install AI agent skill: https://github.com/easyeda/easyeda-cli-skill (included under .agents/skills/easyeda-cli)
  4. Verify CLI: lceda-pro --help && lceda-pro mode query && lceda-pro doctor
EOF

echo "=== Done! Python CAD venv ready at: $VENV_DIR ==="
