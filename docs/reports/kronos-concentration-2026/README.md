# ทดลอง Kronos และการใช้ทุนในกลยุทธ์เดียว

รัน Kronos-small จริงในเครื่องแล้ว: 49 วันตัดสินใจ × 5 ETF = 245 forecasts ใช้ CPU รวม 23.28 วินาที (ไม่รวมโหลดโมเดล) ทุก input มีเพียง 128 sessions ที่ปิดแล้ว โมเดลสร้าง 5 sessions ข้างหน้า เฉลี่ย 3 paths ด้วย seed ที่ตรึง

**ยังไม่ผ่านกำไร 250,000 บาททุกเดือน** กรณี Kronos top-1 ใช้ทุน 50% ได้กำไรรวม 972,590.60 บาท เฉลี่ย 97,259.06 บาท/เดือน ถึงเป้า 2/10 เดือน adverse DD 776,651.60 บาท ต้นทุนเท่าตัวทำให้กรณี 50% เหลือกำไร 235,949.65 บาท และ adverse DD 1,001,908.14 บาท เกินกรอบเล็กน้อย จึงยังไม่เลือกผลนี้เป็นกลยุทธ์พร้อมใช้เงินจริง

![Equity และกำไรรายเดือน](comparison.png)

| วิธี | เป้าสัดส่วน ETF | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | กรอบ 1 ล้าน/10% |
|---|---:|---:|---:|---:|---:|---|
| Momentum เดิม | 50% | 71,106.56 | 7,110.66 | 1/10 | 1,007,519.46 | เกินกรอบ |
| Momentum เดิม | 75% | 508,713.41 | 50,871.34 | 1/10 | 1,136,554.68 | เกินกรอบ |
| Momentum เดิม | 99% | 1,047,929.31 | 104,792.93 | 2/10 | 1,171,440.36 | เกินกรอบ |
| Momentum + Kronos กรองจังหวะ | 50% | -280,333.62 | -28,033.36 | 1/10 | 1,011,199.10 | เกินกรอบ |
| Momentum + Kronos กรองจังหวะ | 75% | -17,586.78 | -1,758.68 | 2/10 | 1,070,559.28 | เกินกรอบ |
| Momentum + Kronos กรองจังหวะ | 99% | 332,586.92 | 33,258.69 | 2/10 | 1,082,959.51 | เกินกรอบ |
| Kronos เลือก ETF หนึ่งตัว | 50% | 972,590.60 | 97,259.06 | 2/10 | 776,651.60 | ผ่านย้อนหลัง |
| Kronos เลือก ETF หนึ่งตัว | 75% | 1,056,196.54 | 105,619.65 | 4/10 | 1,018,092.98 | เกินกรอบ |
| Kronos เลือก ETF หนึ่งตัว | 99% | 568,623.96 | 56,862.40 | 1/10 | 1,149,379.53 | เกินกรอบ |

แต่ละแถวมีทุนเริ่ม 10 ล้านบาทแยกกัน ห้ามบวกกำไรระหว่างแถว Momentum มี ETF/SGOV ภายในตะกร้า ส่วน top-1 ถือหนึ่ง ETF หรือ cash ค่าสัดส่วนคำนวณใหม่ทุกครั้งพร้อมต้นทุน เก็บ HWM ตลอดบัญชี ไม่ reset เมื่อพักหรือเปลี่ยนเดือน และไม่ใช้ leverage

## เพิ่มต้นทุนเท่าตัว โดยใช้ forecast และ signal plan เดิม

| วิธี | เป้าสัดส่วน ETF | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | กรอบ 1 ล้าน/10% |
|---|---:|---:|---:|---:|---:|---|
| Momentum เดิม | 50% | 17,559.05 | 1,755.91 | 1/10 | 1,048,416.92 | เกินกรอบ |
| Momentum เดิม | 75% | 656,688.78 | 65,668.88 | 1/10 | 1,009,544.74 | เกินกรอบ |
| Momentum เดิม | 99% | 1,498,081.35 | 149,808.13 | 1/10 | 1,012,478.67 | เกินกรอบ |
| Momentum + Kronos กรองจังหวะ | 50% | -365,215.86 | -36,521.59 | 1/10 | 1,016,474.44 | เกินกรอบ |
| Momentum + Kronos กรองจังหวะ | 75% | -42,591.33 | -4,259.13 | 2/10 | 1,037,144.07 | เกินกรอบ |
| Momentum + Kronos กรองจังหวะ | 99% | 298,336.27 | 29,833.63 | 2/10 | 1,028,793.63 | เกินกรอบ |
| Kronos เลือก ETF หนึ่งตัว | 50% | 235,949.65 | 23,594.97 | 2/10 | 1,001,908.14 | เกินกรอบ |
| Kronos เลือก ETF หนึ่งตัว | 75% | 763,127.74 | 76,312.77 | 4/10 | 1,037,776.34 | เกินกรอบ |
| Kronos เลือก ETF หนึ่งตัว | 99% | 590,788.06 | 59,078.81 | 1/10 | 1,069,337.84 | เกินกรอบ |

ต้นทุนเปลี่ยนเวลาหยุด/กลับเทรด จึงมีบางแถวกำไรมากขึ้นแม้ต้นทุนสูงขึ้น ผลนั้นยังเกินงบขาดทุน และไม่ได้พิสูจน์ว่าค่าธรรมเนียมเพิ่มช่วยกลยุทธ์ ไม่มีการเลือกค่าใหม่เพื่อให้ stress ดูดี

## คุณภาพ forecast

![ความแม่นของราคาและทิศทาง](forecast-quality.png)

MAE ของผลตอบแทน 5 sessions แพ้การคาดว่าราคาคงเดิมทั้ง 5 ETF มี OHLC ที่ไม่เรียงตามนิยาม 67/1,225 แท่งใน output โดยไม่แก้ให้ดูดี ใช้เฉพาะ predicted close ในกฎเข้า ไม่ใช้ high/low ที่พยากรณ์เป็น stop ตัวอย่าง forecast มีช่วงเป้าหมายทับซ้อนกัน จึงไม่ใช่ 245 observations ที่อิสระทางสถิติ

ปี 2026 เป็นช่วงที่เคยดูผลมาแล้วทั้งหมด ผลนี้เป็น **diagnostic** ใช้รุ่นโมเดล/tokenizerที่เผยแพร่ก่อนปี 2026 ตาม metadata แต่ไม่ได้ตรวจ corpus การฝึกทั้งหมดเอง ไม่ได้ fine-tune ไม่ใช่ unseen หรือ forward paper และยังไม่เลือกใช้เงินจริง

## ทำซ้ำ

ดู [การติดตั้งและแกนการทำงาน](../../kronos-integration.md) สำหรับ optional Python 3.12 environment, pinned models และขอบเขต repo ที่นำมาใช้

```sh
# ตรวจผลที่บันทึกไว้ด้วย cache เดิม ไม่เรียกโมเดลใหม่
.venv/bin/python scripts/validate_kronos_research.py
.venv/bin/python scripts/render_kronos_report.py

# ทดลองซ้ำใน output แยก ผลที่เห็นแล้วไม่กลับเป็น unseen
.venv/bin/python scripts/run_kronos_research.py --phase prepare --directory /tmp/quant-kronos-reproduction
.venv-kronos/bin/python scripts/predict_kronos_research.py --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/run_kronos_research.py --phase evaluate --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/validate_kronos_research.py --directory /tmp/quant-kronos-reproduction
```

Code/data/model/input hashes และเวลาอยู่ใน `frozen.json`; forecasts ไม่ได้รับ future prices, actual returns ถูกคำนวณภายหลังใน evaluate โดยใช้ cache แยก ไม่แอบเรียกข้อมูลปัจจุบันจาก provider ระหว่าง simulation

Fee/slippage base อย่างละ 0.05% ต่อขา (stress 0.10%), opex 5,000 บาท/เดือน, FX 35 สมมติ ไม่มีถอนเงิน/ภาษี/FX จริง/default/downtime/settlement/order-book impact; ใช้ ETF total-return units ที่หักค่าเข้าปิดรวมแล้ว

[รายงานรายเดือน](index.html) · [กติกา](../../kronos-research-protocol.md) · [frozen inputs/config](frozen.json) · [forecasts](forecasts.json) · [บัญชี](ledgers.json.gz) · [ตรวจบัญชี](validation.json) · [ตรวจโมเดลจริง](runtime-validation.json)
