#!/usr/bin/env bash
# ==============================================================================
# 🏆 QUANT DREAM TEAM — 24/7 One-Click Installer (Ubuntu VPS / Linux / macOS)
# ==============================================================================
# ติดตั้งและเชื่อม 4 ระบบเข้าด้วยกันอัตโนมัติ (เสียค่า LLM API เพิ่ม 0 บาท):
#   1. Vibe-Trading  : ฝ่ายวิจัยตลาด 29 แหล่ง + Alpha Zoo 478 สูตร + 83 MCP Tools
#   2. OpenSpace     : เครื่องยนต์วิวัฒนาการและซ่อมแซม Skill อัตโนมัติ (Self-Evolving)
#   3. Yield Engine  : มือปืนพอร์ตที่ 1 (Delta-Neutral Funding Rate + TWAP ซอยไม้ใหญ่)
#   4. Freqtrade     : มือปืนพอร์ตที่ 2 (เฝ้ากราฟระดับวินาที + Pyramiding ทบไม้ด้วยกำไร)
# ==============================================================================

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VT_DIR="${HOME}/Vibe-Trading"
OS_DIR="${HOME}/OpenSpace"
FT_DIR="${HOME}/freqtrade-alpha"
HB_DIR="${HOME}/yield-executor"
VT_HOME="${HOME}/.vibe-trading"
SIGNALS_DIR="${VT_HOME}/signals"

echo "============================================================"
echo "🏆 เริ่มติดตั้งชุด QUANT DREAM TEAM ลงบนเครื่อง..."
echo "============================================================"

# --- 1. ติดตั้งแพ็กเกจพื้นฐาน (สำหรับ Ubuntu / Debian) ---
if command -v apt-get >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    sudo apt-get update -y
    sudo apt-get install -y git curl jq python3 python3-venv python3-pip python3-dev build-essential libssl-dev libffi-dev
fi

mkdir -p "${VT_HOME}/tw-stock" "${VT_HOME}/skills" "${VT_HOME}/memory" "${SIGNALS_DIR}"

# --- 2. ดึงและติดตั้ง Vibe-Trading จาก GitHub อัตโนมัติ ---
echo "📦 [1/4] กำลังติดตั้ง Vibe-Trading..."
if [ ! -d "${VT_DIR}" ]; then
    git clone https://github.com/kpxintelligence/Vibe-Trading.git "${VT_DIR}"
else
    (cd "${VT_DIR}" && git pull)
fi

cd "${VT_DIR}"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[keyring]"
deactivate

cat > "${VT_DIR}/agent/.env" <<EOF
VIBE_TRADING_DATA_CACHE=1
VIBE_TRADING_ENABLE_SHELL_TOOLS=1
VIBE_TRADING_ALLOWED_WRITE_ROOTS=${SIGNALS_DIR},${FT_DIR}/user_data/strategies,${HB_DIR}
VT_MEMORY=full
VT_MEMORY_CONSOLIDATION=1
VT_MEMORY_GC=1
VT_MEMORY_DECAY=1
EOF
cp "${VT_DIR}/agent/.env" "${VT_HOME}/.env"
chmod 600 "${VT_DIR}/agent/.env" "${VT_HOME}/.env"

# --- 3. ดึงและติดตั้ง OpenSpace (Self-Evolving Skills Engine) ---
echo "🧬 [2/4] กำลังติดตั้ง OpenSpace..."
if [ ! -d "${OS_DIR}" ]; then
    git clone https://github.com/HKUDS/OpenSpace.git "${OS_DIR}" || mkdir -p "${OS_DIR}"
fi
"${VT_DIR}/.venv/bin/pip" install openspace-ai 2>/dev/null || true

# --- 4. ติดตั้งมือปืนพอร์ตที่ 1 (Delta-Neutral + TWAP Executor) ---
echo "🛡️ [3/4] กำลังติดตั้งระบบมือปืนพอร์ตที่ 1 (Delta-Neutral + TWAP ซอยไม้ใหญ่)..."
mkdir -p "${HB_DIR}"
cp "${REPO_ROOT}/executors/delta_neutral_executor.py" "${HB_DIR}/delta_neutral_executor.py"
chmod +x "${HB_DIR}/delta_neutral_executor.py"

# --- 5. ติดตั้ง Freqtrade + กลยุทธ์ Pyramiding (พอร์ตที่ 2: ล่าแจ็กพอต) ---
echo "🚀 [4/4] กำลังติดตั้ง Freqtrade สำหรับพอร์ตซิ่ง (Alpha-Rocket)..."
mkdir -p "${FT_DIR}/user_data/strategies"
python3 -m venv "${FT_DIR}/.venv"
"${FT_DIR}/.venv/bin/pip" install --upgrade pip
"${FT_DIR}/.venv/bin/pip" install freqtrade ccxt pandas numpy

cp "${REPO_ROOT}/strategies/AlphaRocketPyramiding.py" "${FT_DIR}/user_data/strategies/AlphaRocketPyramiding.py"

if [ ! -f "${SIGNALS_DIR}/alpha_rocket_signals.json" ]; then
    cat > "${SIGNALS_DIR}/alpha_rocket_signals.json" <<'SIGEOF'
{
  "BTC/USDT:USDT": {"bias": "long", "reason": "Initial default"},
  "ETH/USDT:USDT": {"bias": "long", "reason": "Initial default"},
  "SOL/USDT:USDT": {"bias": "long", "reason": "Initial default"}
}
SIGEOF
fi

# --- 6. ติดตั้งคัมภีร์ Skill (barbell-master-policy) ---
mkdir -p "${VT_HOME}/skills/barbell-master-policy"
cp "${REPO_ROOT}/skills/barbell-master-policy/SKILL.md" "${VT_HOME}/skills/barbell-master-policy/SKILL.md"

# --- 7. สร้างไฟล์ตั้งค่า MCP สำหรับ Grokbot / Claude / Cursor ---
cat > "${VT_HOME}/grokbot_mcp_config.json" <<MCPEOF
{
  "mcpServers": {
    "vibe-trading": {
      "command": "${VT_DIR}/.venv/bin/vibe-trading-mcp",
      "args": ["--enable-shell-tools"],
      "env": {
        "VIBE_TRADING_ENABLE_SHELL_TOOLS": "1",
        "VIBE_TRADING_DATA_CACHE": "1",
        "VIBE_TRADING_ALLOWED_WRITE_ROOTS": "${SIGNALS_DIR},${FT_DIR}/user_data/strategies,${HB_DIR}",
        "VT_MEMORY": "full",
        "VT_MEMORY_CONSOLIDATION": "1",
        "VT_MEMORY_GC": "1",
        "VT_MEMORY_DECAY": "1"
      }
    }
  }
}
MCPEOF

echo ""
echo "============================================================"
echo "🏆 ติดตั้ง QUANT DREAM TEAM ครบทั้ง 4 ระบบเสร็จสมบูรณ์!"
echo "============================================================"
echo "1. 🔬 Vibe-Trading (วิจัย + Alpha 478 ตัว) : ${VT_DIR}"
echo "2. 🛡️ Yield TWAP Executor (พอร์ตเก็บค่าเช่า) : ${HB_DIR}/delta_neutral_executor.py"
echo "3. 🚀 Freqtrade Pyramiding (พอร์ตล่าแจ็กพอต): ${FT_DIR}/user_data/strategies/AlphaRocketPyramiding.py"
echo "4. 🔐 ตั้งค่า API Key โบรกเกอร์แบบปลอดภัย   : รันคำสั่ง ./setup-keys.sh"
echo ""
echo "🤖 ก๊อปปี้ JSON ด้านล่างนี้ไปใส่ในตั้งค่า MCP ของ Grokbot ได้เลย:"
cat "${VT_HOME}/grokbot_mcp_config.json"
echo "============================================================"
