# Hummingbot: ติดตั้ง ใช้ Paper และเชื่อม CEX / DeFi

**Growth Portfolio:** เมื่อเปิดบัญชีรวมแล้ว ต้องตั้ง Paper FX ของ quote currency ก่อนสร้างบอท ทุนและ loss limit จะผ่าน gate รวม รายงาน equity Paper ถูกบันทึกเข้าบัญชี THB และ lease ถูกระงับเมื่อผิดเงื่อนไข อ่าน [คู่มือ Growth](growth-portfolio.md) รุ่นนี้ล็อก Live เพิ่มเติมที่โค้ดส่วนกลาง การแก้ `live_enabled` ในไฟล์ไม่ปลดล็อกเส้นทาง QDT

QDT ต่อกับ Hummingbot API จริงผ่าน backend และเพิ่มหน้า **Hummingbot** ใน Dashboard ใช้ official images ที่ pin digest ไม่ได้รันจาก source ที่ clone ไว้ การติดตั้งเปิด API, database และ MQTT แต่ **ไม่เริ่ม trading strategy**; Live ปิดและวงเงิน Live เป็นศูนย์ในการติดตั้งใหม่

ขอบเขตปัจจุบันคือระบบทดลองและติดตามงาน มี CEX Paper ที่รันได้และ DeFi quote ที่ตรวจแล้ว ยังไม่ใช่ระบบรายได้เกษียณที่รับรองผล ดู [หลักการรักษาทุน](capital-preservation.md) และ [กลไกรายได้แต่ละตัว](repositories-and-income-th.md)

![หน้า Hummingbot จาก backend ในเครื่อง — เงินจำลอง ไม่มี Live order](images/hummingbot-desktop.png)

## 1. สิ่งที่ต่อไว้

| ส่วน | ทำอะไรได้ | สถานะหลักฐาน |
| --- | --- | --- |
| API / PostgreSQL / EMQX | จัดการ bot containers, credentials, performance และคำสั่ง MQTT | ติดตั้งและตรวจ health ใน Docker Desktop บน macOS ARM64 แล้ว |
| CEX Paper Market Making | ดูราคา Binance, วาง/ยกเลิก order จำลอง, รายงาน equity/drawdown | ทดสอบ runtime จริงด้วยเงินสมมติ |
| CEX Paper Arbitrage | อ่าน Binance + KuCoin, เทียบส่วนต่างหลัง fee, รอจังหวะเข้า | ทดสอบรับข้อมูล/รายงานจริง; การเฝ้าตลาดไม่ยืนยันว่ามี arbitrage fill |
| Bot lifecycle | สร้าง, ขอหยุด, ดู history, stop-and-archive | ทดสอบ Paper; `submitted` ยังไม่แปลว่ารันแล้ว |
| Exchange account | โหลดแบบฟอร์ม keys ตาม connector, บันทึกใน Hummingbot, อ่าน portfolio/orders/trades | มี API integration และ offline/UI tests; ยังไม่ใส่ credentials จริง |
| Gateway | เริ่ม container ที่มี TLS/mTLS, อ่านเครือข่าย/DEX | เปิดจริงและอ่านข้อมูลได้ |
| Swap quote | ขอราคาโดยไม่ลงนามหรือส่งเหรียญ, อายุยืนยันไม่เกิน 30 วินาที | ทดสอบ Jupiter SOL-USDC แบบ read-only |
| Wallet / LP positions | ส่ง key ไปเก็บใน Gateway, อ่าน wallet/สถานะ CLMM | มีเส้นทาง API; ยังไม่ได้ทดสอบกับ wallet ที่มีเงิน |
| Live MM / Arbitrage / Swap | มีเส้นทางส่งผ่าน Hummingbot controller/Gateway และ allocation gate | ล็อกไว้ ยังไม่ทดสอบเงินจริง ไม่มีปุ่มปลดล็อก Live บน Dashboard |
| LP automation | เปิด/เปลี่ยนช่วง/ถอน/เก็บค่าธรรมเนียมอัตโนมัติ | ยังไม่ได้ทำเป็น workflow ใน QDT; upstream API มีความสามารถเพิ่มเติมที่ต้องทดสอบแยก |

## 2. ติดตั้งเฉพาะ Hummingbot บนเครื่องที่มี Dashboard แล้ว

ต้องมี Git, Python 3 และ Docker Engine/Desktop ที่เริ่มทำงานแล้ว พร้อม Docker Compose v2 ขึ้นไป ตัว setup ใช้ Python standard library จึงไม่ต้องติดตั้ง Hummingbot ด้วย pip บน host ส่วน Dashboard ใช้ environment ตาม README

สำหรับเครื่องนี้ทดสอบ Docker Desktop แล้ว สำหรับ Linux เตรียม Docker ตาม [คู่มือทางการ](https://docs.docker.com/engine/install/) และให้ผู้ใช้รัน `docker info` ได้ ไม่ต้องเปิด Docker TCP socket ออกอินเทอร์เน็ต

จากโฟลเดอร์ Quant-Dream-Team:

```bash
docker info
docker compose version
python3 scripts/setup_hummingbot.py
```

สคริปต์จะ:

1. ตรวจ Docker/Compose และดึง Hummingbot API, client, Gateway ตาม digest ใน `deploy/hummingbot/images.json`
2. สร้าง `~/hummingbot-stack` และรหัสสุ่มสำหรับ API, การเข้ารหัส config, database และ MQTT; ไฟล์ลับเป็น permission 600
3. เตรียม profile `qdt-paper` และ `qdt-live` แยกกัน ไม่ใส่ exchange key หรือ wallet key ให้
4. คัดลอก scripts ของ QDT เข้า runtime และ build API patch สำหรับ bridge network บน Linux/macOS
5. เปิด API + PostgreSQL + EMQX แล้วรอ API ยืนยัน MQTT พร้อม
6. บันทึกการเชื่อมต่อใน `~/.vibe-trading/hummingbot_connection.json` สำหรับ Dashboard

เปลี่ยน path/port ได้ เช่น:

```bash
python3 scripts/setup_hummingbot.py --directory "$HOME/hummingbot-stack" --state "$HOME/.vibe-trading" --port 8090
```

`--state` ต้องตรงกับ `QUANT_STATE_DIR` ของ Dashboard การเปลี่ยน `--directory` หรือ `--state` ไม่ได้สร้าง stack อิสระหลายชุด: Compose project/network และชื่อ Gateway ของชุดนี้ใช้ชื่อคงที่ ให้ใช้ **หนึ่ง stack ต่อ Docker host** จนกว่าจะเพิ่มการแยก namespace ครบ

การรัน setup ซ้ำเก็บรหัส/profile เดิม แต่คัดลอก scripts และอาจ recreate API container ควรหยุดและตรวจบอทก่อนอัปเดต เพราะการหยุด health heartbeat อาจทำให้ guard ขอหยุดบอท ไม่ใช่ระบบ rolling upgrade ของกลยุทธ์

## 3. เปิด Dashboard และเริ่ม Paper

ถ้ามี environment ของ repo อยู่แล้ว:

```bash
DASHBOARD_HOST=127.0.0.1 DASHBOARD_PORT=8800 .venv/bin/python dashboard/server.py
```

ถ้ายังไม่มี environment ให้ทำ [ขั้นตอน Dashboard backend](../README.md#local-install) ก่อน เมื่อใช้ installer เต็มบน Linux บริการ Dashboard จะรันจาก `~/quant-dashboard` และอ่าน core จาก `~/.vibe-trading/lib`

1. เปิด Dashboard แล้วเชื่อมด้วย PIN ที่อยู่ใน `~/.vibe-trading/.dashboard_token` หรือค่าที่กำหนดเองผ่าน `DASHBOARD_ACCESS_KEY`
2. เปิดแท็บ **Hummingbot** ตรวจ `API`, `MQTT`, `Guard` ว่าพร้อม การแสดงพร้อมไม่ได้แปลว่ามีการเทรด
3. เลือก **Paper**, Market Making, `binance`, `ETH-USDT` ใช้งบจำลอง ไม่ต้องใส่ key
4. กด **สร้างและเริ่ม Paper bot** แล้วรอสถานะจากบอท ชื่อขึ้นต้น `qdt-paper-`; คำตอบแรก `submitted` เป็นเพียงผลการส่งคำขอ
5. สำหรับ Arbitrage ใช้ CEX ที่สอง `kucoin` และคู่เดียวกัน `ETH-USDT` มี base/quote จำลองในทั้งสองกระดาน
6. กด **หยุด** เมื่อจบการทดลอง แล้วตรวจสถานะและ open orders; กด **เก็บบอท** เพื่อเก็บข้อมูลและนำ container ออกหลัง upstream ยืนยัน

Paper connector ที่อนุญาตคือ Binance, KuCoin, Kraken และ Gate.io; runtime smoke test ครั้งนี้ตรวจเฉพาะ Binance/KuCoin คู่ที่ซื้อขายได้และการเข้าถึงแต่ละประเทศต้องตรวจจากตลาดจริง หาก exchange ไม่พร้อมให้แก้การเชื่อมต่อ ไม่ใช้ราคาแต่งขึ้น

### ตัวเลข Paper หมายถึงอะไร

- MM แบ่งทุนสมมติเป็น base/quote อย่างละครึ่ง; Arbitrage แบ่ง base/quote ในสองตลาด รวมสี่ส่วน
- Equity = quote balance + base balance × mid-price ของแต่ละตลาด; simulator หัก trading fee ตาม connector แล้ว แต่ยังไม่รวมค่า infrastructure หรือภาษี
- P&L เป็น equity ลบทุนจำลองเริ่มต้น รวมกำไร/ขาดทุนที่ยังไม่ขายด้วย ไม่ใช่เฉพาะรายได้จาก market making/arbitrage
- Drawdown ใช้จุดสูงสุดของ equity **ตั้งแต่เริ่มรอบนี้** การเริ่มบอทใหม่เริ่มนับใหม่ ไม่ใช่ daily loss cap ที่จำวันไว้
- Paper order ไม่ส่งเข้ากระดานจริง การจำลอง queue position, liquidity, slippage และ failure ไม่เหมือน Live ทุกกรณี
- ไม่รวม Hummingbot P&L เข้า Daily Report ของ Alpha เพื่อหลีกเลี่ยงนำข้อมูลคนละบัญชี/วิธีคำนวณมารวมโดยไม่มี ledger กลาง

## 4. เชื่อม CEX และใช้ DeFi

### CEX

ใน **บัญชีทดลองแยกจากเงินหลัก** เลือก connector → โหลดช่องเชื่อมต่อ → ใส่ key ในหน้าเว็บที่เชื่อถือได้ บันทึกไว้ใน Hummingbot profile `qdt-live` การบันทึก key ไม่ปลดล็อก Live และไม่เริ่ม order

ใช้บัญชี/subaccount แยกที่มีเฉพาะทุนทดลอง และ key ที่ไม่มีสิทธิ์ถอนเงิน การตั้ง API permission ต้องตรวจบน exchange เอง QDT ไม่สามารถพิสูจน์หรือแก้ permission ของทุกกระดานให้ได้ ห้ามส่ง key ทางแชต

ปุ่มยอดบัญชี/ออเดอร์/รายการซื้อขายอ่านจาก Hummingbot API สำหรับ `qdt-live` ไม่ใช่บัญชีจำลองใน container และไม่ใช่ยอดรวมทุก engine

### DeFi / Gateway

1. กด **เปิด Gateway** และรอสถานะพร้อม; Gateway ของรุ่นที่ pin ใช้ TLS/mTLS
2. กด **ดูเครือข่ายและ DEX** เพื่ออ่านรายการที่ runtime รองรับ
3. ทดลอง quote เริ่มต้น `jupiter`, `solana-mainnet-beta`, `SOL-USDC`, BUY 0.1, slippage 0.5% เป็นการอ่านราคา ไม่ต้องเชื่อม wallet
4. ข้อมูล quote หมดอายุภายใน 30 วินาที และยังไม่รวม gas; approximate quote จะไม่ถูกส่ง execute จาก QDT
5. Wallet ต้องเป็น wallet ทดลองแยก ช่อง key ส่งไป Gateway เพื่อเก็บแบบเข้ารหัส จากนั้น Gateway มีอำนาจลงนามของ wallet นั้นได้
6. ปุ่ม LP เป็นการอ่าน positions ไม่ได้ฝาก liquidity หรือเก็บ fee ให้ หากยังไม่มี wallet/position จะไม่มีข้อมูลที่ใช้ยืนยันรายได้

QDT ไม่มี DeFi Paper execution และไม่มีการส่งเงินจริงใน smoke test ครั้งนี้ แม้จะมี `transaction_hash` ก็ต้องตรวจการยืนยันบน chain และยอด balance ต่อก่อนถือว่าธุรกรรมสำเร็จ

## 5. Guard, HALT และขอบเขตความปลอดภัย

```mermaid
flowchart LR
    D[Dashboard backend] -->|ตรวจ API / MQTT ทุก 5 วินาที| L[lease อายุ 45 วินาที]
    H[HALT ของ QDT] -->|ไม่อนุญาตทำงาน| L
    L -->|mount เฉพาะโฟลเดอร์ guard แบบอ่านอย่างเดียว| B[Hummingbot scripts]
    B -->|หมดอายุ / ถูกเพิกถอน| S[ขอหยุด strategy และยกเลิกคำสั่ง]
    S --> V[ตรวจ exchange orders / positions ต่อ]
```

- บอทตรวจ lease ทุก tick รวมช่วงที่ connector ยังเริ่มต้นไม่พร้อม เพื่อไม่ติดรอจนข้าม HALT
- ปิดหน้า browser ไม่ทำให้ lease หยุด เพราะ guard อยู่ใน backend; ปิด backend หรือ health check ล้มเหลวต่อเนื่องจน lease อายุ 45 วินาที บอทจะขอหยุด
- HTTP health timeout สั้น ๆ ไม่ต่ออายุ lease แต่ใช้เวลาที่เหลือของ lease เดิม; MQTT แจ้ง disconnected หรือ HALT จะเพิกถอนสิทธิ์ มี tolerance เวลา VM ต่างจาก host ได้ไม่เกิน 2 วินาที
- หาก Docker bind mount อ่านไฟล์ไม่ได้ชั่วคราว ใช้ได้เพียงเวลาที่เหลือของ lease ที่อ่านสำเร็จก่อนหน้า ไม่ต่ออายุเอง และเมื่อเริ่มบอทโดยไม่มี lease ที่ใช้ได้จะหยุด
- หลังขอหยุด **ไม่กลับมาเทรดเอง** เมื่อ Dashboard ฟื้น ต้องตรวจแล้วสร้าง/เริ่มงานใหม่อย่างตั้งใจ
- หยุดเป็น best effort หากเน็ต/exchange/Docker process เสียหายอาจยกเลิกไม่สำเร็จ และการหยุดไม่ได้ขาย inventory หรือปิดทุก position ให้หมด
- Live ต้องผ่านทั้ง `live_enabled`, วงเงินรวมและ lease วงเงินเริ่มต้นเป็นศูนย์; ไม่มี UI เปิด Live เพราะยังมีรายการตรวจที่ไม่ผ่าน
- ข้อจำกัดนี้ใช้กับคำสั่งผ่าน QDT และ scripts ที่มี guard เท่านั้น ผู้ที่มีรหัส upstream Hummingbot API สามารถเรียก API/CLI โดยตรงซึ่งไม่ผ่าน QDT gate ได้ และ HALT ไม่ควบคุมบอทภายนอก ดังนั้นการยังไม่ใส่ credentials/wallet ที่มีเงินจริงเป็นขอบเขตป้องกันที่สำคัญในระยะทดลอง
- คำขอแต่ละครั้งมี request ID และบันทึกก่อนส่งออก หาก timeout ถือเป็น `unknown` และไม่ retry เป็น order ใหม่อัตโนมัติ ใช้ ID เดิมกับ payload ที่เปลี่ยนไม่ได้
- วงเงิน Live ที่สำรองไว้ไม่คืนเองหลัง stop/archive หรือผลคลุมเครือ ต้อง reconcile ของจริงก่อน ปัจจุบันยังไม่มี workflow ปลดวงเงินที่ผ่าน UAT
- MM สำรองงบตามกลยุทธ์; Arbitrage Live สำรอง 4 เท่าของงบต่อรอบเพื่อเผื่อ base/quote สองตลาด; เป็น allocation gate ไม่ใช่ขาดทุนสูงสุดที่รับประกัน Quote currencies และ gas ยังต้องมีบัญชีต้นทุนแยกที่ถูกต้อง
- Broker keys, wallet keys และข้อมูล state ส่วนอื่นไม่ถูก mount เข้า bot containers มีเพียงโฟลเดอร์ `hummingbot-guard` สำหรับ lease ส่วน upstream credentials ที่บอทจำเป็นต้องใช้จัดการผ่าน profile ของ Hummingbot

## 6. Network และข้อมูลที่ต้องเก็บรักษา

| จุด | ค่าเริ่มต้น |
| --- | --- |
| Dashboard | localhost:8800 (หรือพอร์ตที่ตั้งเอง) + PIN |
| Hummingbot API / API docs | localhost:8090 / `http://127.0.0.1:8090/docs` + Basic Auth |
| Gateway | localhost:15888, TLS/mTLS |
| PostgreSQL / MQTT | network ภายใน Docker ไม่มี host port |
| Runtime/config/data/log/archive | `~/hummingbot-stack` และ Docker volumes |
| รหัสสำหรับ setup | `~/hummingbot-stack/installation.json`, `.env`, `auth-bootstrap.csv` |
| การเชื่อมต่อและ operation journal ของ QDT | `~/.vibe-trading/hummingbot_connection.json`, `hummingbot_operations.json` |
| Guard | `~/.vibe-trading/hummingbot-guard/lease.json` |
| Quotes ชั่วคราว | `~/.vibe-trading/hummingbot_quotes.json` |

API มีสิทธิ์ Docker socket เพื่อสร้าง/หยุด containers จึงเป็นบริการที่ต้องเชื่อถือได้และไม่ควรเปิด public ใช้ localhost/SSH tunnel หรือ private network; HTTPS จำเป็นถ้า API connection ข้ามเครื่อง แยกรหัส Dashboard PIN ออกจาก Hummingbot API password

การสำรองข้อมูลต้องเก็บทั้ง runtime directory และ PostgreSQL/EMQX volumes แบบเข้ารหัสและทดสอบ restore อย่า commit `.env`, connection file หรือ wallet backups เข้า Git อย่าเปลี่ยน `CONFIG_PASSWORD` โดยไม่มีแผนย้ายข้อมูลเข้ารหัส

## 7. ตรวจบริการและแก้ปัญหา

```bash
cd "$HOME/hummingbot-stack"
docker compose ps
docker compose logs --tail 100 api
docker compose logs --tail 100 emqx
```

| อาการ | สิ่งที่ควรตรวจ |
| --- | --- |
| Docker socket ติดต่อไม่ได้ | Docker daemon/Desktop เริ่มแล้วหรือยัง และ CLI context ถูกหรือไม่ |
| API พร้อม แต่ MQTT ไม่พร้อม | EMQX health, auth-bootstrap, username/password; ไม่ถือว่า API health แทน MQTT health ได้ |
| Guard ไม่พร้อม | Dashboard backend รันอยู่หรือไม่, state path ตรงกันหรือไม่, HALT, อายุ lease และเวลาของ host/VM |
| สร้างแล้ว `unknown` | ดู operation ID, container และ bot logs ก่อน ห้ามสร้าง ID ใหม่เพื่อเดาว่าคำขอเดิมล้มเหลว |
| `running` แต่ไม่ซื้อขาย | strategy อาจกำลังรอส่วนต่างหลัง fee/รอ order book; ไม่ใช่ bug เสมอไป |
| บอทหยุดแต่ upstream ยังบอก running | QDT ใช้ lifecycle timestamp ของ strategy แทน cached heartbeat; ข้อมูลเก่าเกิน 30 วินาทีแสดง unknown |
| Quote error | ชื่อ connector/network/token, RPC/API quota และ upstream logs; ไม่ใช่ทุก DEX ใช้ค่าตั้งต้นเดียวกัน |
| ไม่เห็นกำไรในหน้าภาพรวม | Hummingbot แยกรายงานไว้ในแท็บของตนเอง ยังไม่รวมบัญชีเข้ากับ Alpha |

ปิดบริการ API ด้วย `docker compose stop` **หลังหยุดและตรวจบอท** บอท/Gateway ที่ API สร้างอยู่นอก Compose services ดังนั้น `compose stop` ไม่ได้ลบหรือยืนยันการหยุดทุก container แทนการตรวจจริง

## 8. ทดสอบและขอบเขตที่ยังไม่ผ่าน

```bash
.venv/bin/python tests/test_system.py
.venv/bin/python tests/test_dashboard_browser.py
.venv/bin/python tests/test_hummingbot_browser.py
```

Offline tests ใช้ state ชั่วคราวและ fake upstream ไม่เชื่อม exchange; browser tests ใช้ API fixtures ส่วน runtime smoke test แยกใช้ API/Docker จริงและ public order books ด้วยเงินสมมติ ตรวจรายละเอียดใน [บันทึกการตรวจ](hummingbot-validation.md)

ยังต้องทำก่อนใช้งานเงินจริง: ยืนยัน fill และ fee ของแต่ละ exchange, partial-fill/hedge failure, cancellation ช่วง outage, stale market-data policy, chain reorg/transaction confirmation, gas ledger, wallet/LP UAT, performance หลังต้นทุนหลายสภาวะตลาด, daily loss ที่คงข้าม restart, risk budget รวมทุก engine, alerts และ backup/restore ปัจจุบันไม่มีการรับรองว่าระบบทำรายได้สม่ำเสมอหรือคุ้มครองเงินต้น

อ้างอิง: [Hummingbot API](https://github.com/hummingbot/hummingbot-api), [Hummingbot client](https://github.com/hummingbot/hummingbot), [Gateway](https://github.com/hummingbot/gateway)
