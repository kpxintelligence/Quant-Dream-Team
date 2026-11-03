# หลักฐานการทดลอง Kronos

ตรวจวันที่ 3 พฤศจิกายน 2026 (Asia/Bangkok) การรันโมเดลและบัญชีเป็นงานวิจัยแบบ offline; ยังไม่ผ่านเป้ากำไร 250,000 บาททุกเดือน และไม่เลือกกลยุทธ์ไปใช้เงินจริง

## Source และ runtime

- Clone upstream จริงที่ commit `67b630e67f6a18c9e9be918d9b4337c960db1e9a`; เก็บ inference สามไฟล์พร้อม MIT license และ hashes ใน `vendor/kronos/UPSTREAM.json` ปรับ relative import/whitespace ตามรายการ ไม่ใช้ example downloader ที่ fallback เป็น synthetic data
- `scripts/fetch_kronos_models.py` ผ่านกับ public pinned model snapshots ทั้งสอง ตัว script ตรวจ manifest ตรงกับ weights/config/card ที่ใช้ทดลอง ไม่เรียก paid inference API หรือ API key
- Python 3.12.13 / torch 2.15.0 / numpy 2.5.4 / pandas 2.2.2 บน macOS arm64 ใช้ CPU 4 threads; dependencies แยกใน `.venv-kronos` และตรึงใน `requirements/kronos.lock`
- `scripts/validate_kronos_runtime.py`: numerical fixtures ของ upstream context 256/512 ผ่าน `rtol=1e-5`, maximum relative errors 1.10080e-6 / 7.02945e-7 ตาม `runtime-validation.json` นี่คือการตรวจความเข้ากันได้ของผลคำนวณสองกรณี ไม่ใช่ทุก upstream test หรือการตรวจ GPU/MPS
- Inference จริง 49 วัน × 5 ETF = 245 forecasts, 5 predicted sessions ต่อชุด, เฉลี่ย 3 sampled paths ใช้ 23.282 วินาทีเฉพาะ inference ไม่รวมโหลดโมเดล

## ข้อมูลและบัญชี

- `frozen.json` เก็บเวลา/code/data/model/input hashes ก่อน inference และ evaluation; `inputs.json.gz` มี 128 sessions ที่ปิดแล้วต่อ input ไม่มี future prices ใช้ future session dates เท่านั้น
- ใช้ ETF cache ที่ตรวจ calendar แล้ว 209 sessions ใน ม.ค.–ต.ค. 2026; ข้อมูล/manifest ตรงกับงาน recovery และไม่แก้ snapshot เดิม ไม่มีข้อมูลตลาดที่สร้างขึ้นเพื่อเติมช่องว่าง
- `scripts/validate_kronos_research.py` ตรวจ **18 กรณี / 15,048 marks / 1,953 events / 912 sizing decisions** สร้าง cash/positions/average entry/realized P&L/fee/slippage/opex และ drawdown ใหม่จากราคาต้นทางกับ ledger
- ตรวจ sizing หลังต้นทุน, ไม่กู้เงิน, expense reserve, HWM/floor ไม่ reset, pause/recovery/terminal halt, gap snapshots และ realized profit รายเดือนตรงกับ equity change ไม่มีการเติมเงินต้นเป็นกำไร
- ตรวจ input hashes และ forecast causality ทั้ง 245 ชุด สร้าง signal plans และ forecast metrics ใหม่เอง ตรวจ plans ระหว่าง base/double cost ตรงกัน ปริมาณคำสั่งและเวลาหยุดอาจต่างเพราะต้นทุนเปลี่ยนเส้นทางบัญชี
- Predicted returns ใน output คำนวณด้วย NumPy float32; auditor จำลอง float32 rounding ของการหาร/ลบให้ตรง โดยตรวจค่าต่างไม่เกิน 1e-12 ไม่เปลี่ยน forecast เพื่อให้ยอดตรง
- มี predicted OHLC เรียงผิดนิยาม 67/1,225 แท่ง เก็บค่าจากโมเดลไว้ ไม่แก้ให้ดูสมจริง กฎเทรดใช้ predicted close ที่เป็นบวก/finite เท่านั้น

## ชุดทดสอบ

- `.venv/bin/python tests/test_system.py`: **207 tests ผ่าน** รวม 8 กรณี Kronos ตรวจค่าธรรมเนียมและเงินสำรองก่อน cap, exposure 50/75/99%, gate cash ไม่ renormalize, threshold/ties/invalid forecasts, future-price invariance, invalid source OHLC, hard-floor overshoot และ monthly reconciliation
- Browser QA ใช้ `tests/test_kronos_report_browser.py` ผ่านที่ 320/768/1440px: กราฟสองภาพแสดงจริง, ตาราง 9 base/9 stress/10 เดือน/5 ETF ครบ, ลิงก์หลักฐานเปิดได้ หน้าไม่ล้น viewport และไม่มี page errors ผลและภาพอยู่ใน `browser-validation.json`/`qa-*.png` ตรวจกราฟและ viewport desktop/mobile ด้วยตาประกอบ
- GitHub Actions รันชุดทดสอบหลัก, report browser และ Freqtrade compatibility; สถานะของ commit ที่ merge ดูจาก PR ไม่ใช้ผลโมเดลในเครื่องแทนผล CI

## การตีความผล

ข้อมูลปี 2026 เคยเห็นจากงานก่อนทั้งหมด ผลนี้เป็น diagnostic ไม่ใช่ unseen หรือ forward paper ไม่มีการเลือก winner ที่ยืนยันด้วยข้อมูลใหม่ กรณี top-1 50% ผ่านกรอบย้อนหลังที่ต้นทุน base แต่ไม่ผ่านเมื่อ fee/slippage เท่าตัว ทั้ง 18 กรณีไม่มีกรณีที่ถึงกำไร 250,000 บาททุกเดือนพร้อมผ่านงบความเสี่ยง

ใช้ adjusted total-return units, FX 35 และต้นทุนสมมติ ไม่รวมภาษี/FX จริง/order-book impact/default/downtime/settlement ไม่มีการถอนใช้จริงหรือเปลี่ยน live policy บางกรณีต้นทุนสูงแล้วกำไรมากขึ้นเพราะเส้นทาง halt/re-entry เปลี่ยน ไม่ใช่หลักฐานว่าค่าธรรมเนียมสูงช่วยให้ทำกำไร

การตรวจผลเต็มชุดต้องมี price cache เดิมนอก Git หาก provider แก้ประวัติ ให้บันทึกการทดลองใหม่ ไม่แก้ hashes ของหลักฐานนี้
