# Git ที่นำมาใช้ และระบบหาเงินจากอะไร

เอกสารนี้แยก **ความสามารถของต้นทาง**, **สิ่งที่โปรเจกต์ต่อใช้งานแล้ว** และ **สิ่งที่ยังไม่ได้ทดสอบเงินจริง** อ้างอิง source และการทดสอบวันที่ 30 ตุลาคม 2026 ภาพประกอบเป็นคำอธิบาย ไม่ใช่ผลการลงทุน

![แผนผังบทบาท repository และเส้นทางคำสั่ง](images/repository-roles-th.png)

## 1. Clone อะไรมาบ้าง

`install.sh` clone/pull repository ภายนอก 4 แห่ง ส่วน Freqtrade และ CCXT ติดตั้งเป็น Python packages การ clone หมายถึงมี source บนเครื่อง ไม่ได้แปลว่ามีบริการหรือบอทกำลังซื้อขายอยู่

| ต้นทาง | ตำแหน่งหลัง install | หน้าที่ | โปรเจกต์นี้ใช้จริงอย่างไร |
| --- | --- | --- | --- |
| [kpxintelligence/Vibe-Trading](https://github.com/kpxintelligence/Vibe-Trading) | `~/Vibe-Trading` | ชุดวิจัยตลาด ข้อมูล backtest และ MCP; เป็น fork ของ HKUDS/Vibe-Trading | ติดตั้ง `vibe-trading-mcp` และสร้างตัวอย่าง config ให้ AI client เรียก เครื่องมือยังต้องมี client เชื่อมและสั่งงาน |
| [HKUDS/OpenSpace](https://github.com/HKUDS/OpenSpace) | `~/OpenSpace` | ค้นหา ประเมิน จัดการเวอร์ชัน และพัฒนา skills ของ agent | เตรียม source; package เป็น optional ไม่มี loop ที่เปลี่ยน strategy หรือเพิ่มกำไรเองในระบบนี้ |
| [hummingbot/hummingbot](https://github.com/hummingbot/hummingbot) | `~/hummingbot` | Framework สำหรับ market making, arbitrage, connectors และ Strategy V2 | เก็บ source สำหรับศึกษา ส่วน runtime ใช้ official Docker image ที่ pin digest พร้อม scripts ของ QDT |
| [hummingbot/deploy](https://github.com/hummingbot/deploy) | `~/hummingbot-deploy` | ชุดติดตั้งของ upstream; README ที่ตรวจเป็น Condor Deploy และเลือกติดตั้ง Hummingbot API ได้ | clone สำหรับอ้างอิง ไม่ได้รัน Condor installer; QDT มีตัวติดตั้ง Hummingbot API โดยตรงที่ `scripts/setup_hummingbot.py` |

ส่วนที่เพิ่มเข้ามาโดยไม่ใช่ clone 4 แห่งข้างต้น:

| องค์ประกอบ | ที่มา | บทบาท |
| --- | --- | --- |
| [Freqtrade](https://www.freqtrade.io/en/stable/bot-basics/) | pip, pin ใน `requirements/freqtrade.lock` | โหลด Alpha Rocket, อ่านแท่งเทียน, จัดการวงจร order/trade และฐานข้อมูล |
| [CCXT](https://github.com/ccxt/ccxt) | pip, pin ใน dependency locks | แปลง API ของหลาย exchange เป็นรูปแบบร่วม ใช้ดึงราคา/Funding และส่งคำสั่งของ Yield/Cross Funding |
| [Hummingbot API](https://github.com/hummingbot/hummingbot-api) | Docker image ที่ pin ใน `deploy/hummingbot/images.json` | จัดการ credentials, bot containers, orders, portfolio และเชื่อม Gateway |
| [Hummingbot Gateway](https://github.com/hummingbot/gateway) | Docker image ที่ pin | เชื่อม blockchain/DEX, ขอราคา, จัดการ wallet และส่งธุรกรรมเมื่อได้รับอนุญาต |
| PostgreSQL / EMQX | Docker images ที่ pin | ฐานข้อมูลของ API / MQTT สำหรับสั่งและติดตามบอท |
| Quant Dream Team | repository นี้ | Dashboard, execution journal, risk/HALT, executors, Alpha strategy และตัวเชื่อม Hummingbot |

**หน้าที่ต่างกัน:** Vibe-Trading ช่วยหาข้อมูลและวิเคราะห์, OpenSpace ช่วยจัดการทักษะ, Freqtrade/Hummingbot รันกลยุทธ์, CCXT/Gateway เชื่อมตลาด, QDT ประสานงานและแสดงหลักฐาน ไม่มี library ใดสร้างรายได้เพียงเพราะติดตั้งแล้ว

## 2. เงินมาจากใคร และเกิดจากเหตุการณ์ไหน

![ตัวอย่างกลไกรายได้และต้นทุนของแต่ละระบบ](images/income-mechanisms-th.png)

ตัวเลขต่อไปนี้เป็น **ตัวอย่างสมมติก่อนต้นทุน** ไม่ใช่ผลทดสอบ ไม่ใช่อัตราผลตอบแทนคาดหวัง และห้ามนำรายได้รอบเดียวไปคูณเป็นรายเดือนโดยถือว่าอัตราคงที่

### Yield Vault: ถือ Spot และ Short perpetual

- โค้ดหลัก: [`delta_neutral_executor.py`](../executors/delta_neutral_executor.py), [`quant_core/crypto.py`](../quant_core/crypto.py)
- ซื้อ Spot เช่น ETH แล้ว Short perpetual ของ ETH ในปริมาณที่สอดคล้องกัน เพื่อลดผลจากทิศทางราคา
- เมื่อ Funding ของ perpetual เป็นบวก ผู้ถือ **Long perpetual** จ่ายให้ผู้ถือ **Short perpetual**; ขา Spot ไม่จ่าย Funding ถ้า Funding ติดลบ ทิศทางการจ่ายกลับกัน
- ตัวอย่าง: Short notional 1,000 USDT × Funding 0.01% = รับ 0.10 USDT ในรอบนั้น หากยังถือ position ณ เวลาที่มีการคิด Funding
- 1,000 USDT เป็น **มูลค่าสัญญา** ไม่ใช่ทุนรวม ต้องมีเงินซื้อ Spot, collateral ของ Short และเงินสำรอง margin เพิ่มด้วย
- ผลสุทธิต้องหักค่าเปิด/ปิดทั้งสองขา, slippage, ต้นทุนย้ายเงิน และผลต่าง basis/hedge ที่ไม่สมบูรณ์

ความเสี่ยงยังมี Funding กลับเครื่องหมาย, liquidation ฝั่งอนุพันธ์, exchange ล่ม, hedge เปิดได้เพียงขาเดียว และความเสี่ยงของ stablecoin การ hedge ราคาไม่ได้คุ้มครองเงินฝากหรือรับประกันเงินต้น ดูกลไก Funding จาก [Bybit](https://www.bybit.com/en/help-center/article/Funding-fee-calculation)

**Auto-Guard** ใน [`yield_auto_guard_daemon.py`](../executors/yield_auto_guard_daemon.py) เฝ้าตรวจ Funding และอาจขอปิดตามนโยบาย ไม่ได้หาโอกาสแล้วเปิด position ใหม่เอง และ Dashboard ยังไม่มี ledger รับเงินจริงจาก Funding จึงไม่ควรอ่านตัวเลขประมาณการเป็นรายได้ที่รับแล้ว

### Cross Funding: ส่วนต่าง Funding สองกระดาน

- โค้ด: [`cross_exchange_arb_executor.py`](../executors/cross_exchange_arb_executor.py)
- Long perpetual บนตลาดที่ Funding ต่ำ และ Short perpetual บนตลาดที่ Funding สูง เป็นคนละกลไกกับการซื้อถูกขายแพงจากส่วนต่างราคาทันที
- สมมติสองกระดานคิด Funding ในรอบเดียวกัน 8 ชั่วโมงและมี notional ขาละ 1,000 USDT: ขา Long อัตรา +0.005% **จ่าย** 0.05 USDT; ขา Short อัตรา +0.020% **รับ** 0.20 USDT; ต่างกัน +0.15 USDT ก่อนต้นทุน
- เงินไม่ได้ไหลจาก exchange A ไป exchange B โดยตรง แต่เป็นการรับ/จ่ายกับระบบ Funding ของแต่ละตลาด แล้วเรานำมารวมกัน
- ต้องเทียบ interval และเวลา settlement จริง คำว่า 8 ชั่วโมงในตัวอย่างไม่ใช่กฎของทุกตลาด

มี collateral สองแห่ง ความเสี่ยง liquidation ทั้งสองขา การย้ายทุนไม่ทัน และ order/fee/basis ไม่เท่ากัน การหักล้างราคาในภาพรวมไม่ได้ย้าย margin ให้แต่ละ exchange อัตโนมัติ

### Alpha Rocket: กำไรจากการเปลี่ยนแปลงราคา

- โค้ด: [`AlphaRocketPyramiding.py`](../strategies/AlphaRocketPyramiding.py); Freqtrade เป็นผู้รัน
- ดูแท่ง 15 นาที ใช้ breakout ของช่วง 20 แท่ง, EMA 20/50, volume สูงกว่าเฉลี่ย และ bias จากไฟล์ signal ที่ยังไม่หมดอายุ
- เมื่อมีเงื่อนไขเข้าและผ่าน risk gate จึงเข้า position; เพิ่มไม้เมื่อเข้าเงื่อนไขกำไรและขอบเขตความเสี่ยง ไม่ใช่ระบบการันตีว่าจะชนะรอบถัดไป
- ตัวอย่าง long ซื้อ 100 ขาย 103 ได้ส่วนต่าง 3 ต่อหน่วยก่อนค่าธรรมเนียม; ขายที่ 97 ขาดทุน 3 ระบบ short มีทิศทางกำไรตรงข้าม
- รายได้เกิดเมื่อการคาดทิศทางและการออก position ได้ผล ต้นทุนคือ fee, slippage, Funding ถ้าใช้อนุพันธ์ และการขาดทุนจากสัญญาณผิด

Freqtrade เป็นเครื่องยนต์ execution/backtest ไม่ใช่แหล่งผลตอบแทน กลยุทธ์ต้องมีผลทดสอบนอกชุดฝึกและ Paper ที่รวมต้นทุน; ปัจจุบันยังไม่มีหลักฐานว่ากลยุทธ์นี้ชนะตลาดระยะยาว

### ETF Barbell: มูลค่าหน่วยลงทุนและเงินจ่ายตามนโยบายกองทุน

- โค้ด: [`etf_barbell_engine.py`](../executors/etf_barbell_engine.py)
- อ่านข้อมูลราคา/VIX เพื่อเลือก regime และน้ำหนักเป้าหมาย SPY, GLD, SGOV, TQQQ จากนั้นเปรียบเทียบ holdings จริงและเสนอ/ส่งส่วนต่าง rebalance ผ่าน Alpaca ตามโหมด
- ผลตอบแทนมาจากราคาขายสูงกว่าทุน และเงินจ่ายของกองทุนที่มีนโยบายจ่าย ไม่ใช่ทุก ETF จ่ายเงินสม่ำเสมอ เช่น [SGOV](https://www.ishares.com/us/products/314116/sgov) ลงทุนใน Treasury อายุสั้นและมีการจ่ายรายเดือนตามนโยบายกองทุน
- เงินจ่ายไม่ใช่กำไรฟรีนอกมูลค่าพอร์ต ต้องดู total return รวมการปรับ NAV, ภาษี, ค่าธรรมเนียม และ USD/THB
- ไม่มี covered-call engine ที่เขียน option ให้เองในโค้ดปัจจุบัน และไม่มี scheduler rebalance ETF อัตโนมัติ

ชื่อ Barbell และการมี SGOV ไม่ทำให้ทั้งพอร์ตปลอดภัย TQQQ เป็น leveraged ETF และไม่ควรถูกอธิบายว่าเป็นเงินสำรองเกษียณที่รับประกัน ดูข้อจำกัดของ leverage จาก [Investor.gov](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/leveraged-investing-strategies-know-risks-using-these-advanced-investment-tools)

### Hummingbot Market Making: รับส่วนต่างเมื่อคำสั่งทั้งสองด้านได้ fill

- Dashboard → Hummingbot API → container ของบอท → CEX connector
- Paper ใช้ [`qdt_paper_mm.py`](../deploy/hummingbot/scripts/qdt_paper_mm.py): เงินจำลองครึ่งหนึ่งเป็น base อีกครึ่งเป็น quote ตั้ง bid/ask รอบ mid-price และปรับคำสั่งทุก 30 วินาที
- ขนาดแต่ละ order เริ่มประมาณ 5% ของงบจำลอง แล้วผ่าน budget checker ของ connector; budget 1,000 และ drawdown 20 ในฟอร์มเป็นค่าทดลอง ไม่ใช่คำแนะนำสัดส่วนเงินลงทุน
- ตัวอย่างซื้อ 99.90 แล้วขาย 100.10 ได้ spread 0.20 ก่อน fee หากซื้อแล้วราคาลงอาจติดสินทรัพย์ค้างและขาดทุนมากกว่า spread ที่ตั้งใจรับ
- Paper equity รวมกำไร/ขาดทุนจากมูลค่าสินทรัพย์ที่ถือ และ fee ที่ simulator หัก จึงไม่ใช่กำไรจาก spread เพียงอย่างเดียว

Live path ใช้ Strategy V2 controller `pmm_simple` แบบ Spot และกำหนด leverage 1 ใน config แต่ยังล็อกอยู่และยังไม่ผ่านการทดสอบเงินจริง

### Hummingbot Arbitrage: ราคาอีกตลาดสูงกว่า หลังหักต้นทุน

- Paper ใช้ [`qdt_paper_arb.py`](../deploy/hummingbot/scripts/qdt_paper_arb.py) อ่าน order book ของสอง CEX และใช้เงิน/สินทรัพย์จำลองที่เตรียมไว้ทั้งสองตลาด
- ซื้อจาก ask ที่ต่ำ และขายที่ bid ที่สูง เมื่อส่วนต่างสุทธิหลัง fee ตาม connector มากกว่า threshold และเผื่อ slippage อีก 0.2% ซึ่งเป็นสมมติฐาน ไม่ใช่ราคาที่รับประกัน
- มีทั้ง base และ quote ที่แต่ละกระดาน ไม่รอถอนเงินข้ามกระดานระหว่าง order; เงินรวมถูกแบ่งสี่ส่วนตั้งต้น
- หากรอ fill หรือมีขาล้มเหลวจะไม่เปิดรอบใหม่ทับ; การเห็นบอท `running` หมายถึงกำลังเฝ้าตลาด ไม่ได้แปลว่าพบโอกาสหรือมี arbitrage fill แล้ว
- ชุด CEX–DEX Live มีเส้นทาง controller/Gateway แต่ยังไม่รับรอง chain/network/wallet configuration, settlement หรือผลจากเงินจริง

### DeFi: Swap เป็นการซื้อขาย; LP อาจได้รับส่วนแบ่งค่าธรรมเนียม

Gateway เป็นทางเชื่อม ไม่ใช่กลยุทธ์หาเงินด้วยตัวเอง:

1. **Swap / arbitrage:** กำไรต้องมาจากราคาหรือส่วนต่างที่เหลือหลังค่าธรรมเนียม DEX, gas และ slippage การกด Swap อย่างเดียวมีต้นทุน
2. **Liquidity provision:** ผู้ Swap จ่ายค่าธรรมเนียม บางส่วนจัดสรรให้ LP ตามกฎ pool/ส่วนแบ่ง/ช่วงราคาที่มีสภาพคล่อง โดยผลสุทธิยังอาจขาดทุนจากราคา, impermanent loss และ smart contract

Dashboard ขอ quote จริงและอ่านเครือข่ายได้แล้ว รองรับการเชื่อม wallet และอ่าน LP positions ผ่าน API; ยังไม่มี LP automation เปิด/ปรับช่วง/ถอน/เก็บค่าธรรมเนียมที่ผ่าน end-to-end และยังไม่ได้ส่ง transaction จริง ไม่มีการสร้าง “Paper fill” DeFi ปลอมเพื่อแสดงกำไร

## 3. อ่านผลอย่างไรไม่ให้หลงกับตัวเลข

| สิ่งที่เห็น | ความหมาย | ยังยืนยันอะไรไม่ได้ |
| --- | --- | --- |
| Source clone สำเร็จ | มีไฟล์ | บอทกำลังรันหรือบัญชีเชื่อมแล้ว |
| API / MQTT พร้อม | โครงสร้างพื้นฐานตอบกลับ | มี order หรือมีกำไร |
| `running` + รายงานสด | strategy ส่งข้อมูลล่าสุด | มี fill, ถอนกำไรได้ หรือกลยุทธ์ดี |
| `submitted` | ส่งคำขอไปแล้ว | คำสั่ง matched/transaction confirmed |
| `unknown` | ยังยืนยันผลไม่ได้ | คำสั่งล้มเหลวจนส่งใหม่ได้อย่างปลอดภัย |
| `stopped` | strategy แจ้งว่าหยุดแล้ว | ไม่มี asset/position/open order เหลือบนทุกตลาด |
| Paper P&L | มูลค่าพอร์ตจำลอง | ผลตอบแทน Live หรือเงินที่ใช้จ่ายได้ |
| Funding estimate / quote | อัตราหรือราคาที่อ่านมา | รับเงินจริงหรือ execute ได้ที่ราคานั้น |

สูตรประเมินที่ต้องเก็บหลักฐานคือ **กำไร/ขาดทุนจากการซื้อขาย + Funding/เงินจ่าย/fee ที่รับจริง − trading fee − gas − slippage − ค่าย้ายเงิน − ค่าเดินระบบ/ข้อมูล/AI − ภาษีที่เกี่ยวข้อง** อย่าบวกซ้ำ fee ที่ถูกหักในยอดบัญชีแล้ว และแยกกำไรที่ปิดแล้วออกจากมูลค่าที่เปลี่ยนตามตลาด

อ่านต่อ: [ติดตั้งและใช้ Hummingbot](hummingbot.md), [หลักการรักษาทุนและเกณฑ์ก่อนใช้เงินจริง](capital-preservation.md), [คู่มือ Core ฉบับเต็ม](../README.md#bot-core)

ภาพสองภาพสร้างด้วย built-in imagegen และตรวจแก้ความหมาย Funding/เส้นทาง Gateway แล้ว ดู [prompts และที่มาของภาพ](image-prompts-th.md)
