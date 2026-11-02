# หลักฐานการตรวจงานวิจัยหลายกลไก

ตรวจวันที่ 3 พฤศจิกายน 2026 (Asia/Bangkok) งานวิจัยและรายงานเสร็จ แต่ **เป้ากำไร 250,000 บาททุกเดือนยังไม่สำเร็จ**

- Unit/system suite: `python tests/test_system.py` ผ่าน 184 tests รวม 12 กรณีใหม่สำหรับ capital accounting, hedge/funding, การใช้ข้อมูลอดีต, allocation/risk budget และ monthly realized gate
- `scripts/validate_diversified_research.py`: ตรวจการเลือกจากปี 2022–2025 และสร้างบัญชีจาก ledger/ราคาต้นทางใหม่ ตรวจ fees, slippage, funding, spot/futures cash, realized P&L, mark-to-market และ drawdown ของกรณีใหม่ รวม 8,235 marks / 73 events; breakout comparator ตรวจยอด wallet สุดท้ายและ funding ด้วย source จริง (ไม่ได้อ้างว่า validator ใหม่นี้ตรวจ drawdown ของ comparator ซ้ำครบทุกแท่ง)
- พอร์ตใหม่รวมทุน 10 ล้านบาทเพียงก้อนเดียว ค่าเดินระบบรวม 45,000 บาทใน 9 เดือน ไม่คูณจำนวนบอท และงบ trigger รวม 800,000 บาทไม่เพิ่มตามจำนวนบัญชีย่อย
- Browser: `browser-validation.json` ตรวจ Chromium ที่ 320/768/1440px กราฟโหลดจริง ไม่มี page error/หน้า overflow ตารางมี 6 กรณี, 9 เดือน และ 4 ปีพัฒนาครบ; ภาพเต็มอยู่ที่ `qa-*.png`
- ดูกราฟและหน้า report จริงแล้ว กำไรเดือนมกราคมและช่วงถือเงินสดหลัง halt แสดงแยกชัด ไม่เรียกค่าเฉลี่ย 129,778.88 บาทว่าเงินที่ได้รับทุกเดือน
- `git diff --check` และ compileall ของ `quant_core`/`scripts` ผ่าน

`round1/` เก็บหลักฐานวิธีคัดครั้งแรกก่อนปรับ risk budget และการรับรู้กำไรรายเดือน Source snapshot ของรอบแรกคือ commit `e31ad9a` รุ่นปัจจุบันตรึง selection ใหม่ก่อนตรวจผล holdout ของรุ่นนี้ การปรับใช้ผล development ก่อนเปิดดู holdout รอบแรก ตามบันทึกใน protocol

ข้อมูลตุลาคม 2026 ไม่ครบ จึงไม่มีผลของเดือนนั้น ไม่ถือว่าหยุดเทรดหรือผ่านเป้าเอง ยังไม่ใช่ครบหนึ่งปีหรือ forward paper test และไม่ได้ส่งเงินจริง

การรันให้ตรงหลักฐานต้องใช้ cache เดิม หากดาวน์โหลดใหม่แล้วแหล่งข้อมูลแก้ประวัติ/factors จน hash เปลี่ยน โปรแกรมจะหยุดตรวจ fingerprint ให้ทำชุดวิจัยใหม่ใน output แยก ห้ามแก้ hash เพื่ออ้างว่าผลใหม่ตรงกับผลที่ตรึงไว้
