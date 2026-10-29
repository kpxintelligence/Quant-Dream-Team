# Portfolio workspace redesign

> Historical baseline: execution/accounting behavior described below has since been updated. See [implemented corrections and current verification](execution-safety.md) and the [current README](../README.md).


วันที่ตรวจ: 29 ตุลาคม 2026 · Branch: `codex/dashboard-redesign`

## ทิศทางการออกแบบ

หน้าเดิมมีการ์ดหลายสี อีโมจิ กราฟ 3D ที่กินพื้นที่ และฟอร์มทุกอย่างอยู่ในหน้ายาวเดียว การปรับครั้งนี้ใช้โทนขาวนวล เขียวเข้ม และสีทองเฉพาะสัดส่วน Alpha เพื่อให้ข้อมูลสำคัญนำสายตา

- หน้าแรก: ผลรายวัน → ที่มาของกำไรขาดทุน → นโยบายจัดสรรทุน → ตลาดที่ติดตาม → สถานะเครื่องมือ → บันทึกคำสั่ง
- กราฟ Waterfall มีตัวเลขบนแท่งและคำอธิบายที่อ่านด้วยคีย์บอร์ดได้ ไม่สร้างเส้น equity ย้อนหลังที่ backend ไม่มีข้อมูล
- แยกฟอร์มออกเป็น 7 เมนู มี deep links ผ่าน hash, แสดงค่าที่ยังไม่บันทึก และรักษาค่าที่กำลังแก้เมื่อรีเฟรช
- ตัวเลขใช้ tabular numerals; มีชื่อช่องกรอก focus state, native dialogs, reduced-motion และเมนูมือถือที่ไม่ทิ้งลิงก์นอกจอไว้ในลำดับ Tab
- Dashboard ใช้ HTML/CSS/JavaScript โดยตรง ไม่เพิ่ม framework หรือ build pipeline

## ขอบเขตโค้ด

| ไฟล์ | หน้าที่ |
| --- | --- |
| `dashboard/index.html` | โครงสร้าง 7 หน้าจอ ฟอร์ม เมนู และ dialogs |
| `dashboard/static/dashboard.css` | ธีม responsive และ accessibility styles |
| `dashboard/static/dashboard.js` | API integration, state, charts, error states, CSV และ confirmation flows |
| `dashboard/static/demo.json` | ข้อมูลสมมติสำหรับ UI preview เท่านั้น |
| `dashboard/preview.py` | Preview server บน loopback; ไม่ import backend และปฏิเสธ API/POST |
| `dashboard/server.py` | ส่งหน้า HTML/static และเพิ่ม metadata แหล่งข้อมูลในรายงาน |
| `install.sh` | คัดลอก HTML และ assets ไปพร้อม backend |

API สำหรับกลยุทธ์และ executor ยังใช้สัญญาเดิม ตัวเลขและเกณฑ์กลยุทธ์ไม่ได้ปรับแต่งเพื่อแสดงผลตอบแทนให้สูงขึ้น การเรียก Auto-Guard ถูกเปลี่ยนเป็นการกระทำที่ผู้ใช้เลือก เพราะ endpoint เดิมสามารถเรียกวงจรที่ปรับพอร์ตได้

กราฟ TradingView แสดงอัตโนมัติบนหน้าแรก รวมถึง preview โดยใช้ข้อมูลตลาดสาธารณะ แยกจากข้อมูลพอร์ตตัวอย่าง การส่งรายงานผ่าน ntfy ต้องกดและยืนยันก่อน ไม่มีการส่งข้อความในการทดสอบครั้งนี้

## การแยกแหล่งข้อมูล

- หน้าตัวอย่างมีป้ายถาวร ปิดปุ่มบันทึกและส่งคำสั่ง และไม่เรียก `/api/` แม้เปลี่ยนเมนูหรือรีเฟรช
- API รายงานเพิ่ม `trade_sources`, `has_trade_data`, `yield_income_is_estimate`, `report_errors` และ `percentage_basis`
- หากไม่มีฐานข้อมูลซื้อขาย ไม่แสดงกำไรสุทธิเป็นผลจริง และหากยังไม่มีรายการที่ปิด ค่า win rate เป็น `null` / `—`
- Funding ในรายงานเดิมยังใช้ค่าประเมินคงที่ ไม่ใช่ยอดรับจริง หน้าจอและรายงานแจ้งเตือนระบุข้อจำกัดนี้
- Backend เดิมอาจรวมฐานข้อมูล Live กับ Paper หากมีทั้งคู่ หน้าจอระบุทั้งสองแหล่ง ไม่ตีความเป็นผลพอร์ต Live เพียงอย่างเดียว
- เปอร์เซ็นต์ในรายงานเดิมเป็นผลรวมผลตอบแทนของรายการ ไม่ใช่ผลตอบแทนถ่วงน้ำหนักทั้งบัญชี หน้าแรกจึงเน้น USD และไม่ใช้เปอร์เซ็นต์นี้เป็น equity curve
- สถานะเครื่องมือแสดงการพบไฟล์ติดตั้ง ไม่อ้างว่า process ทำงานหรือ broker เชื่อมต่อสำเร็จ

## การตรวจสอบที่ทำแล้ว

- API contract tests: **10 ผ่าน** โดยใช้ไดเรกทอรีชั่วคราวและ mock การหยุด process / การส่ง ntfy
- Browser checks: **17 ผ่าน** ครอบคลุม authentication, 7 เมนู, risk presets/save/error, TWAP payload และการยกเลิกคำสั่ง Live, Alpha, ETF, halt/resume, filters, CSV, การเคลียร์ช่องคีย์, policy save, empty states และการ escape ข้อมูลจาก API
- Layout: **35 ชุด** (7 เมนู × 1440, 1024, 768, 390 และ 320 px) ไม่มี page overflow; ตารางที่กว้างเลื่อนในกรอบที่ focus ได้
- axe-core: ไม่พบ automated WCAG A/AA violations ใน 7 หน้าจอ desktop และหน้า overview มือถือ ไม่ได้ทดสอบด้วย screen reader จริง
- ไม่พบ JavaScript runtime errors ในเส้นทางที่ทดสอบ
- ตรวจ JavaScript/Python syntax, shell syntax ของ installer และ `git diff --check`
- ตรวจภาพ render ของ overview บน desktop/mobile และหน้าความเสี่ยง

คำสั่งทดสอบ:

```bash
.venv/bin/pip install httpx playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest discover -s tests -p test_dashboard.py -v
.venv/bin/python tests/test_dashboard_browser.py
```

ตัวเลือก browser tests: `--screenshots` บันทึกภาพใน `docs/images/`; `--axe /absolute/path/to/axe.min.js` เพิ่มการตรวจ accessibility ด้วย axe-core ที่ติดตั้งไว้ในเครื่อง

## สถานะส่งมอบ

ทดสอบ frontend กับ API fixtures และ backend ด้วยข้อมูลในพื้นที่ชั่วคราว ยังไม่ได้ deploy ไป VPS หรือส่งคำสั่ง broker จริง การตรวจครั้งนี้ไม่ใช่การตรวจสอบความถูกต้องของกลยุทธ์หรือความพร้อมเทรดเงินจริงทั้งระบบ


## แก้กราฟราคาไม่แสดง (29 ตุลาคม 2026)

สาเหตุคือกราฟราคาอยู่ในเมนู Yield Vault และ handler เดิมปฏิเสธการเปิดกราฟใน preview แก้โดยนำกราฟแท่งเทียนกลับมาไว้หน้าแรกและโหลดอัตโนมัติทั้ง preview และหน้าปกติ การเปลี่ยนสินทรัพย์โหลดกราฟใหม่ทันที; ถ้าโหลด script ไม่สำเร็จมีข้อความในพื้นที่กราฟ ปุ่มโหลดใหม่ และลิงก์เปิด TradingView

ตรวจภาพจริงจาก TradingView สำหรับ BTC และ ETH พร้อมเส้นค่าเฉลี่ยและ Volume และตรวจกราฟบนมือถือ เพิ่ม browser regression checks สำหรับการแสดงกราฟอัตโนมัติ การเปลี่ยนสินทรัพย์ และการกู้คืนเมื่อโหลดไม่สำเร็จ โดยใช้ TradingView fixture ในชุดทดสอบเพื่อไม่ให้ขึ้นกับเครือข่ายภายนอก
