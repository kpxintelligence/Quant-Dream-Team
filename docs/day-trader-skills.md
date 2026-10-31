# Day Trader: 11 เครื่องมือภายใน Quant Dream Team

ทั้ง 11 ตัวเป็นส่วนหนึ่งของ **โปรเจกต์ Quant** เรียกจาก Dashboard หรือ CLI ของโปรเจกต์ได้ ไม่ต้องติดตั้งเป็น skills ของ Codex/Claude และไม่ต้องเปิดโปรแกรม AI เพื่อรัน Python helpers

ต้นทางคือ [kpxintelligence/day-trader-skill](https://github.com/kpxintelligence/day-trader-skill) ที่ commit `3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd` ภายใต้ MIT เก็บโค้ด คำอธิบาย LICENSE และข้อมูลทดสอบใน `vendor/day-trader/` พร้อม QDT patch `protective-stop-and-fresh-risk-v1` การแก้ต้นฉบับอยู่ใน `vendor/day-trader-qdt.patch`; SHA256 ก่อน/หลังแก้อยู่ใน `vendor/day-trader.lock.json`

ชุดนี้ทำงานกับ **หุ้นสหรัฐ** ส่วน Crypto exchange และ DeFi อยู่ใน Hummingbot อีกส่วนหนึ่งของ Quant เครื่องมือ 11 ตัวช่วยวิจัย วางแผน และตรวจความเสี่ยง ไม่ใช่บอท 11 ตัวที่หาเงินแยกกัน

## ใช้ใน Quant อย่างไร

เปิด **พอร์ตเติบโต → Day Trader · 11 เครื่องมือใน Quant** (`/#growth`):

1. เลือก **ชุดทดสอบ** เพื่อเรียนรู้การไหลของข้อมูล ใช้ TSLA และ AAPL สำหรับ Analyst โดยไม่ออก network
2. เลือกเครื่องมือด้านซ้าย อ่านช่องรับข้อมูล/ผลลัพธ์ แล้วกดรัน เริ่มจาก Scanner, News, Entry และ Exit ตามลำดับ
3. เมื่อมี `plan.json` รัน Time Machine, Budget, Risk และ Broker เพื่อดูผลจำลอง ขนาดและใบคำสั่ง ส่วน Analyst/Pelosi เป็นข้อมูลประกอบ และ Alerts ตรวจแผนที่สร้างไว้
4. เปิดไฟล์ผลลัพธ์จากปุ่มด้านล่างได้โดยไม่ดาวน์โหลดแล้วอัปโหลดกลับ
5. หากต้องการทดสอบบัญชี จัดสรรบัญชี Day Trader **USD** ใน Growth เลือกบัญชีนั้นแล้วกด **ตรวจอีกครั้งและจำลองใน Growth** ระบบอ่าน `orders.json` โดยตรง ตรวจ hash ว่าแผนไม่เปลี่ยน รัน Risk/Broker ซ้ำ และผ่านงบเสี่ยงรวมก่อนบันทึก Paper fill
6. **ข้อมูลสาธารณะออนไลน์** เป็นพื้นที่แยกต่างหาก เลือกหุ้นแล้วรันตามต้องการ ไม่ใช้ไฟล์จากชุดทดสอบมาปะปน และไม่ส่งคำสั่งซื้อขายจริง

แต่ละปุ่มทำงานหนึ่งครั้ง จำกัดเวลารวม 24 วินาที ไม่ตั้งงานเฝ้าตลาดต่อเนื่อง เมื่อไม่มีข่าวใหม่/ไม่มีสัญญาณ ระบบแสดงผลนั้นตามจริง ไม่ถือว่าเป็นความเสียหายของโปรแกรม

งบเริ่มต้นในพื้นที่วิจัยคือ **ตัวอย่าง USD 5,000, เสี่ยงตามแผน USD 50 ต่อครั้ง** จากไฟล์ต้นทาง ไม่ใช่การจัดสรรทุนบอท 1–5 ล้านบาท และไม่ดึงเงินจาก Growth โดยอัตโนมัติ แก้กฎงานวิจัยได้ที่ `QUANT_STATE_DIR/day-trader/<mode>/trader/config.json`; ตัวเรียก Quant บังคับ `paper: true` และ `require_stop: true` เสมอ

## ภาพรวมการทำงาน

![หน้า Day Trader ใน Quant — รันเครื่องมือและส่งแผนไปบัญชี Paper](images/day-trader-desktop.png)

```mermaid
flowchart TD
  Quant[Quant Dashboard / CLI] --> Scan[1. Scanner: หาหุ้นที่เข้าเงื่อนไข]
  Scan --> News[2. News: ตรวจข่าวและเหตุการณ์]
  News --> Entry[3. Entry: ตรวจจุดเข้า]
  Analyst[10. Analyst: วิเคราะห์งบ] --> Entry
  Pelosi[11. Pelosi: ข้อมูลการเปิดเผยซื้อขาย] --> Entry
  Entry --> Exit[4. Exit: วาง stop / target / เวลาออก]
  Exit --> TM[5. Time Machine: จำลองและ replay]
  TM --> Budget[6. Budget: คำนวณจำนวนหุ้น]
  Budget --> Risk[7. Risk: ตรวจข้อจำกัด]
  Risk -->|PASS| Broker[8. Broker: เตรียมใบคำสั่ง Paper]
  Risk -->|BLOCK| Review[หยุดและทบทวนแผน]
  Broker --> Confirm[ผู้ใช้เลือกจำลองใน Growth]
  Confirm --> Recheck[ตรวจแผนและ Risk ซ้ำ + งบความเสี่ยงรวม]
  Recheck --> Paper[บัญชี Paper ใน Quant]
  Exit --> Alerts[9. Alerts: ตรวจ stop / target / flat-by]
```

ลูกศรแสดงลำดับงานและไฟล์ที่ใช้ร่วมกัน ผู้ใช้สั่งแต่ละขั้นเอง ผล Analyst/Pelosi ไม่ถูกแปลงเป็นคะแนนซื้ออัตโนมัติ และผล Time Machine ไม่ได้เพิ่มวงเงินความเสี่ยงให้เอง

## 1. trader-scanner — คัดหุ้นที่น่าศึกษา

**รับ:** รายชื่อหุ้นและแท่งราคา ต้นฉบับสร้าง universe จาก Nasdaq Trader แล้วกรองประเภทหลักทรัพย์ รวม common stocks และ ADRs ได้

**ทำงาน:** มีทั้ง daily scan เช่น breakout ของราคาปิด 20 วัน, bull flag, การกลับเหนือเส้นเฉลี่ย และ oversold bounce กับ intraday scan แบบ opening-range breakout ซึ่งดูว่าราคาปิดแท่งทะลุกรอบช่วงเปิดตลาดหรือไม่ มีตัวกรองราคา/ปริมาณและการยืนยันด้วยแท่งจริง

**ส่งออก:** `trader/watchlist.json` เป็นรายชื่อที่ผ่านเงื่อนไข ใช้เลือกหุ้นไปอ่านข่าวและตรวจ Entry หน้าจอ Quant รุ่นนี้รัน ORB **ทีละหุ้นที่เลือก** เพื่อจำกัดขนาดคำขอ; ความสามารถ universe/daily ของต้นฉบับยังอยู่ในโปรเจกต์

**ข้อจำกัด:** พบรูปแบบราคาไม่ได้หมายความว่าราคาจะขึ้นต่อ ข้อมูลฟรีอาจล่าช้าหรือขาดแท่ง

## 2. trader-news — ตรวจข่าวประกอบราคา

**รับ:** หุ้นที่เลือกหรือรายชื่อจาก watchlist/plan/portfolio

**ทำงาน:** อ่านหัวข่าว Yahoo แยกหมวดเหตุการณ์ เช่น earnings, analyst, deal และ macro จดรายการที่เห็นแล้วเพื่อไม่แสดงซ้ำ โปรแกรมต้นทางอ่าน SEC 8-K และการเปลี่ยนแปลงราคาได้ด้วย; ปุ่ม Quant ปัจจุบันใช้ Yahoo headlines โดยไม่ส่ง SEC request

**ส่งออก:** รายการข่าวพร้อมเวลา/แหล่งที่มา และ `trader/state/news.json` สำหรับจำข่าวเดิม

**ข้อจำกัด:** หัวข่าวเป็นจุดเริ่มอ่านต่อ ไม่ใช่ข้อสรุปว่าควรซื้อหรือขาย การรันซ้ำอาจขึ้นว่าไม่มีข่าวใหม่ตามปกติ

## 3. trader-entry — ตรวจจังหวะเข้า

**รับ:** หุ้นและแท่งราคา 1 หรือ 5 นาที; Quant ใช้ 5 นาที

**ทำงาน:** ค่าเริ่มต้นใช้กรอบ 15 นาทีแรกของตลาด รอ **แท่งที่ปิดแล้ว** ปิดเหนือขอบบน มีทางเลือกเทียบระดับราคาที่กำหนดและกรองปริมาณใน helper ต้นทาง ผลเป็น triggered, waiting, expired หรือสถานะตลาดยังไม่พร้อม ไม่ฝืนสร้างจุดเข้าเมื่อเงื่อนไขไม่ครบ

**ส่งออก:** `trader/entry.json` ระบุหุ้น วัน เวลา ราคาและกรอบที่ใช้ ส่งให้ Exit

**ข้อจำกัด:** รองรับ Long เท่านั้น ไม่ส่งคำสั่งเอง เมื่อสั่ง Entry ใหม่ Quant ยกเลิกไฟล์แผน/คำสั่งเก่าที่ขึ้นต่อกับ Entry เพื่อไม่ใช้ข้อเสนอเดิมโดยไม่ตั้งใจ

## 4. trader-exit — วางทางออกก่อนซื้อ

**รับ:** `entry.json` หรือราคา/ระดับที่กำหนดใน helper

**ทำงาน:** ตั้ง stop ที่กึ่งกลาง opening range ตามค่าเริ่มต้น หรือเลือกขอบกรอบ, ราคา, เปอร์เซ็นต์, ATR ได้ ตั้ง target เป็นจำนวนเท่าของ R และ flat-by เป็นเวลาที่ควรปิดสถานะ ปฏิเสธ stop/target ผิดด้านหรือ stop แคบเกินเกณฑ์

**ส่งออก:** `trader/plan.json` ให้ Time Machine, Budget และ Alerts ปุ่ม Quant ใช้ stop แบบ `or-mid` และ target `1R` เพื่อให้ตรงกับสถานการณ์ตัวอย่าง; เป็น preset งานวิจัย ไม่ใช่คำแนะนำผลตอบแทน

**ตัวอย่าง fixture:** เข้า 364.18, stop 358.32 → ความเสี่ยงตามราคา 5.86 ต่อหุ้น; target 1R = 370.04

**ข้อจำกัด:** วาง stop ไม่ได้ทำให้ขาดทุนสูงสุดคงที่เมื่อมี gap, slippage หรือค่าธรรมเนียม

## 5. trader-timemachine — ตรวจแผนด้วยการจำลอง

**รับ:** `plan.json` และประวัติแท่งราคา 5 นาทีประมาณ 60 วัน

**ทำงาน:** สุ่มสร้าง 10,000 เส้นทางจากข้อมูลเดิมและ replay วันที่กฎเคยเกิด แสดงจำนวนกรณีถึง target ก่อน/stop ก่อน/ไม่ถึงทั้งคู่ ผลปลายวันและ R ตามแบบจำลอง ปัก seed เพื่อทดสอบซ้ำได้

**ส่งออก:** `trader/timemachine.json` สำหรับให้ผู้ใช้ทบทวน ก่อนตัดสินใจเดินต่อไป Budget

**ข้อจำกัด:** ไม่ได้จำลองทุกเหตุการณ์ที่เป็นไปได้ ตัวเลขขึ้นกับช่วงข้อมูลและสมมติฐาน ไม่รับรองโอกาสชนะในอนาคต และไม่ใช่บัญชีผลตอบแทนสุทธิจริง ใช้ QDT Paper ทดสอบต้นทุนและ gap แยกกัน

## 6. trader-budget — กำหนดขนาดคำสั่ง

**รับ:** แผนเข้า/ออก, กฎใน `config.json`, เงินสด/สถานะและราคาที่มี

**ทำงาน:** จำกัดจำนวนหุ้นพร้อมกันด้วยวงเงินขาดทุนต่อครั้ง เพดานขนาดสถานะ เพดานคำสั่งและเงินสดหลังกันสำรอง เลือกจำนวนเต็มที่ผ่านทุกข้อ พร้อมบอกข้อจำกัดที่เป็นตัวกำหนดขนาด

**ส่งออก:** `trader/orders.json` เป็น bracket proposal ที่มี entry, stop-loss และ take-profit ไม่ใช่คำสั่งที่ส่งแล้ว

**ตัวอย่าง fixture:** งบเสี่ยง 50 / ระยะ stop 5.86 ได้ไม่เกิน 8 หุ้น → ความเสี่ยงตาม stop 46.88 ก่อนค่าธรรมเนียมและ gap; หากเงื่อนไขอื่นเข้มกว่าจะลดจำนวนลง

**ข้อจำกัด:** ขนาดอิงงบงานวิจัยของพื้นที่นั้น ยังต้องผ่านทุนและงบเสี่ยงรวมของ Growth ก่อนบันทึก fill

## 7. trader-risk — ประตูก่อนเตรียมคำสั่ง

**รับ:** `orders.json`, config, portfolio, prices และประวัติที่เกี่ยวข้อง

**ทำงาน:** ตรวจรูปแบบคำสั่ง, stop ใน bracket จริง, ความเสี่ยงต่อครั้ง, reward:risk, เงินสด, ขนาดสถานะ, จำนวนคำสั่ง/ความเสี่ยงรายวัน, เวลาเข้า, หุ้นห้ามซื้อ และคำสั่งซ้ำ บันทึก fingerprint ของคำสั่งที่ตรวจ

**ส่งออก:** PASS/BLOCK พร้อมเหตุผลใน `trader/state/risk.json` ใช้ได้เฉพาะคำสั่งเดิมและอายุไม่เกิน 120 วินาทีในขั้น Broker

**ส่วนที่ QDT แก้:** stop ที่มีแค่ในข้อความ `plan` ไม่ผ่าน เมื่อกำหนดให้ต้องมี protection และบัญชี Growth ตรวจ drawdown, ผลขาดทุนรวมและเงินที่ใช้ได้อีกชั้นหนึ่ง

**ข้อจำกัด:** PASS หมายถึงผ่านกฎที่ตรวจ ไม่รับรองว่าธุรกรรมปลอดความเสี่ยง รายวันของ helper นับความเสี่ยงตาม stop ของรายการเดิม ไม่ใช่มูลค่าพอร์ตตามตลาดทั้งหมด

## 8. trader-broker — ใบคำสั่งและทางส่งต่อ

**รับ:** คำสั่งที่ตรง fingerprint กับผล Risk ล่าสุด

**ทำงานใน Quant:** แสดงใบคำสั่งและตรวจความพร้อม เมื่อผู้ใช้กดจำลองใน Growth ตัวเชื่อมจะอ่านแผนจากพื้นที่งาน ตรวจ Risk/Broker ใหม่ แล้วส่งข้อมูลเข้าบัญชี Paper ส่วนกลาง

**ความสามารถต้นฉบับที่ยังอยู่ใน helper:** บันทึกคำตอบอนุมัติ ผลคำสั่ง fill และสร้าง flatten ticket แต่ `ticket.py` ไม่เรียก broker เอง การตั้ง Alpaca/IBKR/MCP ในเอกสาร upstream เป็นอีกระบบหนึ่ง ไม่ใช่เส้นทางที่ Quant เปิดใช้อยู่

**ผลลัพธ์:** ใบคำสั่งอยู่ในผลการรัน; Paper fill ของ Quant อยู่ใน `growth.sqlite` พร้อม provenance การจำลองไม่สร้างหลักฐานว่าเกิดคำสั่งจริงที่โบรกเกอร์

## 9. trader-alerts — ตรวจระดับราคาและเวลา

**รับ:** แผนและราคา รวมถึงปฏิทิน/เวลาตลาดนิวยอร์ก

**ทำงาน:** สร้างกฎสามข้อจากแผน ได้แก่ stop, target และ flat-by ตรวจว่าถึงเงื่อนไขหรือยัง และจดเหตุการณ์ที่แจ้งแล้วเพื่อไม่แจ้งซ้ำ สามารถตรวจระดับ/เปอร์เซ็นต์เปลี่ยนแปลง/เวลาเปิดตลาดด้วย helper ต้นทาง

**ส่งออก:** `trader/alerts.json`, `trader/state/alerts.json` และ `trader/prices.json` ให้ Budget/Risk ใช้ประกอบ โดยเก็บเวลาของราคาไว้

**ข้อจำกัด:** ปุ่ม Quant ตรวจ **ครั้งเดียวเมื่อสั่ง** ไม่ได้เปิด scheduler หรือส่ง push notification อัตโนมัติ Fixture ตรวจเวลา 15:55 ของวันที่ตัวอย่างเพื่อทดสอบ flat-by; เครื่องมืออื่นส่วนใหญ่ใช้ 10:15

## 10. trader-analyst — วิเคราะห์งบที่รายงาน

**รับ:** SEC EDGAR/XBRL company facts จากงบ 10-Q/10-K

**ทำงาน:** แยกข้อมูลรายไตรมาส เปรียบเทียบกับไตรมาสเดียวกันปีก่อนและรวม trailing twelve months ดู revenue, gross/operating/net margin, net income และ diluted EPS Helper ต้นทางอ่านลิงก์ earnings 8-K เพิ่มได้; ปุ่ม Quant ใช้ company facts และ metrics

**ส่งออก:** รายงานตัวเลขและ `trader/metrics.json` สำหรับประกอบการคัดหุ้น ไม่แปลงเป็นคำสั่งซื้อเอง

**ข้อจำกัด:** ออนไลน์ต้องตั้ง `SEC_USER_AGENT` เป็นตัวตนและช่องทางติดต่อจริงของผู้ใช้บนเครื่อง Quant ไม่มีการส่งตัวตนปลอมให้ SEC ชุดทดสอบใช้ AAPL fixture ได้ทันที โดยการผ่าน fixture ไม่ยืนยันการเชื่อมต่อ SEC ออนไลน์

## 11. trader-pelosi — อ่านข้อมูลเปิดเผยการซื้อขาย

**รับ:** House Clerk disclosure index และเอกสาร Periodic Transaction Report (PTR)

**ทำงาน:** ค้นรายงานตามสมาชิก/ปี/วันที่ โปรแกรมต้นทางแปลง PDF ผ่าน `pdftotext` และ parse เป็นชื่อหุ้น, ticker, buy/sell, trade date, ช่วงมูลค่า และข้อมูล option ที่เอกสารมี ปุ่ม Quant ปัจจุบันอ่าน **ดัชนีรายงานของ Pelosi**; ตัว parser และ fixtures อยู่ใน repo ด้วย

**ส่งออก:** รายการเอกสารพร้อมรหัส/ลิงก์ในผลการรัน; ทาง `new` ใน helper มี state จำเอกสารที่เห็นแล้ว

**ข้อจำกัด:** เอกสารเผยแพร่หลังวันซื้อขาย จำนวนเงินมักเป็นช่วง จึงไม่ใช่ข้อมูลสถานะล่าสุดหรือสัญญาณคัดลอกคำสั่งทันที การดาวน์โหลด/แปลง PDF ใหม่และเส้นทาง Senate ไม่ได้ทำอัตโนมัติจากปุ่มนี้

## รายได้มาจากส่วนไหน

เครื่องมือทั้ง 11 ไม่ได้สร้างรายรับด้วยการติดตั้งหรือกดรัน หากต่อ execution จริงในอนาคต กำไรของกลยุทธ์ Long จะมาจาก **มูลค่าขาย − ต้นทุนซื้อ − ค่าธรรมเนียม − slippage − ค่าใช้ระบบ** ซึ่งอาจติดลบได้ ขณะนี้ตัวเลขใน Quant Day Trader เป็นบัญชี Paper ใช้ทดสอบการตัดสินใจและความเสี่ยง ยังไม่ใช่ passive income ที่พิสูจน์แล้ว

## โครงสร้างและการติดตั้งของโปรเจกต์

| ตำแหน่ง | หน้าที่ |
|---|---|
| `vendor/day-trader/` | โค้ดและคำอธิบายต้นทางทั้ง 11 ตัว รวม MIT LICENSE และ fixtures |
| `quant_core/day_trader.py` | registry, ตรวจ checksum, รัน helper, แยกพื้นที่ข้อมูล, เก็บผลและส่งเข้า Growth |
| `dashboard/day_trader_routes.py` | API ที่ต้องยืนยันตัวตน รับเฉพาะเครื่องมือ/โหมด/หุ้นที่อนุญาต |
| `dashboard/static/day-trader.js` | หน้าเลือกเครื่องมือ อ่านคำอธิบาย ดูไฟล์และจำลองใน Growth |
| `QUANT_STATE_DIR/day-trader/fixture/` | สถานการณ์ทดสอบออฟไลน์ |
| `QUANT_STATE_DIR/day-trader/public/` | ผลจากข้อมูลสาธารณะออนไลน์ แยกจาก fixture |

`QUANT_STATE_DIR` ค่าเริ่มต้นคือ `~/.vibe-trading` แต่ละพื้นที่มี `trader/` สำหรับไฟล์ที่ส่งต่อกัน, `runs/` สำหรับผลแต่ละงาน และ `latest.json` สำหรับสถานะล่าสุด คำขอเดิมใช้ request ID ซ้ำเพื่ออ่านผลเดิมโดยไม่รันซ้ำ และรันได้ทีละงานต่อพื้นที่ ไม่มีการอ่าน broker keys

ใช้ virtual environment ตาม [README](../README.md) แล้วเรียกจากโฟลเดอร์โปรเจกต์:

```bash
# ตรวจแพ็กเกจใน repo; ไม่คัดลอกไปยัง skills ของโปรแกรม AI
.venv/bin/python scripts/install_day_trader.py
.venv/bin/python -m quant_core.day_trader list

# แต่ละคำสั่งใช้พื้นที่งานเดียวกันและส่งต่อไฟล์ได้
.venv/bin/python -m quant_core.day_trader run scanner
.venv/bin/python -m quant_core.day_trader run entry
.venv/bin/python -m quant_core.day_trader run exit
.venv/bin/python -m quant_core.day_trader run timemachine
.venv/bin/python -m quant_core.day_trader run budget
.venv/bin/python -m quant_core.day_trader run risk
.venv/bin/python -m quant_core.day_trader run broker

# อ่านออนไลน์เมื่อสั่งเท่านั้น
.venv/bin/python -m quant_core.day_trader run news --mode public --symbol AAPL

# deploy Linux: install.sh ทำขั้นตอนนี้และคัดลอก routes ให้แล้ว
python3 scripts/install_day_trader.py --runtime-lib ~/.vibe-trading/lib
```

กรณี deploy โปรแกรมจะคัดลอก `vendor/day-trader` พร้อม lock/patch ไปอยู่ข้าง `quant_core` ใน runtime library จึงรันได้แม้ไม่ได้เปิด checkout เดิม ตัวติดตั้งตรวจไฟล์และไม่ทับ bundle ที่ถูกแก้ไขเอง ชุดที่เคยติดตั้งผิดขอบเขตใน Codex ถูกย้ายออกพร้อมสำรอง โดย Quant ใช้โค้ดในโปรเจกต์เท่านั้น

## ผลทดสอบและวิธีตรวจซ้ำ

ชุด helper มี **315 tests** (304 ของเครื่องมือ + 11 ตรวจแพ็กเกจ) โดยไม่มีการข้าม tests รวมทั้ง CLI ทั้ง 11 ตัวและการส่งไฟล์ถึง QDT Paper รายงานล่าสุดจากโค้ดในโปรเจกต์อยู่ที่ [day-trader-pack.json](test-results/day-trader-pack.json)

| เครื่องมือ | Tests ของ helper |
|---|---:|
| Scanner | 36 |
| News | 17 |
| Entry | 39 |
| Exit | 14 |
| Time Machine | 47 |
| Budget | 31 |
| Risk | 43 |
| Broker | 18 |
| Alerts | 30 |
| Analyst | 13 |
| Pelosi | 16 |

ตัวเชื่อม Quant มี tests เพิ่มสำหรับรันครบ 11 ตัวจาก repo, แยก fixture/public, retry, timeout, ห้าม Live, ไม่ใช้แผนเก่าหลัง Entry ใหม่ล้มเหลว, ไม่รับ path/argument อิสระจาก API และตรวจ Risk/Growth ซ้ำก่อน Paper fill ส่วน browser test ตรวจการกดใช้งานจริงและขนาดจอ 320–1440 px

```bash
.venv/bin/python tests/test_system.py
.venv/bin/python tests/test_day_trader_pack.py
.venv/bin/python tests/test_day_trader_browser.py

# แยกการตรวจ endpoint สาธารณะออกจาก CI
.venv/bin/python scripts/check_day_trader_public_data.py \
  --report /tmp/day-trader-public-data.json
```

[รายงาน public-data เดิม](test-results/day-trader-public-data.json) บันทึก Nasdaq, Yahoo และ House index ณ เวลาที่ตรวจ ไม่ใช่หลักฐานว่า endpoint พร้อมตลอดเวลา SEC ออนไลน์และการส่งออร์เดอร์ Alpaca/IBKR ยังไม่ได้ทดสอบ การทดสอบโค้ดไม่ได้ยืนยันกำไรในอนาคตหรือคุณภาพการตีความของโมเดลภาษา
