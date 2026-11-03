# กลับเข้าเทรดด้วยงบขาดทุนที่เหลือ

**ยังไม่ผ่านเป้ากำไร 250,000 บาททุกเดือน และยังไม่เลือกใช้กฎใหม่** ทุน 10 ล้านบาท ผล ม.ค.–ต.ค. 2026 แบบ recovery กำไร 370,493.31 บาท เฉลี่ย 37,049.33 บาท ถึงเป้า 1/10 เดือน ต่ำกว่า matched permanent 255,274.19 บาท; adverse drawdown ย้อนหลัง 800,362.28 บาท แต่ gap stress 20% ฝ่าเพดาน 1 ล้านบาท

![ผลเปรียบเทียบและกำไรรายเดือน](comparison.png)

| กรณีแยกบัญชี | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | DD % |
|---|---:|---:|---:|---:|---:|
| กลับเข้าเทรด / งบที่เหลือ ×6 / พัก 5 sessions | 370,493.31 | 37,049.33 | 1/10 | 800,362.28 | 7.23% |
| ขนาดลงทุนเดียวกัน / หยุดถาวรหลังพักครั้งแรก | 625,767.49 | 62,576.75 | 1/10 | 445,181.64 | 4.02% |
| กลับเข้าเทรด / fee และ slippage เท่าตัว | 295,019.85 | 29,501.99 | 1/10 | 813,190.25 | 7.35% |
| ETF เดิม / trigger 800,000 บาท | 1,163,009.95 | 116,300.99 | 1/10 | 882,251.17 | 7.32% |

ทุกกรณีเริ่ม 10 ล้านบาทแยกกัน ห้ามบวกผลข้ามแถว หัก fee/slippage อย่างละ 0.05% ต่อขาและค่าเดินระบบ 5,000 บาท/เดือนแล้ว แต่ไม่มีการถอนเงิน ไม่รวมภาษี, FX จริง, default และ downtime ใช้ total-return units/FX 35 ไม่ใช่หุ้น/ปันผลเงินสดของ broker

## แหล่งกำไรและกฎ

ใช้ ETF rotation `etf-252-1` เดิม สัญญาณจาก closes ที่ผ่านมา เลือก SPY/QQQ/GLD/TLT/DBC/SGOV ด้วย momentum 252 และ SMA200 พร้อม vol target 15% กำไรมาจากผลตอบแทนของสินทรัพย์ ไม่ใช่จากการเปิดบอทหรือการ re-entry เอง

คัด 12 policies: multiple 1/2/4/6 × cooldown 0/5/20 sessions บน **บัญชีต่อเนื่อง 2022–2025** ไม่มี annual reset เลือก `cushion-6-wait-5` จากเดือนถึงเป้าและกำไรรวมเมื่อผ่านกรอบ DD ตาม [protocol](../../recovery-risk-protocol.md) ตรึง source/data/selection hash ก่อนคำนวณปี 2026 และก่อนดาวน์โหลดตุลาคม

Sizing = min(90% equity, multiple × max(0, equity − (HWM − 1m) − ค่าเดินระบบที่เหลือ − 50k)) โดยหัก projected fees/slippage ก่อนตรวจ cap; ×6 ไม่ใช่ leverage เงินสดไม่ได้ดอกเบี้ย ปีพัฒนากัน opex 48 เดือน ปี 2026 กันครบ 12 เดือนแม้ประเมินเพียง 10 เดือน

พักเมื่อ current DD 800k หรือ daily loss เทียบ previous close ถึง min(2%,200k) ขายที่ open ถัดไป หรือ open ปัจจุบันหากเพิ่งตรวจพบ gap รอ 5 sessions แล้ว RECOVERY ด้วย HWM เดิม ไม่ trigger ซ้ำเพราะขาดทุนเดิมเท่านั้น Daily stop ยังทำงานใน RECOVERY กลับ ACTIVE เมื่อ current DD ≤400k และ hard floor 1m ทำให้ DEAD ถาวร ไม่มี reset/เติมทุน ปิดสิ้นเดือนเพื่อรับรู้กำไร แต่ไม่ถอนเงิน

## ช่วงพัฒนาที่ใช้เลือกค่าแล้ว

| กฎ | กำไรรวม 48 เดือน ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | กลับเทรด |
|---|---:|---:|---:|---:|---:|
| cushion-1-wait-0 | 374,629.45 | 7,804.78 | 0/48 | 250,236.11 | 0 |
| cushion-1-wait-5 | 374,629.45 | 7,804.78 | 0/48 | 250,236.11 | 0 |
| cushion-1-wait-20 | 374,629.45 | 7,804.78 | 0/48 | 250,236.11 | 0 |
| cushion-2-wait-0 | 918,342.87 | 19,132.14 | 0/48 | 389,571.79 | 0 |
| cushion-2-wait-5 | 918,342.87 | 19,132.14 | 0/48 | 389,571.79 | 0 |
| cushion-2-wait-20 | 918,342.87 | 19,132.14 | 0/48 | 389,571.79 | 0 |
| cushion-4-wait-0 | 1,737,444.62 | 36,196.76 | 2/48 | 586,442.55 | 2 |
| cushion-4-wait-5 | 1,902,498.18 | 39,635.38 | 2/48 | 586,568.45 | 2 |
| cushion-4-wait-20 | 1,810,624.52 | 37,721.34 | 2/48 | 586,381.23 | 2 |
| cushion-6-wait-0 | 2,480,284.65 | 51,672.60 | 3/48 | 714,890.01 | 3 |
| cushion-6-wait-5 | 2,991,349.63 | 62,319.78 | 4/48 | 704,328.19 | 2 |
| cushion-6-wait-20 | 2,694,603.93 | 56,137.58 | 4/48 | 704,271.85 | 2 |

## ความหมายของปี 2026

ม.ค.–ก.ย. เคยตรวจมาแล้วและเป็นเหตุให้ทดลอง recovery จึงเป็น **diagnostic ไม่ใช่ unseen validation** บัญชีประเมินปี 2026 เริ่ม 10 ล้านบาทในเดือนมกราคมแยกจากบัญชีพัฒนา 2022–2025 ตุลาคมเป็นข้อมูลย้อนหลังเพิ่มเติมเพียงหนึ่งเดือน ดึงหลังตรึง policy ต่อบัญชี/HWM/ค่าใช้จ่ายจากกันยายน ไม่เริ่มใหม่ ผลตุลาคม 32,781.89 บาท ยังไม่ถึงเป้า ไม่มี forward paper หรืองานครบปี

ETF ตุลาคมครบ 22 sessions ทั้ง 6 symbols ใช้ XNYS calendar ตรวจ raw closes และ adjustment ratio 21 overlap sessions ก่อน bridge ที่ 30 ก.ย. แล้วต่อข้อมูลใหม่ เก็บประวัติเดิมทุกแถวไว้ตรงกัน Crypto ตุลาคมยังขาดข้อมูล จึงไม่รวมไว้หรือสร้างแท่งทดแทน

## Gap stress — สมมติทุก ETF ลงทันทีหลังเปิด/ปรับสถานะ

| ลดทันที | Loss จาก HWM ฿ | Snapshot | กรอบ |
|---|---:|---|---|
| 10% | 873,817.71 | 2026-08-04 | ไม่เกินใน snapshot นี้ |
| 20% | 1,072,267.53 | 2026-01-14 | เกิน 1 ล้านบาท |
| 50% | 2,672,638.66 | 2026-01-14 | เกิน 1 ล้านบาท |
| 100% | 5,339,922.82 | 2026-01-14 | เกิน 1 ล้านบาท |

คิด liquidating costs แล้ว ตัวเลขเป็นสถานการณ์ ไม่ใช่ขาดทุนที่เกิดจริงในประวัติหรือ forecast; sizing และ stop ไม่รับประกันขาดทุนสูงสุดในโลกจริง

## ทำซ้ำ

ติดตั้ง dependencies ของงาน backtest จาก `requirements/backtest.txt` และเตรียม cache งานก่อนตาม `scripts/fetch_profit_history.py` และ `scripts/fetch_diversified_history.py` ใช้ snapshot เดิมเพื่อให้ hashes ตรง ข้อมูล raw ไม่ commit ใน Git แต่ manifest, URL/query, hashes และ bridged data provenance อยู่ใน `report.json` และ cache

```sh
.venv/bin/python scripts/validate_recovery_research.py
.venv/bin/python scripts/render_recovery_report.py
.venv/bin/python -m unittest discover -s tests -p 'test_recovery*.py' -v

# รันวิจัยใหม่ลง directory แยก ไม่เขียนทับผลที่ตรึงไว้
.venv/bin/python scripts/run_recovery_research.py --phase develop --output /tmp/quant-recovery-reproduction
.venv/bin/python scripts/fetch_recovery_history.py --selection-dir /tmp/quant-recovery-reproduction --cache /tmp/quant-recovery-data
.venv/bin/python scripts/run_recovery_research.py --phase evaluate --output /tmp/quant-recovery-reproduction --extended-cache /tmp/quant-recovery-data
.venv/bin/python scripts/validate_recovery_research.py --output /tmp/quant-recovery-reproduction --cache /tmp/quant-recovery-data
```

ถ้าแหล่งข้อมูลแก้ประวัติ/factors จน hash เปลี่ยน ให้ทำชุดวิจัยใหม่ ไม่แก้ hash เพื่อให้ผ่าน และอย่าอ้างว่าการ rerun ที่เห็นผลแล้วเป็น unseen test

[ผลรายเดือน](index.html) · [ผล/manifest](report.json) · [selection](selection.json) · [development ledger](development-ledger.json.gz) · [evaluation ledgers](evaluation-ledgers.json.gz) · [ตรวจบัญชี](validation.json) · [หลักฐาน](EVIDENCE.md)
