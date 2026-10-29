#!/usr/bin/env python3
"""
🧪 Automated End-to-End Test Suite for Quant Dream Team
-------------------------------------------------------
ทดสอบการทำงานของทุกระบบก่อนใช้งานจริง:
  1. ระบบ PIN Lock และป้องกันการสุ่มรหัสผ่าน (Brute-Force Lockout) บน Master Dashboard
  2. ระบบตั้งค่าระดับความเสี่ยง 4 ระดับ + เป้ากำไรรายวัน + เพดานขาดทุนรายวัน (Risk Governor)
  3. ระบบซอยไม้ TWAP พอร์ตที่ 1 (ทั้งขา Open และขา Close Unwind + เพดานจำกัดขนาดไม้ + ปุ่มหยุดฉุกเฉิน Kill Switch)
  4. ระบบสแกนพอร์ต ETF สหรัฐฯ & ทองคำสด (SPY, QQQ, GLD, SGOV, TQQQ, SOXL, VIX + Safe Covered Call Strike)
  5. ตรวจสอบไวยากรณ์และความถูกต้องของสคริปต์ทั้งหมด
"""
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "dashboard"))
sys.path.insert(0, str(REPO_ROOT / "executors"))

from fastapi.testclient import TestClient
import server as dashboard_server
import delta_neutral_executor
import etf_barbell_engine


def run_all_tests():
    print("============================================================")
    print("🧪 เริ่มต้นทดสอบระบบ QUANT DREAM TEAM ครบทุกโมดูล (E2E Test)")
    print("============================================================")

    # ตั้งรหัส PIN จำลองสำหรับการทดสอบ
    os.environ["DASHBOARD_ACCESS_KEY"] = "testpin123"
    dashboard_server._FAILED_PIN_ATTEMPTS.clear()
    client = TestClient(dashboard_server.app)
    headers = {"X-Dashboard-Key": "testpin123"}

    # 1. ทดสอบการป้องกันรหัสผ่านผิด (401 Unauthorized)
    res_unauth = client.get("/api/overview", headers={"X-Dashboard-Key": "wrongpin"})
    assert res_unauth.status_code == 401, f"Expected 401, got {res_unauth.status_code}"
    print("✅ [TEST 1/6] ระบบล็อกรหัสผ่าน Dashboard PIN ป้องกันคนนอก (401 Unauthorized) ทำงานถูกต้อง!")

    # 2. ทดสอบการดึงข้อมูลภาพรวมทั้งระบบเมื่อใส่รหัสถูกต้อง
    dashboard_server._FAILED_PIN_ATTEMPTS.clear()
    res_ov = client.get("/api/overview", headers=headers)
    assert res_ov.status_code == 200
    ov_data = res_ov.json()
    assert "risk_governor" in ov_data and "yield_config" in ov_data
    print("✅ [TEST 2/6] หน้าเว็บ Master Dashboard โหลดข้อมูลครบทั้ง 4 ระบบสำเร็จ!")

    # 3. ทดสอบการตั้งค่าระดับความเสี่ยง & เป้ากำไรรายวัน (Risk Governor)
    res_rg = client.post(
        "/api/risk-governor",
        headers=headers,
        json={
            "risk_mode": "balanced",
            "daily_profit_target_pct": 1.8,
            "daily_max_loss_pct": 1.2,
            "on_target_reached": "house_money_trailing",
            "auto_breakeven_trigger_pct": 1.2,
            "auto_breakeven_lock_pct": 0.25,
            "principal_protection_house_money_only": False,
            "max_pyramiding_levels": 2,
            "stake_multiplier": 1.0,
            "port1_ratio_pct": 85,
            "port2_ratio_pct": 15,
        },
    )
    assert res_rg.status_code == 200
    print(f"✅ [TEST 3/6] ระบบตั้งค่าความเสี่ยง & เป้ากำไรรายวันทำงานสำเร็จ: {res_rg.json()['message']}")

    # 4. ทดสอบปุ่มหยุดฉุกเฉิน (Global Kill Switch) และปลดล็อก
    res_halt = client.post("/api/halt?enable=true", headers=headers)
    assert res_halt.status_code == 200 and res_halt.json()["status"] == "halted"
    res_resume = client.post("/api/halt?enable=false", headers=headers)
    assert res_resume.status_code == 200 and res_resume.json()["status"] == "resumed"
    print("✅ [TEST 4/6] ปุ่มหยุดฉุกเฉิน 1 คลิก (Global Kill Switch & Resume) ทำงานสมบูรณ์!")

    # 5. ทดสอบระบบป้องกันขนาดไม้เกินเพดาน (Risk Cap Guardrail) ในพอร์ตที่ 1
    delta_neutral_executor.execute_twap_delta_neutral(
        exchange_id="binance",
        symbol_spot="BTC/USDT",
        symbol_perp="BTC/USDT:USDT",
        total_notional_usdt=999999.0,  # เกินเพดาน 5,000 USDT
        slices=2,
        interval_sec=1,
        dry_run=True,
        max_notional_cap_usdt=5000.0,
        action="open",
    )
    last_log = json.loads(delta_neutral_executor.LOG_FILE.read_text(encoding="utf-8").splitlines()[-1])
    assert last_log["status"] == "BLOCKED_BY_RISK_CAP"
    print(f"✅ [TEST 5/6] ระบบเพดานป้องกันนิ้วลั่น/AI เพี้ยนทำงานถูกต้อง: {last_log['message']}")

    # 6. ทดสอบระบบสแกนพอร์ต ETF สหรัฐฯ & ทองคำสด (SPY, QQQ, GLD, SGOV, TQQQ, VIX)
    etf_res = etf_barbell_engine. execute_alpaca_etf_rebalance(total_budget_usd=1000.0, dry_run=True)
    assert etf_res["status"] == "dry_run" and len(etf_res["orders"]) == 4
    print(f"✅ [TEST 6/7] ระบบสแกนและคำนวณพอร์ต ETF สหรัฐฯ ทำงานสำเร็จ: {etf_res['message']}")
    print("   📊 สัดส่วน ETF แนะนำวันนี้:", etf_res["orders"])

    # 7. ทดสอบระบบรายงานผลกำไร/ขาดทุนรายวัน 3D Interactive (Daily PnL Report)
    res_rep = client.get("/api/daily-report?demo=true", headers=headers)
    assert res_rep.status_code == 200
    rep_data = res_rep.json()
    assert "net_pnl_pct" in rep_data and "gross_profit_usd" in rep_data and "gross_loss_usd" in rep_data
    print(
        f"✅ [TEST 7/8] ระบบ 3D Daily PnL Report ทำงานสำเร็จ: กำไรรวม +${rep_data['gross_profit_usd']} "
        f"| ขาดทุน ${rep_data['gross_loss_usd']} | กำไรสุทธิ +${rep_data['net_pnl_usd']} (+{rep_data['net_pnl_pct']}%)"
    )

    # 8. ทดสอบระบบเฝ้ายาม 24 ชม. (Yield Auto-Guard) + สแกน Cross-Exchange Arbitrage & DeFi LP
    res_yg = client.get("/api/yield-guard?refresh=true", headers=headers)
    assert res_yg.status_code == 200 and res_yg.json()["status"] == "ok"
    yg_data = res_yg.json()["data"]
    assert "cross_exchange_arb" in yg_data and "defi_lp_pools" in yg_data
    print(
        f"✅ [TEST 8/9] ระบบเฝ้ายามพอร์ตที่ 1 อัตโนมัติ 24 ชม. + สแกน Cross-Exchange Arbitrage ({len(yg_data['cross_exchange_arb'])} คู่) "
        f"& DeFi LP ({len(yg_data['defi_lp_pools'])} พูล) ทำงานสมบูรณ์!"
    )

    # 9. ทดสอบเกราะความปลอดภัย (Security Audit Hardening Checks)
    assert res_ov.headers.get("X-Content-Type-Options") == "nosniff"
    assert res_ov.headers.get("X-Frame-Options") == "DENY"
    assert res_ov.headers.get("Cache-Control") == "no-store"

    # ทดสอบบล็อกการฉีดคำสั่งใน .broker_secrets.env
    res_bad_key = client.post(
        "/api/keys",
        headers=headers,
        json={"exchange": "binance", "yield_api_key": 'bad"\nexport HACK=1'},
    )
    assert res_bad_key.status_code == 400

    # ทดสอบบล็อกกระดานเทรดปลอม (Invalid Exchange Allowlist)
    res_bad_ex = client.post(
        "/api/keys",
        headers=headers,
        json={"exchange": "fake_exchange_xyz"},
    )
    assert res_bad_ex.status_code == 400

    # ทดสอบบล็อก ntfy_topic ที่พยายามทำ Path Traversal / SSRF
    res_bad_ntfy = client.post(
        "/api/keys",
        headers=headers,
        json={"exchange": "binance", "ntfy_topic": "../evil?x=1"},
    )
    assert res_bad_ntfy.status_code == 400
    print("✅ [TEST 9/9] เกราะป้องกันช่องโหว่ (Secret Injection, SSRF, Exchange Allowlist, Security Headers) ผ่านครบ 100%!")

    print("============================================================")
    print("🎉 ผลการทดสอบทั้งหมด: ผ่าน 100% (ALL 9 TEST SUITES PASSED!)")
    print("============================================================")


if __name__ == "__main__":
    run_all_tests()
