#!/usr/bin/env bash
# ==============================================================================
# 🏆 QUANT DREAM TEAM — 24/7 One-Click Installer (Ubuntu VPS / Linux / macOS)
# ==============================================================================
# ติดตั้งและเชื่อม 5 ระบบเข้าด้วยกันอัตโนมัติ (เสียค่า LLM API เพิ่ม 0 บาท):
#   1. Master Dashboard (Port 8800) : หน้าเว็บศูนย์บัญชาการรวมทั้งระบบ (ภาษาไทย)
#   2. Vibe-Trading                 : ฝ่ายวิจัยตลาด 29 แหล่ง + Alpha Zoo 478 สูตร + 83 MCP Tools
#   3. OpenSpace                    : เครื่องยนต์วิวัฒนาการและซ่อมแซม Skill อัตโนมัติ (Self-Evolving)
#   4. Yield Engine                 : มือปืนพอร์ตที่ 1 (Delta-Neutral Funding Rate + TWAP ซอยไม้ใหญ่)
#   5. Freqtrade                    : มือปืนพอร์ตที่ 2 (เฝ้ากราฟระดับวินาที + Pyramiding ทบไม้ด้วยกำไร)
# ==============================================================================

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VT_DIR="${HOME}/Vibe-Trading"
OS_DIR="${HOME}/OpenSpace"
FT_DIR="${HOME}/freqtrade-alpha"
HB_DIR="${HOME}/yield-executor"
DB_DIR="${HOME}/quant-dashboard"
VT_HOME="${HOME}/.vibe-trading"
SIGNALS_DIR="${VT_HOME}/signals"
DASHBOARD_PORT=8800

echo "============================================================"
echo "🏆 เริ่มติดตั้งชุด QUANT DREAM TEAM + MASTER DASHBOARD..."
echo "============================================================"

# --- 1. ติดตั้งแพ็กเกจพื้นฐาน (สำหรับ Ubuntu / Debian) ---
if command -v apt-get >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    sudo apt-get update -y
    sudo apt-get install -y git curl jq python3 python3-venv python3-pip python3-dev build-essential libssl-dev libffi-dev
fi

python3 -c 'import sys; assert sys.version_info[:2] == (3, 12), "Use Python 3.12 on PATH for the tested dependency locks"'

mkdir -p "${VT_HOME}/tw-stock" "${VT_HOME}/skills" "${VT_HOME}/memory" "${SIGNALS_DIR}"

# --- 2. ดึงและติดตั้ง Vibe-Trading จาก GitHub อัตโนมัติ ---
echo "📦 [1/5] กำลังติดตั้ง Vibe-Trading..."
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
pip install -r "${REPO_ROOT}/requirements/dashboard.lock"
deactivate

if [ ! -f "${VT_DIR}/agent/.env" ]; then
cat > "${VT_DIR}/agent/.env" <<EOF
VIBE_TRADING_DATA_CACHE=1
VIBE_TRADING_ENABLE_SHELL_TOOLS=1
VIBE_TRADING_ALLOWED_WRITE_ROOTS=${SIGNALS_DIR},${FT_DIR}/user_data/strategies,${HB_DIR}
VT_MEMORY=full
VT_MEMORY_CONSOLIDATION=1
VT_MEMORY_GC=1
VT_MEMORY_DECAY=1
EOF
fi
if [ ! -f "${VT_HOME}/.env" ]; then cp "${VT_DIR}/agent/.env" "${VT_HOME}/.env"; fi
chmod 600 "${VT_DIR}/agent/.env" "${VT_HOME}/.env"

# --- 3. ดึงและติดตั้ง OpenSpace (Self-Evolving Skills Engine) ---
echo "🧬 [2/5] กำลังติดตั้ง OpenSpace..."
if [ ! -d "${OS_DIR}" ]; then
    git clone https://github.com/HKUDS/OpenSpace.git "${OS_DIR}" || mkdir -p "${OS_DIR}"
fi
if [ "${INSTALL_OPTIONAL_RESEARCH:-0}" = "1" ]; then
    "${VT_DIR}/.venv/bin/pip" install openspace-ai || echo "WARNING: OpenSpace installation failed; core continues"
fi

# --- 4. ติดตั้งมือปืนพอร์ตที่ 1 (Delta-Neutral + TWAP Executor) ---
echo "🛡️ [3/5] กำลังติดตั้งระบบมือปืนพอร์ตที่ 1 (Delta-Neutral + TWAP ซอยไม้ใหญ่)..."
mkdir -p "${HB_DIR}"
mkdir -p "${VT_HOME}/lib"
cp -R "${REPO_ROOT}/quant_core" "${VT_HOME}/lib/"
cp "${REPO_ROOT}/executors/job_worker.py" "${HB_DIR}/job_worker.py"
cp "${REPO_ROOT}/executors/delta_neutral_executor.py" "${HB_DIR}/delta_neutral_executor.py"
cp "${REPO_ROOT}/executors/etf_barbell_engine.py" "${HB_DIR}/etf_barbell_engine.py"
cp "${REPO_ROOT}/executors/yield_auto_guard_daemon.py" "${HB_DIR}/yield_auto_guard_daemon.py"
cp "${REPO_ROOT}/executors/cross_exchange_arb_executor.py" "${HB_DIR}/cross_exchange_arb_executor.py"
chmod +x "${HB_DIR}/delta_neutral_executor.py" "${HB_DIR}/etf_barbell_engine.py" "${HB_DIR}/yield_auto_guard_daemon.py" "${HB_DIR}/cross_exchange_arb_executor.py"

# --- 5. ติดตั้ง Freqtrade + กลยุทธ์ Pyramiding (พอร์ตที่ 2: ล่าแจ็กพอต) ---
echo "🚀 [4/5] กำลังติดตั้ง Freqtrade สำหรับพอร์ตซิ่ง (Alpha-Rocket)..."
mkdir -p "${FT_DIR}/user_data/strategies"
python3 -m venv "${FT_DIR}/.venv"
"${FT_DIR}/.venv/bin/pip" install --upgrade pip
"${FT_DIR}/.venv/bin/pip" install -r "${REPO_ROOT}/requirements/freqtrade.lock"

cp "${REPO_ROOT}/strategies/AlphaRocketPyramiding.py" "${FT_DIR}/user_data/strategies/AlphaRocketPyramiding.py"

if [ ! -f "${FT_DIR}/user_data/config.json" ]; then
    cat > "${FT_DIR}/user_data/config.json" <<'FTEOF'
{
  "max_open_trades": 3,
  "stake_currency": "USDT",
  "stake_amount": 100,
  "tradable_balance_ratio": 0.99,
  "fiat_display_currency": "USD",
  "dry_run": true,
  "dry_run_wallet": 1000,
  "cancel_open_orders_on_exit": true,
  "trading_mode": "futures",
  "margin_mode": "isolated",
  "exchange": {
    "name": "binance",
    "key": "",
    "secret": "",
    "pair_whitelist": [
      "BTC/USDT:USDT",
      "ETH/USDT:USDT",
      "SOL/USDT:USDT"
    ],
    "pair_blacklist": []
  },
  "pairlists": [
    {"method": "StaticPairList"}
  ],
  "bot_name": "quant-dream-alpha-rocket",
  "initial_state": "running",
  "force_entry_enable": false,
  "entry_pricing": {"price_side":"same", "use_order_book":true, "order_book_top":1},
  "exit_pricing": {"price_side":"other", "use_order_book":true, "order_book_top":1},
  "internals": {
    "process_throttle_secs": 5
  }
}
FTEOF
    chmod 600 "${FT_DIR}/user_data/config.json"
fi

if [ ! -f "${SIGNALS_DIR}/alpha_rocket_signals.json" ]; then
    cat > "${SIGNALS_DIR}/alpha_rocket_signals.json" <<'SIGEOF'
{
  "BTC/USDT:USDT": {"bias": "neutral", "reason": "Awaiting an explicit signal with expiry"},
  "ETH/USDT:USDT": {"bias": "neutral", "reason": "Awaiting an explicit signal with expiry"},
  "SOL/USDT:USDT": {"bias": "neutral", "reason": "Awaiting an explicit signal with expiry"}
}
SIGEOF
fi

if [ ! -f "${SIGNALS_DIR}/risk_governor.json" ]; then
    cat > "${SIGNALS_DIR}/risk_governor.json" <<'RISKEOF'
{"risk_mode":"balanced","daily_profit_target_pct":1.5,"daily_max_loss_pct":1.5,"on_target_reached":"lock_and_rest","auto_breakeven_trigger_pct":1.2,"auto_breakeven_lock_pct":0.25,"principal_protection_house_money_only":false,"max_pyramiding_levels":2,"stake_multiplier":1,"port1_ratio_pct":85,"port2_ratio_pct":15}
RISKEOF
fi

# --- 6. ติดตั้งคัมภีร์ Skill (barbell-master-policy + security-audit) ---
mkdir -p "${VT_HOME}/skills/barbell-master-policy"
cp "${REPO_ROOT}/skills/barbell-master-policy/SKILL.md" "${VT_HOME}/skills/barbell-master-policy/SKILL.md"
if [ -d "${REPO_ROOT}/skills/security-audit" ]; then
    mkdir -p "${VT_HOME}/skills/security-audit"
    cp -R "${REPO_ROOT}/skills/security-audit/." "${VT_HOME}/skills/security-audit/"
fi

# --- 7. ติดตั้งและเปิดรัน Master Command Center Dashboard (Port 8800) ---
echo "🌐 [5/5] กำลังติดตั้งหน้าเว็บ Master Command Center Dashboard (พอร์ต ${DASHBOARD_PORT})..."
mkdir -p "${DB_DIR}"
cp "${REPO_ROOT}/dashboard/server.py" "${DB_DIR}/server.py"
cp "${REPO_ROOT}/dashboard/index.html" "${DB_DIR}/index.html"
cp -R "${REPO_ROOT}/dashboard/static" "${DB_DIR}/"
chmod +x "${DB_DIR}/server.py"

if [ ! -f "${VT_HOME}/.dashboard_token" ]; then
    DASHBOARD_PIN="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
    echo "${DASHBOARD_PIN}" > "${VT_HOME}/.dashboard_token"
    chmod 600 "${VT_HOME}/.dashboard_token"
else
    DASHBOARD_PIN="$(cat "${VT_HOME}/.dashboard_token")"
fi

if command -v systemctl >/dev/null 2>&1; then
    if [ ! -f /etc/systemd/system/quant-dream-dashboard.service ]; then
    sudo tee /etc/systemd/system/quant-dream-dashboard.service > /dev/null <<SVCEOF
[Unit]
Description=Quant Dream Team Master Command Center Dashboard
After=network.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${DB_DIR}
Environment=DASHBOARD_PORT=${DASHBOARD_PORT}
ExecStart=${VT_DIR}/.venv/bin/python ${DB_DIR}/server.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SVCEOF
    fi
    sudo systemctl daemon-reload
    sudo systemctl enable quant-dream-dashboard.service
    sudo systemctl restart quant-dream-dashboard.service

    if [ ! -f /etc/systemd/system/quant-dream-freqtrade.service ]; then
    sudo tee /etc/systemd/system/quant-dream-freqtrade.service > /dev/null <<FTSVCEOF
[Unit]
Description=Quant Dream Team Port 2 Freqtrade Alpha-Rocket Engine
After=network.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${FT_DIR}
ExecStart=${FT_DIR}/.venv/bin/freqtrade trade --config ${FT_DIR}/user_data/config.json --strategy AlphaRocketPyramiding --strategy-path ${FT_DIR}/user_data/strategies
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
FTSVCEOF
    fi
    sudo systemctl daemon-reload
    sudo systemctl enable quant-dream-freqtrade.service
    sudo systemctl restart quant-dream-freqtrade.service

    if [ ! -f /etc/systemd/system/quant-dream-yield-guard.service ]; then
    sudo tee /etc/systemd/system/quant-dream-yield-guard.service > /dev/null <<YGSVCEOF
[Unit]
Description=Quant Dream Team Port 1 24/7 Yield Auto-Guard & Cross-Exchange Arbitrage Daemon
After=network.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${HB_DIR}
ExecStart=${VT_DIR}/.venv/bin/python ${HB_DIR}/yield_auto_guard_daemon.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
YGSVCEOF
    fi
    sudo systemctl daemon-reload
    sudo systemctl enable quant-dream-yield-guard.service
    sudo systemctl restart quant-dream-yield-guard.service
fi

# --- 7.5 ดึง Git ของ Hummingbot source repositories (hummingbot/hummingbot + hummingbot/deploy + DeFi Gateway) ---
echo "🐝 กำลังดึง Git ของ Hummingbot source repositories (Core + Controllers + Scripts + DeFi Gateway)..."
if [ ! -d "${HOME}/hummingbot" ]; then
    git clone --depth 1 https://github.com/hummingbot/hummingbot.git "${HOME}/hummingbot" || true
else
    (cd "${HOME}/hummingbot" && git pull) || true
fi

if [ ! -d "${HOME}/hummingbot-deploy" ]; then
    git clone --depth 1 https://github.com/hummingbot/deploy.git "${HOME}/hummingbot-deploy" || true
else
    (cd "${HOME}/hummingbot-deploy" && git pull) || true
fi

# --- 8. สร้างไฟล์ตั้งค่า MCP สำหรับ x.ai/bot (Grok Bot ~/.grok/config.toml & JSON) ---
mkdir -p "${HOME}/.grok"
if [ ! -f "${HOME}/.grok/config.toml" ]; then
cat > "${HOME}/.grok/config.toml" <<TOMLEOF
[mcp_servers.vibe-trading]
command = "${VT_DIR}/.venv/bin/vibe-trading-mcp"
args = ["--enable-shell-tools"]
env = { VIBE_TRADING_ENABLE_SHELL_TOOLS = "1", VIBE_TRADING_DATA_CACHE = "1", VIBE_TRADING_ALLOWED_WRITE_ROOTS = "${SIGNALS_DIR},${FT_DIR}/user_data/strategies,${HB_DIR},${HOME}/hummingbot/scripts,${HOME}/hummingbot/controllers", VT_MEMORY = "full", VT_MEMORY_CONSOLIDATION = "1", VT_MEMORY_GC = "1", VT_MEMORY_DECAY = "1" }
TOMLEOF
fi

if [ ! -f "${VT_HOME}/grokbot_mcp_config.json" ]; then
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
fi



echo ""
echo "============================================================"
echo "🏆 ติดตั้ง QUANT DREAM TEAM ครบทั้งระบบเสร็จสมบูรณ์!"
echo "============================================================"
echo "🌐 เปิดหน้าเว็บ Master Dashboard (ดูจากคอมเครื่องอื่น หรือมือถือ iPhone/Android ได้เลย):"
echo "   👉 http://127.0.0.1:${DASHBOARD_PORT} (remote access: SSH tunnel / configured Tailscale)"
echo "   🔑 รหัสผ่านเข้าหน้าเว็บ (Dashboard PIN): ${DASHBOARD_PIN}"
echo "   (หากต้องการดูรหัสผ่านนี้อีกครั้ง พิมพ์: cat ~/.vibe-trading/.dashboard_token)"
echo ""
echo "1. 🔬 Vibe-Trading (วิจัย + Alpha 478 ตัว) : ${VT_DIR}"
echo "2. 🐝 Hummingbot Full Git + DeFi Gateway  : ${HOME}/hummingbot & ${HOME}/hummingbot-deploy"
echo "3. 🛡️ Yield TWAP & 24/7 Auto-Guard        : ${HB_DIR}/yield_auto_guard_daemon.py"
echo "4. 🚀 Freqtrade Pyramiding (พอร์ตล่าแจ็กพอต): ${FT_DIR}/user_data/strategies/AlphaRocketPyramiding.py"
echo ""
echo "🤖 ตั้งค่าเชื่อม x.ai/bot (Grok Bot) ให้แล้วอัตโนมัติที่: ~/.grok/config.toml"
echo "============================================================"
