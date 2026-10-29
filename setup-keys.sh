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
python3 - "${SECRETS_FILE}" "${BROKER_NAME}" "${YIELD_KEY}" "${YIELD_SECRET}" "${ALPHA_KEY:-${YIELD_KEY}}" "${ALPHA_SECRET:-${YIELD_SECRET}}" <<'PYEOF'
import os
import sys

secrets_path, broker, y_key, y_sec, a_key, a_sec = sys.argv[1:7]
allowed = {"binance", "okx", "bybit", "bitget", "gate", "kucoin", "hyperliquid"}
broker = broker.strip().lower() or "binance"
if broker not in allowed:
    raise SystemExit(f"Unsupported exchange: {broker}")

def clean(v: str) -> str:
    v = v.strip()
    if any(ch in v for ch in ('\r', '\n', '\0', '"', '$', '`', '\\')):
        raise SystemExit("Invalid characters detected in API key/secret")
    return v

lines = [
    f'export BROKER_EXCHANGE="{broker}"',
    f'export YIELD_API_KEY="{clean(y_key)}"',
    f'export YIELD_API_SECRET="{clean(y_sec)}"',
    f'export ALPHA_API_KEY="{clean(a_key)}"',
    f'export ALPHA_API_SECRET="{clean(a_sec)}"',
]
with open(secrets_path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
os.chmod(secrets_path, 0o600)
PYEOF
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
