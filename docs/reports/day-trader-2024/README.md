# Day Trader: ผลย้อนหลัง 1 ล้านบาท / ปี 2024

**ผลเบื้องต้น: ไม่มีแบบที่กำไรสุทธิใน 126 แบบ ภายใต้ต้นทุนและความเสี่ยงชุดนี้**

ช่วง 2024-01-01 ถึง 2024-12-31 รวม 252 วันซื้อขาย สัญญาณ ORB 5 นาที / จำลอง fill 1 นาที ใช้ Oct–Dec 2023 เริ่มต้นการฝึก ไม่มีคำสั่งเงินจริง

| วิธี | เงินปลายปี (บาท) | กำไร/ขาดทุน | ผลตอบแทน | Max DD | รายการ |
|---|---:|---:|---:|---:|---:|
| Walk-forward | 974,657.90 | -25,342.10 | -2.53% | 2.74% | 50 |
| Default ORB | 899,254.25 | -100,745.75 | -10.07% | 10.24% | 161 |
| Best hindsight | 969,027.80 | -30,972.20 | -3.10% | 3.67% | 108 |
| Cash | 1,000,000.00 | +0.00 | +0.00% | 0.00% | 0 |

![Equity, drawdown and monthly returns](equity.png)

Walk-forward เลือกแบบจาก 3 เดือนก่อนหน้าแล้วตรึงในเดือนใหม่ บัญชีและ risk halt ต่อเนื่อง; Best hindsight เลือกแบบคงที่หลังเห็นครบปีแล้ว จึงมี selection bias สองกรณีนี้ใช้วิธีเลือกต่างกัน ไม่ใช่คู่แข่งที่มีโอกาสรู้อดีตเท่ากัน

แบบคงที่ดีที่สุด: `NVDA_OR60_or_low_3R`; รวมตัวเลือกเงินสดแล้วผู้ชนะคือ `CASH`

| ต้นทุนในบัญชีจำลอง | ค่าธรรมเนียม (บาท) | Slippage + adverse rounding (บาท) |
|---|---:|---:|
| Walk-forward | 18,692.10 | 19,181.58 |
| Default ORB | 70,439.60 | 71,527.40 |
| Best hindsight | 36,059.45 | 36,746.68 |

ค่าธรรมเนียม 0.10% + slippage 0.10% ต่อขา เป็นสมมติฐานการทดลอง ไม่ใช่ราคา broker ที่ยืนยันแล้ว คิด FX คงที่ 35 บาท/USD ไม่รวม FX จริง ภาษี หรือดอกเบี้ยเงินสด การเปลี่ยนต้นทุนต้องรันเลือกกลยุทธ์ใหม่ ไม่สามารถใช้ตัวเลข gross เป็นกำไรที่คาดหวัง

สถานะ `completed-research-with-data-gaps`: ข้อมูล community มี 52 timestamps ขัดแย้งที่กักกันออก; ปีทดสอบขาด 4,883 symbol-minutes รวม AAPL 2024-11-13 ทั้งวัน และมี 6 symbol-sessions ที่ไม่มีราคา flat-by เก็บ coverage ใน JSON ไม่ใช่ข้อมูลผ่าน independent exchange audit ราคาภายในช่องว่างยังไม่ทราบ

ทดสอบเฉพาะ ORB Entry/Exit และ simulator ของ Quant ไม่ใช่ทั้ง 11 skills พร้อมกัน ไม่มี historical news/SEC/PTR snapshots และ universe ไม่ใช่ทั้งตลาดแบบ point-in-time ผลนี้ยังไม่แสดงหลักฐานเพียงพอว่าชุดนี้สร้างกำไรสุทธิภายใต้สมมติฐานที่ทดสอบ

[เปิด HTML พร้อมกราฟ](index.html) · [วิธีทดลองและรันซ้ำ](../../day-trader-backtest-protocol.md) · [JSON](report.json) · [Equity CSV](equity.csv) · [Monthly CSV](monthly.csv) · [Walk-forward trades](trades-walk_forward.csv) · [126-model ranking](ranking.csv)

แหล่งราคา: [ggaddam/OHLCV-1m](https://huggingface.co/datasets/ggaddam/OHLCV-1m), revision `ef1551b11d8ee3e35c7521cf36deee155b43e77d`; hashes และที่มารายเดือนอยู่ใน report.json
