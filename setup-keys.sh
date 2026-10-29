#!/usr/bin/env bash
# ==============================================================================
# 🔐 ตู้เซฟตั้งค่า API Key โบรกเกอร์แบบปลอดภัย (Interactive Vault Wizard)
# - ซ่อนตัวอักษรเวลาวางคีย์บนหน้าจอ (ไม่โชว์บนจอ และไม่ค้างใน bash history)
# - ล็อกสิทธิ์ไฟล์ chmod 600 (อ่านได้เฉพาะเจ้าของเครื่อง)
# - ไม่ต้องส่ง API Key ผ่านแชท AI
# ==============================================================================

set -euo pipefail

VT_HOME="${HOME}/.vibe-trading"
SECRETS_FILE="${VT_HOME}/.broker_secrets.env"
SIGNALS_FILE="${VT_HOME}/signals/yield_vault_target.json"

mkdir -p "${VT_HOME}/signals"

echo "============================================================"
echo "🔐 ตู้เซฟตั้งค่า API Key โบรกเกอร์แบบปลอดภัย (ซ่อนรหัสอัตโนมัติ)"
echo "============================================================"
echo "⚠️ กฎเหล็กก่อนสร้างคีย์ในเว็บ Binance / OKX:"
echo "  1. ห้ามติ๊กช่อง 'Enable Withdrawals (อนุญาตให้ถอนเงิน)' เด็ดขาด!"
echo "  2. ให้ล็อก IP (Restrict access to trusted IPs) เป็นเลข IP ของ VPS เครื่องนี้:"
echo "     👉 IP ของเครื่องคุณคือ: $(curl -s ifconfig.me || echo 'ดูในหน้าเว็บ VPS')"
echo "============================================================"
echo ""

read -rp "เลือกโบรกเกอร์ (พิมพ์ binance หรือ okx) [กด Enter = binance]: " BROKER_NAME
BROKER_NAME="${BROKER_NAME:-binance}"

echo ""
echo "📋 ขั้นที่ 1: ใส่คีย์สำหรับพอร์ตที่ 1 (Yield-Vault เก็บค่าเช่าความเสี่ยงต่ำ)"
read -rsp "👉 คลิกขวาวาง API Key (จะไม่โชว์ตัวอักษร วางเสร็จกด Enter ได้เลย): " YIELD_KEY
echo " ✅ รับค่าแล้ว"
read -rsp "👉 คลิกขวาวาง Secret Key (วางเสร็จกด Enter ได้เลย): " YIELD_SECRET
echo " ✅ รับค่าแล้ว"

echo ""
echo "📋 ขั้นที่ 2: ใส่คีย์สำหรับพอร์ตที่ 2 (Alpha-Rocket พอร์ตซิ่ง) [ถ้าใช้คีย์เดียวกัน กด Enter ข้ามได้]"
read -rsp "👉 คลิกขวาวาง API Key พอร์ต 2 (หรือกด Enter ข้าม): " ALPHA_KEY
echo " ✅"
read -rsp "👉 คลิกขวาวาง Secret Key พอร์ต 2 (หรือกด Enter ข้าม): " ALPHA_SECRET
echo " ✅"

echo ""
read -rp "ต้องการเริ่มที่โหมดไหน? (พิมพ์ 1 = โหมดจำลองไม่ใช้เงินจริง, พิมพ์ 2 = เทรดเงินจริง) [กด Enter = 1]: " RUN_MODE
RUN_MODE="${RUN_MODE:-1}"

if [ "${RUN_MODE}" = "2" ]; then
    DRY_RUN_BOOL="false"
    MODE_LABEL="LIVE (เทรดเงินจริง)"
else
    DRY_RUN_BOOL="true"
    MODE_LABEL="DRY-RUN (โหมดจำลองปลอดภัย ไม่เสียเงินจริง)"
fi

umask 077
cat > "${SECRETS_FILE}" <<EOF
export BROKER_EXCHANGE="${BROKER_NAME}"
export YIELD_API_KEY="${YIELD_KEY}"
export YIELD_API_SECRET="${YIELD_SECRET}"
export ALPHA_API_KEY="${ALPHA_KEY:-${YIELD_KEY}}"
export ALPHA_API_SECRET="${ALPHA_SECRET:-${YIELD_SECRET}}"
EOF
chmod 600 "${SECRETS_FILE}"

cat > "${SIGNALS_FILE}" <<EOF
{
  "exchange": "${BROKER_NAME}",
  "symbol_spot": "BTC/USDT",
  "symbol_perp": "BTC/USDT:USDT",
  "total_notional_usdt": 1000.0,
  "twap_slices": 5,
  "interval_sec": 10,
  "dry_run": ${DRY_RUN_BOOL},
  "updated_by": "safe_wizard"
}
EOF

echo ""
echo "============================================================"
echo "✅ บันทึกคีย์เข้าตู้เซฟเรียบร้อย! (โหมดปัจจุบัน: ${MODE_LABEL})"
echo "🔒 ล็อกสิทธิ์ไฟล์ปลอดภัยที่: ${SECRETS_FILE}"
echo "============================================================"
