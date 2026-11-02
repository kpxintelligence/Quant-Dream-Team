# ตรวจรับงานวิจัยกำไร 250,000 บาททุกเดือน

วันที่ตรวจ: 3 พฤศจิกายน 2026 (Asia/Bangkok)

**เป้าหมายยังไม่สำเร็จ**: แบบที่เลือกจากช่วงพัฒนาได้กำไรตาม equity ถึง 250,000 บาทเพียง 1 จาก 12 เดือนในปี 2025 ค่าเฉลี่ย 29,828.87 บาท/เดือนใช้บอกระยะห่างจากเป้า ไม่ได้ใช้แทนเป้า 250,000 บาททุกเดือน และผลนี้ยังไม่พิสูจน์การถอนกำไรใช้เดือนละ 250,000 บาท

## หลักฐาน

- `selection.json`: เลือกหนึ่งแบบจาก 36 แบบด้วยปี 2022–2024 แล้วบันทึกเวลาและ SHA-256 ก่อนรันปี 2025
- `report.json`: มีข้อมูลกำไรรายเดือนที่ปิดสถานะแล้วและการเปลี่ยนแปลง unrealized แยกกัน รวมบัญชี benchmark และ stress ต้นทุน
- `validation.json`: สร้างบัญชีใหม่จากราคา/ledger โดยอิสระ ตรวจ 4 กรณี รวม 8,760 แท่งและ 3,302 เหตุการณ์; เงินสด, fee, funding, ราคา fill, drawdown และ 48 เดือนตรงกัน
- ข้อมูล 370 archives มี checksum จากต้นทาง รวม 10 archives รายวันสำหรับแท่งจริงที่ขาดจากไฟล์รายเดือน ไม่ใช้ราคาที่คาดเดา
- `tests/test_profit_research.py`: ทดสอบ causality/prefix invariance, ราคาอนาคตไม่เปลี่ยนการเทรดอดีต, gap และ same-bar stop, funding ก่อน/หลัง entry, งบเสี่ยง, daily reset/soft sizing, hard halt และ selection ที่ไม่รับปีทดสอบ
- `browser-validation.json` และ `qa-320.png`, `qa-768.png`, `qa-1440.png`: Chromium โหลดกราฟจริงได้ ไม่มี page errors/ล้นแนวนอนของหน้า และตารางมี 4 กรณีกับ 12 เดือนครบ (ตารางบนจอเล็กเลื่อนแนวนอนได้)

## ทำซ้ำจาก environment ใหม่

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements/backtest.txt
.venv/bin/python scripts/fetch_profit_history.py
# selection ที่ commit ไว้จะถูกตรวจ fingerprint และใช้ค่าที่ตรึงไว้เดิม
.venv/bin/python scripts/run_profit_research.py --phase holdout
.venv/bin/python scripts/validate_profit_research.py
.venv/bin/python -m unittest tests.test_profit_research -v
```

ถ้าต้องการตรวจซ้ำขั้นตอนเลือกจากช่วงพัฒนา ให้ใช้ `--phase develop --output /tmp/quant-profit-reproduction` แล้ว `--phase holdout --output /tmp/quant-profit-reproduction` โดยระบุ output เดิม ไม่เขียนทับหลักฐานการเลือกครั้งแรกใน repository

การทดสอบระบบทั้งโครงการใช้ dependencies ใน `requirements/test.lock` และ `python tests/test_system.py` ตาม CI ของโครงการ งานวิจัยนี้ไม่อ่าน broker keys/runtime wallet ไม่เปิด service และไม่เปลี่ยน live lock หรือขีดจำกัดบัญชีใช้งาน
