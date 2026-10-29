# 🏆 Quant Dream Team — คู่มือการใช้งานฉบับสมบูรณ์ (All-in-One 24/7 Barbell Trading Stack)

ชุดติดตั้งระบบบริหารพอร์ตและเทรดอัตโนมัติแบบครบวงจร (**All-in-One 24/7 VPS Installer**) ทั้งฝั่ง **Crypto** และ **US ETF สหรัฐฯ / ทองคำ** มาพร้อม **หน้าเว็บ Master Command Center Dashboard (ภาษาไทย รองรับทั้งคอมและมือถือ)**, **เกราะความปลอดภัย Tailscale Zero-Trust 6 ชั้น**, และ **ระบบตั้งระดับความเสี่ยง + เป้ากำไรรายวัน + กฎพิทักษ์เงินต้นอัตโนมัติ** โดยเชื่อมต่อกับ **`https://x.ai/bot` (Grok Bot)** ผ่านระบบ **MCP** (**ไม่ต้องเสียค่า LLM API เพิ่มซ้ำซ้อน 0 บาท**)

---

## 🖼️ ภาพรวมหน้าจอศูนย์บัญชาการ (Master Command Center Dashboard)

![หน้าจอศูนย์บัญชาการ Master Dashboard](docs/images/dashboard-preview.svg)

### คำอธิบายจุดควบคุมบนหน้าเว็บ (ตามหมายเลขในภาพ ① – ⑥)
* **① ปุ่มหยุดฉุกเฉิน (`🚨 KILL SWITCH`):** กดปุ๊บตัดการทำงานของบอททุกตัวทันที (แม้กำลังซอยไม้ TWAP อยู่กลางคัน) และสลับกลับสู่โหมดจำลองปลอดภัย
* **② แผงเลือกระดับความเสี่ยง & เป้ากำไรรายวัน (`🛡️ Capital Shield Governor`):** เลือกเกียร์ความเสี่ยงได้ 4 ระดับ (`🐢 รักษาเงินต้น 100%`, `⚖️ สมดุล`, `🚀 ล่าแจ็กพอต`, `🎛️ กำหนดเอง`) พร้อมตั้ง `% เป้ากำไรรายวัน` และ `% ลิมิตห้ามขาดทุนเกินวันนี้`
* **③ ตู้เซฟตั้งค่า API Key (`🔐 chmod 600`):** วางคีย์โบรกเกอร์ผ่านหน้าเว็บได้ทันที รองรับ **Binance, OKX, Bybit, Bitget, Gate.io, KuCoin, Hyperliquid** และ **Alpaca Markets (ETF สหรัฐฯ)** พร้อมช่องตั้งชื่อห้องแจ้งเตือนเข้ามือถือฟรีผ่านแอป **ntfy**
* **④ พอร์ตที่ 1 — เก็บค่าเช่า Funding Rate (`🛡️ Yield-Vault TWAP`):** เช็คเรต Funding Rate สดทุก 8 ชม., คำนวณ `% ต่อปี (APY)` และวันคืนทุนค่าคอมมิชชัน (`0.14%`) พร้อมปุ่มสั่ง **ซอยไม้เปิด (`Buy Spot + Short Perp 1x`)** และปุ่ม **ซอยไม้ปิดรวบ 2 ขา (`Unwind กลับเป็น USDT`)** ที่มีระบบ **Atomic Rollback** ป้องกันขาหลุด 100%
* **⑤ พอร์ตที่ 2 — ล่าแจ็กพอต (`🚀 Alpha-Rocket Freqtrade`):** เฝ้ากราฟระดับวินาที ฝังคำสั่ง Stop Loss ไว้บนเซิร์ฟเวอร์กระดานเทรดโดยตรง (`stoploss_on_exchange = True`), เลื่อน Stop Loss บังหน้าทุนอัตโนมัติเมื่อบวกแตะ `+1.2%` และทบไม้ขาขึ้นด้วยกำไรลอยตัว 3 ชั้น (`+3%`, `+6%`, `+10%`)
* **⑥ พอร์ต ETF สหรัฐฯ & ทองคำ (`🏛️ US ETF Barbell Shield`):** สแกน `SPY`, `QQQ`, `GLD`, `SGOV` (พันธบัตรรัฐบาลสหรัฐฯ กินดอก ~5%/ปี), `IBIT`, และ `TQQQ`/`SOXL` พร้อมคำนวณราคา **Strike ขาย Covered Call ปลอดภัย** และสลับหนีเข้าพันธบัตร `SGOV` อัตโนมัติเมื่อตลาดหุ้นเกิดวิกฤต (`VIX` พุ่ง หรือหลุด `SMA200`)

---

## 🏗️ สถาปัตยกรรมระบบ & กลไกพิทักษ์เงินต้น 4 ชั้น

| สถาปัตยกรรมรวมทั้งระบบ (System Architecture) | กลไกพิทักษ์เงินต้น & เป้ากำไรรายวัน (4-Layer Capital Shield) |
| :---: | :---: |
| ![Quant Dream Team Architecture](docs/images/quant_dream_team_architecture.jpg) | ![4-Layer Capital Shield Flow](docs/images/barbell_capital_shield_flow.jpg) |

---

## ⚡ ขั้นตอนที่ 1: ติดตั้งลง Hostinger VPS + เปิดเกราะ Tailscale (รันแค่ 4 บรรทัดจบ!)

เปิด Terminal ของเครื่อง VPS (Ubuntu 22.04 / 24.04) แล้วก๊อปปี้คำสั่งนี้ไปวางรันได้เลย:

```bash
git clone https://github.com/kpxintelligence/Quant-Dream-Team.git
cd Quant-Dream-Team
chmod +x install.sh harden-security.sh setup-keys.sh
./install.sh && ./harden-security.sh
```

### สิ่งที่สคริปต์ทำให้คุณอัตโนมัติ:
1. ติดตั้ง **Vibe-Trading (478 Alphas + 83 MCP Tools)**, **OpenSpace**, **Freqtrade**, **Yield TWAP & ETF Executors**, และ **Master Dashboard (พอร์ต `8800`)**
2. ติดตั้ง **Tailscale VPN + กำแพงไฟ UFW + Fail2Ban** และซ่อนหน้าเว็บ Dashboard ไว้หลังเลข IP ส่วนตัวของ Tailscale (`http://100.x.y.z:8800`)
3. แสดง **ลิงก์เข้าหน้าเว็บส่วนตัว** และ **รหัสผ่าน `Dashboard PIN`** บนหน้าจอ (หากลืมรหัส พิมพ์ `cat ~/.vibe-trading/.dashboard_token` ดูได้ตลอดเวลา)

---

## 📱 ขั้นตอนที่ 2: เปิดดูและสั่งงานจากมือถือ (iPhone / Android) หรือคอมเครื่องอื่น

1. ดาวน์โหลดแอป **Tailscale** (ฟรี) ลงในมือถือของคุณ แล้วล็อกอินด้วยอีเมลเดียวกับที่ใช้บน VPS
2. เปิดแอป **Safari** หรือ **Chrome** บนมือถือ แล้วพิมพ์ลิงก์ Tailscale ของคุณ เช่น:
   👉 **`http://100.x.y.z:8800`**
3. กรอกรหัส **`Dashboard PIN`** ครั้งแรกครั้งเดียว มือถือจะจำรหัสไว้ให้อัตโนมัติ
4. **(แนะนำ)** กดปุ่ม **Share (แชร์)** ➔ **Add to Home Screen (เพิ่มไปยังหน้าจอโฮม)** เพื่อให้มีไอคอนแอป **Quant Dream Team** อยู่บนหน้าจอมือถือ กดเข้าเช็คพอร์ตและปรับเป้ากำไรรายวันได้ทันที!
5. **(แจ้งเตือนเด้งเข้ามือถือฟรี)** ดาวน์โหลดแอป **ntfy** ลงมือถือ กด `+` ตั้งชื่อห้องลับของคุณ (เช่น `ball-quant-alert-99`) แล้วนำชื่อนี้ไปกรอกในช่อง **`📲 แจ้งเตือนเข้ามือถือฟรี (แอป ntfy)`** บนหน้าเว็บ Dashboard

---

## 🔐 ขั้นตอนที่ 3: วิธีสร้างและกรอก API Key โบรกเกอร์ให้ปลอดภัย 100%

### กฎเหล็ก 3 ข้อตอนสร้าง API Key ใน Binance / OKX / Bybit / Alpaca:
1. ✅ **เปิดเฉพาะสิทธิ์:** `Enable Reading (อ่านพอร์ต)` และ `Enable Spot & Futures Trading (ส่งคำสั่งซื้อขาย)`
2. ❌ **ห้ามติ๊กช่อง `Enable Withdrawals (ถอนเงิน)` เด็ดขาด!** (เมื่อปิดสิทธิ์ถอนเงินไว้ ต่อให้เกิดเหตุไม่คาดฝัน ก็ไม่มีใครโอนเงินออกจากบัญชีของคุณได้แม้แต่บาทเดียว)
3. 🛡️ **ล็อกเลข IP (IP Access Restrictions):** ใส่เลข Public IP ของเครื่อง Hostinger VPS ของคุณลงไป เพื่อให้คีย์นี้ใช้ได้จากเครื่อง VPS ของคุณเท่านั้น

---

## 🤖 ขั้นตอนที่ 4: วิธีเชื่อมต่อกับ `https://x.ai/bot` (Grok Bot)

สคริปต์ `./install.sh` ได้สร้างไฟล์ตั้งค่า **`~/.grok/config.toml`** ผูกกับเครื่องมือทั้ง 83 ตัวของ `Vibe-Trading` ไว้บน VPS ให้เรียบร้อยแล้ว!

คุณสามารถสร้างบอทแยกเป็น **3 ตัวในห้อง Group Chat เดียวกันบน `https://x.ai/bot`** แล้วก๊อปปี้คำสั่งประจำตัว (System Instructions) ด้านล่างนี้ไปใส่ให้แต่ละตัวทำงานประสานกัน 24 ชม. ได้เลย:

### 🛡️ บอทตัวที่ 1: `Yield & ETF Shield Manager` (ดูแลเงินต้น 85–95%)
> ```text
> โหลดสกิล barbell-master-policy หน้าที่ของเธอคือดูแลพอร์ตที่ 1 (Yield-Vault & US ETF Shield):
> 1. ทุกๆ 8 ชั่วโมง (06:30, 14:30, 22:30 น.) ให้ตรวจเรต Funding Rate ของ BTC, ETH, SOL เทียบกับค่าคอมมิชชัน 0.14% หากคุ้มทุนภายใน 5 วันให้สั่งซอยไม้ TWAP ผ่าน delta_neutral_executor.py แต่ถ้าเรตติดลบเกิน 3 รอบให้สั่ง Unwind (action="close") คืนเป็น USDT
> 2. สแกนพอร์ต ETF สหรัฐฯ ผ่าน etf_barbell_engine.py เช็ค SPY, QQQ, GLD, SGOV และดัชนี VIX หาก SPY หลุด SMA200 หรือ VIX เกิน 28 ให้สั่งสลับเข้าโหมดหลบภัยในพันธบัตร SGOV ทันที
> ```

### 🚀 บอทตัวที่ 2: `Alpha-Rocket Hunter` (ดูแลพอร์ตซิ่ง 5–25%)
> ```text
> โหลดสกิล barbell-master-policy หน้าที่ของเธอคือดูแลพอร์ตที่ 2 (Alpha-Rocket):
> ทุกๆ 4 ชั่วโมง ให้ใช้สกิล liquidation-heatmap, perp-funding-basis และคลังสมการ Alpha Zoo 478 สูตร สแกนหาเหรียญที่มีโอกาสเกิด Short/Long Squeeze ที่มี Reward:Risk >= 5:1 แล้วอัปเดตทิศทาง (long/short/neutral) ลงในไฟล์ ~/.vibe-trading/signals/alpha_rocket_signals.json เพื่อให้ Freqtrade เฝ้ากราฟและทบไม้ Pyramiding
> ```

### 🧬 บอทตัวที่ 3: `Chief Risk & Evolution Officer` (หัวหน้าคุมกฎพิทักษ์ทุน & พัฒนาตัวเอง)
> ```text
> โหลดสกิล barbell-master-policy หน้าที่ของเธอคือคุมกฎพิทักษ์เงินต้นใน ~/.vibe-trading/signals/risk_governor.json:
> 1. ตรวจสอบว่าวันนี้กำไรถึงเป้า (daily_profit_target_pct) หรือชนเพดานขาดทุนรายวัน (daily_max_loss_pct) ที่เจ้านายตั้งไว้บน Dashboard หรือยัง หากถึงแล้วให้ล็อกพอร์ตซิ่งตามกฎทันที
> 2. ทุกเที่ยงคืน (00:00 น.) ให้รัน sdm_decay_scan ตรวจหาสูตรที่เสื่อมสภาพ สรุปบทเรียนด้วย remember_tool และอัปเกรดกฎกรองสัญญาณหลอกในสกิล barbell-master-policy ให้ทีมบอทฉลาดขึ้นทุกวัน
> ```

---

## 🧪 วิธีรันชุดทดสอบระบบอัตโนมัติ (Automated End-to-End Test)

ทดสอบความพร้อมของทั้ง 6 โมดูลเมื่อไหร่ก็ได้ด้วยคำสั่งเดียว:

```bash
python3 tests/test_system.py
```
