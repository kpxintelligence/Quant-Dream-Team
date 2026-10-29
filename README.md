# 🏆 Quant Dream Team — 24/7 Autonomous Barbell Trading Stack & Master Dashboard

ชุดติดตั้งระบบบริหารพอร์ตและเทรดอัตโนมัติแบบครบวงจร (**All-in-One 24/7 VPS Installer**) ทั้งฝั่ง **Crypto** และ **US ETF สหรัฐฯ / ทองคำ** มาพร้อม **หน้าเว็บ Master Command Center Dashboard (ภาษาไทย รองรับทั้งคอมและมือถือ)**, **เกราะความปลอดภัย Tailscale Zero-Trust 6 ชั้น**, และ **ระบบตั้งระดับความเสี่ยง + เป้ากำไรรายวัน + กฎพิทักษ์เงินต้นอัตโนมัติ** โดยเชื่อมต่อกับ **Grokbot / Claude / AI Agent** ผ่านระบบ **MCP** (**ไม่ต้องเสียค่า LLM API เพิ่มซ้ำซ้อน 0 บาท**)

---

## 🌟 6 ระบบหลักที่ติดตั้งและเชื่อมให้ในคำสั่งเดียว

1. 🌐 **Master Command Center Dashboard (`dashboard/server.py` — พอร์ต `8800`)**
   * **ศูนย์บัญชาการรวมทั้งระบบบนหน้าเว็บภาษาไทย** (เข้าดูและสั่งการจากมือถือ iPhone/Android หรือคอมเครื่องอื่นได้ทันที พร้อมระบบล็อกรหัสผ่าน `DASHBOARD_PIN` และระบบล็อกเมื่อใส่รหัสผิดเกิน 5 ครั้ง)
   * **🛡️ แผงตั้งค่าระดับความเสี่ยง 4 ระดับ & เป้ากำไรรายวัน (Capital Shield Governor):** ให้มนุษย์เลือกเกียร์ความเสี่ยง (`🐢 รักษาเงินต้น 100%`, `⚖️ สมดุล`, `🚀 ล่าแจ็กพอต`, `🎛️ กำหนดเอง`) ตั้ง `% กำไรที่ต้องการวันนี้` และ `% ลิมิตห้ามขาดทุนเกินวันนี้` ได้ตามต้องการ
   * **🔐 ตู้เซฟกรอก API Key โบรกเกอร์ (`chmod 600`):** รองรับ **Binance, OKX, Bybit, Bitget, Gate.io, KuCoin, Hyperliquid** และ **Alpaca Markets (ETF สหรัฐฯ)** พร้อมตั้งค่าแจ้งเตือนเด้งเข้ามือถือฟรีผ่านแอป **ntfy**
   * **🚨 ปุ่มหยุดฉุกเฉิน 1 คลิก (Global Kill Switch):** กดปุ๊บตัดการทำงานกลางคันทันทีแม้กำลังซอยไม้ TWAP อยู่
2. 🔬 **[Vibe-Trading](https://github.com/kpxintelligence/Vibe-Trading)** — ฝ่ายวิจัยตลาด 29 แหล่งข้อมูล, แกะรอยกระเป๋าวาฬ/กองทุน, เครื่องมือวิเคราะห์ 83 MCP Tools และคลังสมการ **Alpha Zoo 478 สูตร**
3. 🧬 **[OpenSpace](https://github.com/HKUDS/OpenSpace)** — เครื่องยนต์วิวัฒนาการสกิลอัตโนมัติ (Self-Evolving Skills) ช่วยให้บอททบทวนความผิดพลาดและอัปเกรดกฎการเทรดให้ฉลาดขึ้นทุกวัน
4. 🛡️ **Yield TWAP Executor (`executors/delta_neutral_executor.py`)** — มือปืนพอร์ตที่ 1 สำหรับกลยุทธ์ **เก็บค่าเช่าความเสี่ยงต่ำ (Delta-Neutral Funding Rate)** พร้อมระบบ **TWAP ซอยไม้ใหญ่ทั้งขาเปิด (`open`) และขาปิดรวบ (`close`)** และระบบ **Atomic Rollback** (หากขาที่ 2 พลาด จะขายคืนขาที่ 1 ทันที ไม่ปล่อยให้ถือขาเดียวค้างไว้เด็ดขาด!)
5. 🚀 **Freqtrade + `AlphaRocketPyramiding.py` (`strategies/AlphaRocketPyramiding.py`)** — มือปืนพอร์ตที่ 2 สำหรับกลยุทธ์ **ล่าแจ็กพอต** เฝ้ากราฟระดับวินาที, **ฝังคำสั่ง Stop Loss ไว้บนเซิร์ฟเวอร์กระดานเทรดโดยตรง (`stoploss_on_exchange = True` ต่อให้ VPS ไฟดับก็ไม่พอร์ตแตก)**, เลื่อน Stop Loss บังหน้าทุนอัตโนมัติ (`+0.25%` เหนือทุนเมื่อบวกแตะ `+1.2%`), และทบไม้ขาขึ้นด้วยกำไรลอยตัว (Pyramiding 3 ชั้น)
6. 🏛️ **US ETF Barbell & Capital Shield Engine (`executors/etf_barbell_engine.py`)** — บริหารพอร์ต ETF สหรัฐฯ และทองคำ (`SPY`, `QQQ`, `GLD`, `SGOV` พันธบัตรรัฐบาลสหรัฐฯ กินดอก ~5%/ปี, `IBIT`, และ ETF 3x `TQQQ`, `SOXL`) พร้อมคำนวณราคา **Strike ขาย Covered Call ที่ปลอดภัย (ห้ามต่ำกว่าทุน)** และสลับเข้าหลุมหลบภัย `SGOV` อัตโนมัติเมื่อตลาดหุ้นโลกเกิดวิกฤต (`VIX` พุ่ง หรือหลุด `SMA200`)

---

## ⚡ วิธีติดตั้งลง VPS + เปิดเกราะ Tailscale Zero-Trust (รันแค่ 4 คำสั่งจบ!)

เปิด Terminal ของ VPS (Ubuntu 22.04 / 24.04 เช่น Hostinger VPS) แล้วรันตามลำดับนี้:

```bash
git clone https://github.com/kpxintelligence/Quant-Dream-Team.git
cd Quant-Dream-Team
chmod +x install.sh harden-security.sh setup-keys.sh
./install.sh
```

### 🛡️ เปิดเกราะความปลอดภัยสูงสุดด้วย Tailscale (เข้าจากมือถือได้โดยไม่ต้องเปิดพอร์ตสาธารณะ)
หลังจากรัน `./install.sh` เสร็จ ให้รันคำสั่งนี้ต่อทันที:

```bash
./harden-security.sh
```
สคริปต์นี้จะติดตั้ง **Tailscale VPN + กำแพงไฟ UFW + Fail2Ban** และซ่อนหน้าเว็บ Dashboard ไว้หลังเลข IP ส่วนตัวของ Tailscale (`http://100.x.y.z:8800`) ทำให้คนนอกบนอินเทอร์เน็ตสแกนไม่เจอพอร์ตของคุณ 100% ส่วนคุณเปิดดูจากมือถือที่มีแอป Tailscale ได้จากทุกที่ทั่วโลก!

---

## 🤖 วิธีเชื่อมต่อเข้ากับ `https://x.ai/bot` (Grok Bot ของ xAI) แบบเต็มประสิทธิภาพ

เนื่องจาก **`https://x.ai/bot`** เป็นแพลตฟอร์ม Autonomous AI Agent ของ xAI ที่มีทั้ง **Persistent Cloud Computer (มี Browser + Terminal ในตัว)**, รองรับ **Local Computer Execution / MCP (`~/.grok/config.toml`)**, และสร้าง **Multi-Agent Group Chat (บอทหลายตัวคุยประสานงานกันเอง)** ได้ ระบบของเราจึงรองรับการเชื่อมต่อกับ `x.ai/bot` ได้ **2 รูปแบบพร้อมกัน**:

### รูปแบบที่ 1: เชื่อมผ่าน `~/.grok/config.toml` หรือ Execution on Local Computer (VPS)
สคริปต์ `./install.sh` ของเราได้สร้างไฟล์ **`~/.grok/config.toml`** รอไว้ให้บน VPS อัตโนมัติแล้ว:
```toml
[mcp_servers.vibe-trading]
command = "/root/Vibe-Trading/.venv/bin/vibe-trading-mcp"
args = ["--enable-shell-tools"]
env = { VIBE_TRADING_ENABLE_SHELL_TOOLS = "1", VIBE_TRADING_DATA_CACHE = "1", VT_MEMORY = "full", VT_MEMORY_CONSOLIDATION = "1", VT_MEMORY_GC = "1", VT_MEMORY_DECAY = "1" }
```
ทำให้ Grok Bot เรียกใช้เครื่องมือทั้ง 83 ตัวของ `Vibe-Trading` และสั่งรันสคริปต์ทั้ง 3 ระบบบน VPS ของคุณได้ทันทีโดยเสียค่า LLM API เพิ่ม **0 บาท**!

### รูปแบบที่ 2: จัดทีมบอท 3 ตัวใน Group Chat ของ `https://x.ai/bot` (Multi-Agent Dream Team)
จุดเด่นที่สุดของ `x.ai/bot` คือคุณสามารถสร้างบอทแยกหน้าที่กัน แล้วดึงเข้า **Group Chat เดียวกัน** ให้มันส่งต่องานกันเองอัตโนมัติ 24 ชม. พร้อมเปิดดูหน้าเว็บ **Master Dashboard (`http://เลขไอพี:8800`)** ของเราผ่าน Browser ของบอทได้เลย:
1. **Bot ตัวที่ 1 — `🛡️ Yield & ETF Shield Manager`:**
   * หน้าที่: ทุกๆ 8 ชั่วโมง เช็คเรต Funding Rate และเช็คสภาวะตลาด ETF สหรัฐฯ (`SPY`, `GLD`, `SGOV`, `^VIX`) แล้วสั่งซอยไม้ TWAP ผ่าน `delta_neutral_executor.py` หรือ `etf_barbell_engine.py`
2. **Bot ตัวที่ 2 — `🚀 Alpha-Rocket Hunter`:**
   * หน้าที่: ทุกๆ 4 ชั่วโมง ใช้สกิล `liquidation-heatmap` และ `Alpha Zoo 478 สูตร` สแกนหาเหรียญที่กำลังจะเกิด Short/Long Squeeze แล้วเขียนทิศทางลงไฟล์ `~/.vibe-trading/signals/alpha_rocket_signals.json` ให้ Freqtrade เฝ้ากราฟระดับวินาที
3. **Bot ตัวที่ 3 — `🧬 Chief Risk & Evolution Officer`:**
   * หน้าที่: คอยคุมกฎพิทักษ์เงินต้น (`risk_governor.json`) ตรวจว่าถึงเป้ากำไรรายวันหรือยัง และทุกเที่ยงคืนสั่งรัน `sdm_decay_scan` เพื่ออัปเกรดกฎใน `SKILL.md` ให้ทีมบอทเก่งขึ้นทุกวัน!

---

## 🧪 วิธีรันชุดทดสอบระบบอัตโนมัติ (Automated End-to-End Test)

คุณสามารถรันสคริปต์ทดสอบทั้ง 6 โมดูล (PIN Lock, Dashboard API, Risk Governor, Kill Switch, TWAP Risk Cap, และ Live ETF Scanner) ด้วยคำสั่งเดียว:

```bash
python3 tests/test_system.py
```

---

## 📁 โครงสร้างไฟล์ในโปรเจกต์นี้

```text
Quant-Dream-Team/
├── install.sh                                 # สคริปต์ติดตั้งครบวงจรในคำสั่งเดียว (Dashboard + Vibe-Trading + OpenSpace + Freqtrade + Yield & ETF Executors)
├── harden-security.sh                         # สคริปต์เสริมเกราะความปลอดภัย 6 ชั้น (Tailscale Zero-Trust + UFW Firewall + Fail2Ban)
├── setup-keys.sh                              # ตู้เซฟรับ API Key โบรกเกอร์ผ่าน Terminal (chmod 600)
├── dashboard/
│   └── server.py                              # หน้าเว็บศูนย์บัญชาการรวมทั้งระบบ (Master Command Center พอร์ต 8800 รองรับมือถือ + PIN Lock)
├── executors/
│   ├── delta_neutral_executor.py              # โค้ดมือปืนพอร์ตที่ 1: ซอยไม้ TWAP Open/Close + Atomic Rollback ป้องกันขาหลุด
│   └── etf_barbell_engine.py                  # โค้ดบริหารพอร์ต ETF สหรัฐฯ & ทองคำ (SPY, QQQ, GLD, SGOV, TQQQ, SOXL + Covered Call + Alpaca API)
├── strategies/
│   └── AlphaRocketPyramiding.py               # โค้ดมือปืนพอร์ตที่ 2: Freqtrade Pyramiding + Exchange Stop-Loss + Auto-Breakeven + Daily Target Lock
├── skills/
│   └── barbell-master-policy/
│       └── SKILL.md                           # คัมภีร์สกิลและกฎพิทักษ์เงินต้นสำหรับฝังเข้าสมอง Grokbot
├── tests/
│   └── test_system.py                         # ชุดทดสอบระบบอัตโนมัติครบทั้ง 6 โมดูล (E2E Verification Suite)
├── .gitignore                                 # บล็อกการอัปโหลดไฟล์ .env และความลับทุกชนิดขึ้น GitHub เด็ดขาด
└── README.md                                  # คู่มือการใช้งานฉบับสมบูรณ์ (ภาษาไทย)
```
