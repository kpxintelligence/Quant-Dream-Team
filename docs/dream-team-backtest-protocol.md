# Dream Team: ทดลองทุน 10 ล้านบาท / ปี 2024

กำหนดกรณีทดลองก่อนคำนวณผล ไม่ปรับพารามิเตอร์เพื่อเลือกผู้ชนะย้อนหลัง ช่วงทดสอบ 1 ม.ค.–31 ธ.ค. 2024 และ FX สมมติคงที่ 35 บาท/USD (USDT = USD) เช่นเดียวกับรายงาน Day Trader ทุน 10 ล้านบาท แต่สินทรัพย์และเวลาที่ตลาดเปิดต่างกัน

Dream Team เป็นชุดหลาย engine ที่ต้องเลือกใช้งาน ไม่มีตัวจัดสรร/ตารางเปิดออเดอร์ครบชุดอัตโนมัติ และไม่มีประวัติสัญญาณ AI, order book, DeFi quotes ครบปี จึง **ไม่อ้างว่าเป็น backtest ทั้งระบบ** ทดสอบสองกรณีแยกกัน แต่ละกรณีใช้เงินตั้งต้น 10 ล้านบาทของตนเอง ห้ามนำกำไรสองกรณีมาบวกเหมือนใช้ทุนก้อนเดียว

## A. Yield Core 85% + เงินสด 15%

- ใช้แนวคิดซื้อ BTC spot และ short BTC USDT perpetual จำนวน BTC เท่ากันจากกลไก Yield TWAP; ไม่จำลอง partial fill/TWAP order queue
- กันทุน 85% ให้ core: ใช้ไม่เกินหนึ่งในสามของ core ซื้อ spot (ประมาณ 2.833 ล้านบาทก่อนต้นทุน) ที่เหลือเป็นหลักประกันเงินสดของ short; อีก 15% ถือเงินสดแทน Alpha เพราะไม่มี historical AI bias snapshots ไม่ใช่ผลทดสอบ Alpha เท่ากับ 0%
- เปิดครั้งเดียว 1 ม.ค. 2024 เวลา 01:00 UTC ตามสมมติฐานผู้ใช้สั่งเปิด; ไม่รับ funding เวลา 00:00 ซึ่งยังไม่มีสถานะ ไม่มีการเปิดใหม่อัตโนมัติหลัง guard ปิด เพราะ code ปัจจุบันยังไม่มี re-entry daemon
- ราคาจาก Binance public monthly archives: spot, perpetual trade klines, mark price klines รายชั่วโมง และ funding ที่ชำระจริงแต่ละรอบ ตรวจ checksum, timestamp, OHLC และความครบถ้วนก่อนรัน
- ค่าธรรมเนียม 0.10% และ slippage 0.10% **ทุกขา** ทั้ง spot และ perp เข้า/ออก ไม่มี VIP/BNB discount เป็นสมมติฐานเปรียบเทียบ ไม่ใช่ fee schedule ที่ยืนยันจากบัญชีผู้ใช้
- ใช้ funding rate เฉพาะเมื่อถึงเวลาชำระ คิดจำนวน BTC × mark price ณ open ชั่วโมงนั้น × rate; ใช้ mark รายชั่วโมงแทน settlement mark ที่ระดับ tick ต้องระบุเป็นค่าประมาณ หัก/บวกตามเครื่องหมาย ไม่ annualize อัตรารอบเดียว
- Guard กฎเดียวกับโค้ด: funding ติดลบ 3 รอบติดกัน หรือ rate เทียบ 8 ชั่วโมง <= −0.025% สั่งปิดที่ open ชั่วโมงถัดไปเมื่อทราบเหตุการณ์แล้ว; นับ funding รอบที่เป็นเหตุให้ปิดด้วย
- Historical guard ใช้ **rate ที่ชำระแล้ว** ส่วน daemon อ่าน funding quote ณ เวลาที่รัน ซึ่งอาจเป็นอัตราคาดการณ์ของรอบถัดไป ไม่มี quote snapshots ของ daemon ย้อนหลัง จึงเทียบได้เฉพาะเกณฑ์ ไม่รับรองว่าเวลาปิดตรงกับการเปิด daemon จริงในอดีต
- ทุนสองขาและหลักประกันไม่ถูกนับซ้ำ เงินรับจากการ short ไม่ใช่เงินสดใช้ซื้อ spot เพิ่ม คำนวณ basis P&L ของสองขา, funding และต้นทุนแยกกัน
- กำหนด research margin exit เมื่อหลักประกันที่เหลือ ณ mark สูงสุดของชั่วโมง <= 10% ของ short notional ณ ราคานั้น: ปิดด้วย adverse mark/spot low ของชั่วโมงเป็น stress approximation และบันทึกแยก ไม่ใช่ liquidation engine ของ exchange
- ไม่ย้ายกำไร spot ไปเติมหลักประกันอัตโนมัติ ไม่เพิ่ม leverage; ปิดสถานะที่เหลือ ณ close ชั่วโมงสุดท้ายก่อนปีจบ วัด drawdown ณ open/close รายชั่วโมง พร้อมสมมติฐาน liquidation cost

## B. ETF Barbell ใช้ทุน 10 ล้านบาทอีกกรณีหนึ่ง

- ใช้ฟังก์ชัน `analyze_etf_barbell()` จาก source จริง โดยแทนแหล่งราคาด้วยข้อมูลเฉพาะอดีตและปิดการเขียนไฟล์ runtime ไม่มีการเรียก Alpaca หรืออ่าน key
- ใช้กฎ SPY >= SMA200 และ VIX < 22: SPY 55%, GLD 20%, SGOV 15%, TQQQ 10%; VIX < 28 และ SPY >= SMA200: 35/25/35/5%; นอกนั้น SPY 0%, GLD 30%, SGOV 70%, TQQQ 0%
- `SPY_QQQ` ในแผนถูกส่งเป็น SPY จริง และ `ALPHA_ETF` เป็น TQQQ ตาม `rebalance_plan()`; ไม่สมมติว่าซื้อ QQQ หรือเลือก ETF ที่ชนะย้อนหลัง
- เพิ่มตาราง research rebalance **เดือนละครั้ง**: เลือก allocation ด้วย close ที่รู้ก่อนวันซื้อขายแรกของเดือน แล้ว fill ที่ close ของวันนั้น (รอหนึ่ง session) เป็นสมมติฐานการเรียก engine ไม่ใช่ scheduler ที่มีอยู่แล้ว
- ใช้ Yahoo daily raw close สำหรับสัญญาณ และ adjusted close สำหรับผลตอบแทนรวมเงินจ่าย/การปรับหุ้น ถือหน่วยจำลองแบบเศษส่วน เงินจ่ายถูก reinvest ใน total-return series ไม่ใช่เงินปันผลสดที่ถอนจริง ไม่มีการบวก dividends ซ้ำ
- `qty` ใน ETF ledger เป็นหน่วย total-return ที่ปรับแล้ว ไม่ใช่จำนวนหุ้นในใบยืนยัน broker จึงใช้ตรวจบัญชีผลตอบแทน ไม่ใช้ส่งคำสั่งจริง
- กันเงินสด 1% ของ equity; ค่าธรรมเนียม 0.10% และ slippage 0.10% ทุกครั้งที่ซื้อ/ขาย คำนวณ turnover จริง; ปิดทุกหน่วยสิ้นปีรวมต้นทุน
- เริ่มใช้ข้อมูลปี 2023 เพื่อคำนวณ SMA200 เท่านั้น ไม่รวมผลตอบแทนปี 2023 ไม่มี global 10% drawdown stop ใน legacy ETF allocation engine จึงไม่ใส่ stop ที่ไม่มีในโค้ดแล้วเรียกว่าผลเดิม; TQQQ มี leverage ภายใน ETF
- เป็นการวิจัยที่แยกจาก cap ของ executor $100,000 และ Growth 5 ล้านบาท ไม่มีการเพิ่มเพดานหรือส่งเงินจริง

เพิ่ม benchmark **ซื้อถือ SPY** ภายหลังรันสองกรณีหลัก เพื่อแยกผลจากการถือสินทรัพย์ในปีตลาดขึ้น ใช้วันเข้า/ออก, เงินสดสำรอง 1%, total-return series และต้นทุนชุดเดียวกับ ETF แต่ไม่ rebalance รายเดือน ไม่ได้ใช้ผล benchmark ย้อนกลับไปปรับพารามิเตอร์หรือเลือกกฎของสองกรณีหลัก

## ส่วนที่ยังจำลองครบปีไม่ได้

| Engine | ข้อมูล/กลไกที่ขาด |
|---|---|
| Alpha Rocket | AI bias พร้อมเวลาเผยแพร่และวันหมดอายุย้อนหลัง, order book และ fill ของ limit order |
| Cross-exchange arbitrage | ประวัติ quotes/funding/fees พร้อมกันหลาย exchange, margin/transfer และกติกาเริ่มรายการ |
| Hummingbot market making/arbitrage | historical order book, queue/partial fills และ configuration ที่เลือกใช้งาน |
| Gateway/DeFi LP | pool state, liquidity ticks, gas/MEV, wallet positions และธุรกรรมย้อนหลัง |

ผลเป็นงานวิจัย ไม่ใช่รายได้จริงรายเดือน ไม่รวมภาษี FX/depeg ดอกเบี้ยเงินสด ค่าระบบ/ข้อมูล exchange failure/ADL และความเสี่ยงที่แบบจำลองไม่ครอบคลุม กำไร ETF ระหว่างปียังเป็นมูลค่าพอร์ต ไม่มีการถอนเงิน ค่าเฉลี่ย 12 เดือนต้องรวมเดือนที่ไม่เทรดด้วย

## รันซ้ำ

```bash
python -m pip install -r requirements/backtest.txt
python scripts/fetch_dream_team_history.py
python scripts/run_dream_team_backtest.py --capital-thb 10000000
python -m unittest tests.test_dream_backtest -v
```

เก็บข้อมูลต้นทางและ SHA-256 ที่ `~/.vibe-trading/research/dream-team-2024/` แยกจาก runtime state; ไม่ commit raw market data ส่วนรายงานอยู่ `docs/reports/dream-team-2024-10000000thb/`

แหล่งข้อมูล: [Binance public archives](https://github.com/binance/binance-public-data), [Binance funding history](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History), [Yahoo Finance SPY](https://finance.yahoo.com/quote/SPY/history/)
