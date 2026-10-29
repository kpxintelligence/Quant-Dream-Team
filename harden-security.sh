#!/usr/bin/env bash
# ==============================================================================
# 🛡️ QUANT DREAM TEAM — Tailscale & Zero-Trust Security Hardening Script
# ==============================================================================
# สคริปต์เสริมเกราะความปลอดภัยระดับสูงสุดสำหรับ Hostinger VPS (Ubuntu / Debian):
#   1. ติดตั้งและเชื่อมต่อ Tailscale (VPN ส่วนตัวแบบ Zero-Trust)
#   2. ล็อกหน้าเว็บ Master Dashboard (Port 8800) ให้เข้าได้เฉพาะผ่าน Tailscale เท่านั้น
#      (จำกัดการเข้าถึงตามการตั้งค่า Tailscale และ firewall)
#   3. ตั้งค่ากำแพงไฟ UFW (บล็อกพอร์ตขาเข้าสาธารณะทั้งหมด ยกเว้น Tailscale + จำกัดความถี่ SSH)
#   4. ติดตั้ง Fail2Ban (แบน IP แฮกเกอร์ที่พยายามสุ่มรหัสผ่าน SSH อัตโนมัติ)
#   5. ล็อกสิทธิ์ไฟล์ความลับทั้งหมดใน ~/.vibe-trading เป็น chmod 600
# ==============================================================================

set -euo pipefail

DASHBOARD_PORT="${DASHBOARD_PORT:-8800}"
VT_HOME="${HOME}/.vibe-trading"
DB_DIR="${HOME}/quant-dashboard"
VT_DIR="${HOME}/Vibe-Trading"

echo "============================================================"
echo "🛡️ เริ่มต้นเสริมเกราะความปลอดภัย (Tailscale + UFW + Fail2Ban)"
echo "============================================================"

# --- 1. ติดตั้ง Tailscale (ถ้ายังไม่มี) ---
echo "🔒 [1/5] กำลังตรวจสอบและติดตั้ง Tailscale..."
if ! command -v tailscale >/dev/null 2>&1; then
    curl -fsSL https://tailscale.com/install.sh | sh
fi

if ! tailscale status >/dev/null 2>&1; then
    echo "👉 กรุณาคลิกลิงก์ด้านล่างเพื่อล็อกอิน Tailscale (ใช้อีเมลเดียวกับในมือถือ):"
    sudo tailscale up
fi

TS_IP="$(tailscale ip -4 | head -n 1 || true)"
if [ -z "${TS_IP}" ]; then
    echo "⚠️ ยังไม่ได้เชื่อมต่อ Tailscale กรุณารัน 'sudo tailscale up' แล้วรันสคริปต์นี้อีกครั้ง"
    exit 1
fi
echo "✅ เชื่อมต่อ Tailscale สำเร็จ! เลข IP ส่วนตัวของ VPS คือ: ${TS_IP}"

# --- 2. ติดตั้ง UFW Firewall + Fail2Ban ---
echo "🧱 [2/5] กำลังติดตั้งกำแพงไฟ UFW และระบบป้องกันแฮกเกอร์ Fail2Ban..."
if command -v apt-get >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    sudo apt-get update -y
    sudo apt-get install -y ufw fail2ban unattended-upgrades
fi

# --- 3. ตั้งค่า UFW ให้รับเฉพาะวง Tailscale และป้องกัน SSH Brute-Force ---
echo "🛡️ [3/5] กำลังตั้งค่ากฎกำแพงไฟ (UFW Zero-Trust Rules)..."
if command -v ufw >/dev/null 2>&1; then
    sudo ufw default deny incoming
    sudo ufw default allow outgoing
    # อนุญาต SSH แต่จำกัดความถี่ป้องกันบอทสุ่มรหัส
    sudo ufw limit 22/tcp
    # อนุญาตทุกพอร์ตที่วิ่งผ่านวงแลนส่วนตัวของ Tailscale เท่านั้น
    sudo ufw allow in on tailscale0
    # บล็อกพอร์ต 8800 จากอินเทอร์เน็ตสาธารณะภายนอก
    sudo ufw deny "${DASHBOARD_PORT}/tcp"
    sudo ufw --force enable
fi

# --- 4. เปิดใช้งาน Fail2Ban สำหรับป้องกัน SSH ---
echo "🚨 [4/5] กำลังเปิดใช้งาน Fail2Ban..."
if command -v systemctl >/dev/null 2>&1 && [ -d /etc/fail2ban ]; then
    sudo tee /etc/fail2ban/jail.local > /dev/null <<'F2BEOF'
[DEFAULT]
bantime = 1h
findtime = 10m
maxretry = 5

[sshd]
enabled = true
port = ssh
logpath = %(sshd_log)s
backend = %(sshd_backend)s
F2BEOF
    sudo systemctl enable fail2ban
    sudo systemctl restart fail2ban
fi

# --- 5. ผูก Master Dashboard เข้ากับ Tailscale IP เท่านั้น ---
echo "🔐 [5/5] กำลังล็อกให้ Master Dashboard รับคำสั่งเฉพาะจากวง Tailscale (${TS_IP})..."
if command -v systemctl >/dev/null 2>&1 && [ -f /etc/systemd/system/quant-dream-dashboard.service ]; then
    sudo tee /etc/systemd/system/quant-dream-dashboard.service > /dev/null <<SVCEOF
[Unit]
Description=Quant Dream Team Master Command Center Dashboard (Tailscale Locked)
After=network.target tailscaled.service
Wants=tailscaled.service

[Service]
Type=simple
User=${USER}
WorkingDirectory=${DB_DIR}
Environment=DASHBOARD_HOST=${TS_IP}
Environment=DASHBOARD_PORT=${DASHBOARD_PORT}
ExecStart=${VT_DIR}/.venv/bin/python ${DB_DIR}/server.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SVCEOF
    sudo systemctl daemon-reload
    sudo systemctl restart quant-dream-dashboard.service
fi

# ล็อกสิทธิ์ไฟล์ความลับทั้งหมดอีกรอบ
mkdir -p "${VT_HOME}"
chmod 700 "${VT_HOME}"
find "${VT_HOME}" -maxdepth 1 -type f -name ".*" -exec chmod 600 {} + 2>/dev/null || true

DASHBOARD_PIN="$(cat "${VT_HOME}/.dashboard_token" 2>/dev/null || echo 'ดูใน ~/.vibe-trading/.dashboard_token')"

echo ""
echo "============================================================"
echo "✅ เสริมเกราะความปลอดภัย Zero-Trust ตั้งค่าแล้ว — ตรวจการเชื่อมต่อและกฎ firewall ก่อนใช้งาน!"
echo "============================================================"
echo "🔒 ตอนนี้คนนอกบนอินเทอร์เน็ตไม่สามารถมองเห็นพอร์ต ${DASHBOARD_PORT} ของคุณได้อีกต่อไป"
echo "📱 เปิดแอป Tailscale ในมือถือ/คอม แล้วเข้า Dashboard ผ่านลิงก์ส่วนตัวนี้เท่านั้น:"
echo "   👉 http://${TS_IP}:${DASHBOARD_PORT}"
echo "   🔑 รหัสผ่านเข้าหน้าเว็บ (Dashboard PIN): ${DASHBOARD_PIN}"
echo "============================================================"
