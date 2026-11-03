# หลักฐานการทดลอง recovery

ตรวจวันที่ 3 พฤศจิกายน 2026 (Asia/Bangkok) งานวิจัยรอบนี้เสร็จ แต่ **เป้ากำไร 250,000 บาททุกเดือนยังไม่สำเร็จ และไม่เลือกกฎใหม่ไปใช้จริง**

- `python tests/test_system.py`: ผ่าน 199 tests รวม 15 กรณีใหม่ ตรวจ HWM/floor ต่อเนื่อง, projected costs ก่อน sizing, expense reserve, daily loss ใน recovery, permanent halt, gap overshoot ที่ไม่ตัดตัวเลขให้พอดีกรอบ, cash/realized reconciliation, future-price invariance, การคัดเฉพาะ 2022–2025 และ adjustment bridge ที่ปฏิเสธข้อมูลเดิมเปลี่ยน
- ตรึง 12 policies และคัดบนบัญชีต่อเนื่อง 48 เดือน เริ่ม 10 ล้านบาทครั้งเดียว ได้ `cushion-6-wait-5`; ไม่มีการปรับค่าเมื่อเห็นผลปี 2026 ชุดนี้
- `selection.json` บันทึก source/data hashes และเวลา freeze ก่อน fetch ETF ตุลาคม (`additional_dataset.sources[*].fetched_at`) และก่อนสร้างผลปี 2026 ค่า hash ของ source รุ่นก่อนยังตรง ไม่แก้ engine/reports ที่ตรึงในงานก่อน
- ข้อมูล ETF ตุลาคม 22 sessions × 6 symbols ผ่าน XNYS calendar; bridge ตรวจ 21 September overlap sessions ทุกตัว scale เท่ากับ 1 และ relative error 0 ใน snapshot นี้ ประวัติถึงกันยายนคงเดิมทุกแถว ไม่เติมข้อมูล crypto ที่ขาด
- `scripts/validate_recovery_research.py` สร้าง cash, position quantity, average entry, realized profit, fees/slippage, opex และ drawdown จาก ledger/ราคาต้นทางใหม่ รวม **7,147 marks / 1,332 events / 705 sizing decisions** ทั้งบัญชีพัฒนาและ 4 กรณีประเมิน ตรวจ realized P&L ตรง equity P&L รายเดือน และเงินต้นไม่ถูกนับเป็นกำไร
- Audit ตรวจ cap หลังต้นทุนและ shock 10/20/50/100% ของทุกจุดหลังปรับสถานะ ต้นทุนสมมติรวมแล้ว; selected recovery มี snapshot gap 20% loss เกิน 1 ล้านบาท แม้ historical drawdown ผ่าน จึงไม่อ้างรับประกันความเสี่ยงสูงสุด
- เปรียบเทียบ matched permanent: trade/expense events เหมือนกันถึงจุดพักครั้งแรก แล้วต่างกันเฉพาะการกลับเทรด ผลกำไรลดลง 255,274.19 บาท ผลนี้ไม่ใช่หลักฐานว่า re-entry ช่วยสร้างรายได้
- Rerun ช่วง ม.ค.–ก.ย. ด้วย snapshot เดิมและ expense horizon 12 เดือน ให้ trace/events/decisions ตรงกับ prefix ของ ม.ค.–ต.ค. ทั้งหมด ตุลาคมไม่ได้ reset บัญชี/HWM ส่วนบัญชีปี 2026 เริ่ม 10 ล้านบาทใหม่ในเดือนมกราคมแยกจากบัญชีพัฒนา
- `python tests/test_recovery_report_browser.py`: Chromium ที่ 320/768/1440px ผ่าน กราฟโหลด/แสดงจริง หน้าไม่ overflow ไม่มี page errors ตารางครบ 4 กรณี / 10 เดือน / 12 development policies / 4 gap scenarios มีลิงก์เปิดภาพกราฟเต็มขนาด ตรวจด้วยตาจากกราฟและภาพ viewport ของ desktop/mobile แล้ว
- ภาพและผล browser อยู่ใน `qa-*.png` และ `browser-validation.json`; browser check เพิ่มใน GitHub Actions แล้ว สถานะ CI ให้ตรวจจาก PR ของ commit ที่ merge
- `git diff --check` และ compileall ของ `quant_core`, `scripts`, `tests` ผ่าน

Fee/slippage เป็นสมมติฐาน ไม่ใช่ quote broker; ETF เป็น total-return units; ไม่รวมภาษี/FX จริง/default/downtime/settlement และยังไม่มีการถอนเงิน ผล ม.ค.–ก.ย. 2026 เป็น diagnostic เพราะเคยเห็นแล้ว ตุลาคมเป็นเพียงหนึ่งเดือนย้อนหลังเพิ่มเติม ไม่ใช่ forward paper หรือผลครบปี ไม่มีคำสั่งเงินจริงหรือการเปลี่ยน live policy

การทำซ้ำต้องใช้ cache/hash เดิม การดาวน์โหลดปัจจุบันอาจได้ข้อมูลที่ผู้ให้บริการแก้ไข ให้เก็บเป็นงานใหม่และอย่าแก้ hash ของชุดนี้เพื่อให้ผ่าน validator
