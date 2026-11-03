# หลักฐานรอบวงเงิน drawdown 5 ล้านบาท

ผู้ใช้เลือก5ล้านบาท/10%เมื่อ3พฤศจิกายน2026 ขอบเขตเป็นทุนจำลอง50ล้าน ไม่เปลี่ยนlive policy

- รันใหม่93แบบ×2ต้นทุน×2ช่วง =372บัญชี Engine/data/grid/cost hashesตรงกับรอบ1ล้าน เปลี่ยนเฉพาะloss budget ตรวจในstudy-contractและrisk-comparison
- พัฒนา2022–2025ต่อเนื่อง48เดือนแล้วตรึงselectionก่อนevaluation2026 แต่ช่วง2026เคยเห็นแล้วจากงานก่อน จึงไม่ใช่holdoutใหม่
- Auditorตรวจ141,803events, 901,728marks, 49,434sizing decisions, 225,432signal days ทุกบัญชีผ่านreconciliation ไม่ได้แปลว่าทุกกลยุทธ์ผ่านriskหรือมีกำไร
- Fullledgers12บัญชีหลักตรวจซ้ำด้วย `validate_capital_liquidity_research.py` ผ่าน และcomparison186คู่ตรวจซ้ำด้วย `run_risk5m_research.py --phase verify` ผ่าน
- ตัวพิจารณาเพิ่มเติม `sector-63-3-50-carry` ส่งออกอีก2ledgersด้วยhashที่ตรงกับevaluateเดิมและauditอิสระ เป็นการเลือกหลังเห็นผล ไม่แก้ `multi-126-2-25-carry` ที่เลือกไว้
- ชุดทดสอบoffline **235 tests ผ่าน** รวมการตรวจว่าผลเปรียบเทียบที่ถูกแก้กำไรหรือสมมติฐานต้องถูกปฏิเสธ
- Fee/slippageอย่างละ5bpต่อด้าน, stress10bp ค่าเดินระบบ5,000บาทต่อเดือน FX35คงที่ ไม่มีภาษี FXhedge หรือbrokerfillsจริง ไม่มีการถอนและไม่มีKronos/Vibe inferenceใหม่

- Browser Playwright320/768/1440pxผ่าน กราฟ2ภาพโหลดจริง ไม่มีpage overflow ตารางfocus7แถว รายเดือน10แถว เปรียบเทียบวงเงิน8แถว และครบ93แบบทั้งสองช่วง ลิงก์ไฟล์ครบ ไม่มีpage errors
- ตรวจภาพdesktop chart viewport, mobile320 viewport และrisk-return plotด้วยตาแล้ว กราฟเส้นและlegendอ่านได้ ไม่มีlabelชนกัน มีลิงก์เปิดภาพขนาดเต็ม
- Browser regressionของรายงานวงเงิน1ล้านเดิมผ่าน และเพิ่มรายงานวงเงิน5ล้านเข้าCI Linux
- `git diff --check`, compileall และPython3.12 syntax checkสำหรับrendererผ่าน
