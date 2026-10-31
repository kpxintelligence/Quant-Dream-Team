# Day Trader: ติดตั้งและทดสอบครบ 11 skills

ใช้ต้นฉบับ [kpxintelligence/day-trader-skill](https://github.com/kpxintelligence/day-trader-skill) ที่ commit `3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd` ภายใต้ MIT เก็บชุดพร้อม LICENSE, SKILL.md, Python tools และ fixtures ไว้ที่ `vendor/day-trader/` พร้อม QDT patch `protective-stop-and-fresh-risk-v1` การเปลี่ยนจากต้นฉบับอยู่ใน `vendor/day-trader-qdt.patch` และเก็บ SHA256 ทั้งก่อน/หลังแก้ใน `vendor/day-trader.lock.json`

ชุดนี้เป็นเครื่องมือวิจัยและวางแผนหุ้นสหรัฐ Hummingbot เป็นส่วน Crypto/CEX/DeFi แยกต่างหาก การติดตั้ง skill ไม่เริ่มบอทหรือสร้างผลตอบแทนอัตโนมัติ

## สถานะที่ตรวจแล้ว

วันที่ 31 ตุลาคม 2026 ติดตั้งครบ 11 ตัวใน `~/.codex/skills/` และ `~/.vibe-trading/skills/` ตรวจ checksum ตรงกับชุดที่ล็อกเวอร์ชันพร้อม QDT patch และรันทดสอบ Python จากไฟล์ที่ติดตั้งใน Codex จริง

| Skill | หน้าที่และผลลัพธ์หลัก | Tests หลังแก้ | CLI / สถานการณ์ต่อเนื่อง |
|---|---|---:|---|
| `trader-scanner` | อ่านรายชื่อหุ้นและสแกน opening-range breakout → `watchlist.json` | 36 ผ่าน | สร้าง universe และพบ 42 setups ใน fixture |
| `trader-news` | อ่านข่าว ติดป้ายเหตุการณ์ และจำข่าวที่เคยอ่าน → `state/news.json` | 17 ผ่าน | อ่านข่าว TSLA ตามเวลาใน fixture |
| `trader-entry` | ตรวจแท่งที่ปิดแล้ว หา trigger → `entry.json` | 39 ผ่าน | TSLA triggered ที่ 364.18 |
| `trader-exit` | สร้าง stop, target, flat-by → `plan.json` | 14 ผ่าน | stop 358.32 / target 370.04 |
| `trader-timemachine` | จำลองเส้นทางราคาและ replay ประวัติ → `timemachine.json` | 47 ผ่าน | จำลอง 10,000 เส้นทางด้วย seed 19 |
| `trader-budget` | คำนวณจำนวนหุ้นตามทุนและขาดทุนที่วางแผน → `orders.json` | 31 ผ่าน | สร้าง bracket 8 หุ้น |
| `trader-risk` | ตรวจข้อจำกัดและ fingerprint → `state/risk.json` | 43 ผ่าน | PASS แผน bracket; BLOCK เมื่อ stop อยู่แค่ในแผน |
| `trader-broker` | เตรียมใบคำสั่ง บันทึกคำตอบและ fill → `state/broker.json`, `portfolio.json` | 18 ผ่าน | ตรวจคำตอบกำกวม อายุผล risk/approval และบันทึก fill จำลอง |
| `trader-alerts` | ตรวจราคา stop/target และเวลาออก → `alerts.json` | 30 ผ่าน | สร้างกฎจาก plan และตรวจ flat-by |
| `trader-analyst` | แปลง SEC/XBRL เป็นข้อมูลรายไตรมาสและ metrics | 13 ผ่าน | วิเคราะห์ AAPL จาก fixture และเขียน `metrics.json` |
| `trader-pelosi` | อ่านดัชนีและรายละเอียดเอกสารเปิดเผยการซื้อขายของสมาชิกสภา | 16 ผ่าน | อ่าน index และแปลงรายการ 7 แถวจาก PTR fixture |

รวม **304 tests ของ 11 skills + 11 tests ตรวจแพ็กเกจ = 315 tests**, ไม่มี test ที่ข้าม ปรับหนึ่ง test ที่ต้นฉบับเคยยอมรับ plan-only stop ให้ต้อง BLOCK ตามข้อกำหนดที่แก้ และเพิ่ม CLI regressions สำหรับผล risk ที่เก่า/หาย/อนาคต, approval หมดอายุ และโหมด Live

รายงานที่สร้างจากการรันอยู่ที่ [day-trader-pack.json](test-results/day-trader-pack.json) ตัวเลขราคา/แผนในตารางเป็นข้อมูล fixture สำหรับตรวจพฤติกรรม ไม่ใช่คำแนะนำซื้อขายหรือราคาปัจจุบัน Tests เหล่านี้ตรวจ Python tools และการส่งต่อไฟล์ ไม่ใช่การประเมินคุณภาพคำตอบของโมเดลภาษาในทุกสถานการณ์

## การส่งข้อมูลต่อกัน

```mermaid
flowchart LR
  Scanner[Scanner] --> News[News]
  News --> Entry[Entry]
  Analyst[Analyst] --> Research[ข้อมูลประกอบการวิจัย]
  Pelosi[Pelosi] --> Research
  Research --> Entry
  Entry --> Exit[Exit plan]
  Exit --> TM[Time Machine]
  TM --> Budget[Budget]
  Budget --> Risk[Risk]
  Risk --> Broker[Broker ticket]
  Budget --> JSON[orders.json]
  JSON --> QDT[ตรวจ stop และงบเสี่ยงรวม QDT]
  QDT --> Paper[บัญชี Paper]
  Exit --> Alerts[Alerts]
```

ทดสอบส่งไฟล์ที่ `trader-budget` สร้างจริงเข้า `day_trader_plan()` และ `GrowthBook` ในบัญชีชั่วคราว จากนั้นจำลองราคากระโดดลงถึง 300: ระบบปิดสถานะและบันทึกขาดทุน **18,342.36 บาท** ภายใต้ FX สมมติ 35 บาท/USD และ fee/slippage ของ Paper engine ไม่บีบผลขาดทุนให้เท่ากับ stop ที่วางแผนไว้ บัญชีผู้ใช้จริงไม่ถูกเปลี่ยนจากการทดสอบนี้

## ข้อบกพร่องที่แก้และขอบเขตที่ยังจำกัด

1. **แก้ Risk ที่เคยให้ PASS เมื่อ stop อยู่ใน `plan` เท่านั้น**: รุ่นที่ติดตั้งแล้วต้องมี stop ใน bracket จริงเมื่อเปิด `require_stop` การถอด bracket/stop/target แล้วเหลือเพียงแผนถูก BLOCK ทั้งที่ skill และตัวนำเข้า QDT
2. **แก้การใช้ผล risk เก่าภายในวันเดียวกัน**: `show`/`approve` ปฏิเสธผลตรวจอายุเกิน 120 วินาที เวลาอนาคต หรือไม่มี timestamp เพิ่ม `validate --index N` ตรวจทั้ง risk และ approval อีกครั้งก่อนส่งข้อมูลต่อ และล็อกการเตรียมคำสั่งเมื่อ `paper: false` การหมดอายุไม่ล้างประวัติเพื่อส่งซ้ำเอง; คำสั่งที่ยังไม่ทราบผลต้อง reconcile ก่อน ส่วนการบันทึก fill/result และการออกจากสถานะยังทำได้
3. **Broker tests เป็นใบคำสั่งและบัญชีจำลองในเครื่อง**: `ticket.py` ไม่ส่งคำสั่งเอง การทดสอบไม่เชื่อม Alpaca/IBKR และคำว่า yes ใน test fixture ไม่ใช่คำอนุมัติของผู้ใช้หรือหลักฐานการส่งคำสั่งจริง
4. **Time Machine มีขอบเขตแบบจำลอง**: การผ่าน tests ยืนยันความสม่ำเสมอของผลตาม fixture ไม่พิสูจน์โอกาสชนะในอนาคตหรือผลตอบแทนหลังต้นทุนครบทั้งหมด ใช้ QDT ทดสอบ gap/ต้นทุนแยกต่างหาก
5. **ข้อมูลออนไลน์มี dependency แยกจาก offline tests**: SEC ต้องตั้ง `SEC_USER_AGENT` ที่ระบุตัวตนอย่างถูกต้องก่อน ส่วนการอ่าน PDF ของ Pelosi ต้องมี `pdftotext` การตรวจออนไลน์รอบนี้ไม่ได้ส่งคำขอ SEC หรือดาวน์โหลด/แปลง PDF ใหม่

ตรวจแบบอ่านอย่างเดียวกับ Nasdaq universe, Yahoo news/quotes และ House disclosure index ด้วย รายละเอียดและจำนวนรายการอยู่ใน [รายงาน public-data](test-results/day-trader-public-data.json) ผลนี้เป็นสถานะ ณ เวลาตรวจ ไม่ยืนยันความพร้อมของ endpoint ตลอดเวลา และไม่ได้ทดสอบกลยุทธ์กับราคาสดครบทั้งวัน

## ติดตั้งซ้ำบนเครื่องอื่น

จากโฟลเดอร์ Quant-Dream-Team:

```bash
# ติดตั้งในพื้นที่ skills ของ QDT; install.sh เรียกขั้นตอนนี้ให้แล้ว
python3 scripts/install_day_trader.py

# ติดตั้งให้ Codex หรือ Claude เลือกตามโปรแกรมที่ใช้
python3 scripts/install_day_trader.py --dest ~/.codex/skills
python3 scripts/install_day_trader.py --dest ~/.claude/skills

# ตรวจว่าไฟล์ที่ติดตั้งยังตรงกับเวอร์ชันที่ทดสอบ
python3 scripts/install_day_trader.py --dest ~/.codex/skills --verify

# อัปเกรดจากต้นฉบับที่ checksum ตรงเท่านั้น พร้อมเก็บสำรองเวอร์ชันเดิม
python3 scripts/install_day_trader.py --dest ~/.codex/skills --upgrade-known
```

ตัวติดตั้งใช้ไฟล์ที่ล็อกเวอร์ชันไว้ใน repo ไม่ต้องดาวน์โหลดใหม่ และจะหยุดก่อนเขียนหากพบ skill เดิมที่ผู้ใช้แก้ไขไว้ `--upgrade-known` อัปเกรดได้เฉพาะไฟล์ต้นฉบับที่รู้จัก และเก็บเวอร์ชันเดิมใน `.day-trader-backups/` Codex จะมี skills ชุดใหม่ให้ใช้ในเทิร์นถัดไป เรียกได้ด้วยชื่อ เช่น `$trader-scanner`, `$trader-risk`, `$trader-analyst`

ต้นฉบับเขียนตัวอย่างคำสั่งด้วย `${CLAUDE_SKILL_DIR}` ซึ่งหมายถึงโฟลเดอร์ของ skill นั้น ใน Codex/terminal ให้ใช้ path จริง เช่น:

```bash
python3 ~/.codex/skills/trader-scanner/scan.py --help
python3 ~/.codex/skills/trader-analyst/facts.py --help
```

ข้อมูลทำงานจะอยู่ใน `trader/` ใต้โฟลเดอร์ที่เรียกคำสั่ง ไม่อยู่ในโฟลเดอร์ติดตั้ง skill โดย repo นี้ ignore `/trader/` เพื่อไม่ commit บัญชีและแผนส่วนตัว ตัวอย่าง config อยู่ที่ `vendor/day-trader/trader-budget/config.example.json`; ทุน USD ในตัวอย่างไม่ใช่ทุนที่จัดสรรจาก Growth Portfolio โดยอัตโนมัติ

นำ `orders.json` ที่ต้องการทดสอบเข้าเมนู **พอร์ตเติบโต → ทดสอบแผน Day trader ด้วยราคาสมมติ** ตาม [คู่มือ Growth](growth-portfolio.md) เส้นทาง QDT ยังคงปิดการเพิ่มสถานะ Live

## รันทดสอบซ้ำ

```bash
# ต้นฉบับที่เก็บใน repo และเส้นทางส่งต่อข้อมูลถึง QDT Paper
.venv/bin/python tests/test_day_trader_pack.py

# ตรวจและรัน Python tools จาก installation ของ Codex จริง
.venv/bin/python tests/test_day_trader_pack.py \
  --installed-root ~/.codex/skills --report /tmp/day-trader-report.json

# อ่าน public endpoints แบบจำกัด ไม่ส่งคำสั่ง ไม่ใช้ broker keys
.venv/bin/python scripts/check_day_trader_public_data.py \
  --installed-root ~/.codex/skills --report /tmp/day-trader-public-data.json

# ทดสอบ QDT และพฤติกรรมติดตั้งแบบไม่ทับไฟล์ที่แก้เอง
.venv/bin/python tests/test_system.py
```

ชุดตรวจ 315 tests และ flow จำลองปิด network และใช้โฟลเดอร์ชั่วคราว Public-data checks แยกต่างหากและไม่รันเป็นส่วนหนึ่งของ CI เพื่อไม่ให้การจำกัดอัตราของแหล่งข้อมูลกลายเป็นผลทดสอบโค้ดที่ผันผวน
