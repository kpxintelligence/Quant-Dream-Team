# 🏆 Quant Dream Team — 24/7 Autonomous Barbell Trading Stack

ชุดติดตั้งระบบบริหารพอร์ตและเทรดอัตโนมัติแบบครบวงจร (**All-in-One 24/7 VPS Installer**) ที่ออกแบบมาเพื่อให้ทำงานร่วมกับ **Grokbot / Claude / AI Agent** ผ่านระบบ **MCP (Model Context Protocol)** โดย **ไม่ต้องเสียค่า LLM API เพิ่มซ้ำซ้อน (0 บาท)**

ผสานจุดแข็งของ 4 ระบบระดับโลกเข้าด้วยกันในชุดคำสั่งเดียว:
1. 🔬 **[Vibe-Trading](https://github.com/kpxintelligence/Vibe-Trading)** — ฝ่ายวิจัยตลาด 29 แหล่งข้อมูล, แกะรอยกระเป๋าวาฬ/กองทุน, เครื่องมือวิเคราะห์ 83 MCP Tools และคลังสมการ **Alpha Zoo 478 สูตร**
2. 🧬 **[OpenSpace](https://github.com/HKUDS/OpenSpace)** — เครื่องยนต์วิวัฒนาการสกิลอัตโนมัติ (Self-Evolving Skills) ช่วยให้บอททบทวนความผิดพลาดและอัปเกรดกฎการเทรดให้ฉลาดขึ้นทุกวัน
3. 🛡️ **Yield TWAP Executor (`executors/delta_neutral_executor.py`)** — มือปืนพอร์ตที่ 1 สำหรับกลยุทธ์ **เก็บค่าเช่าความเสี่ยงต่ำ (Delta-Neutral Funding Rate)** พร้อมระบบ **TWAP ซอยไม้ใหญ่** ป้องกันราคาในกระดานไหล (Slippage)
4. 🚀 **Freqtrade + `AlphaRocketPyramiding.py` (`strategies/AlphaRocketPyramiding.py`)** — มือปืนพอร์ตที่ 2 สำหรับกลยุทธ์ **ล่าแจ็กพอต 10x–30x** เฝ้ากราฟระดับวินาที ตัดขาดทุนไว (`-2%`), เลื่อน Stop Loss บังหน้าทุนอัตโนมัติ และมีระบบ **Pyramiding (เอาเฉพาะกำไรลอยตัวทบไม้เพิ่ม 3 ชั้นตามเทรนด์)**

---

## 💡 แนวคิดการจัดพอร์ตแบบ Barbell Strategy (ปลอดภัย + โตก้าวกระโดด)

แทนที่จะเอาเงินทั้งหมดไปเสี่ยงเดาทางกราฟ ระบบนี้แบ่งการทำงานเป็น **2 พอร์ต (แนะนำให้แยกเป็น 2 Sub-accounts ในโบรกเกอร์)**:

| พอร์ต | สัดส่วนทุนแนะนำ | กลยุทธ์หลัก | ความเสี่ยง | หน้าที่ของบอท |
| :--- | :---: | :--- | :---: | :--- |
| **1. 🛡️ Yield-Vault (พอร์ตเก็บค่าเช่า)** | **85% – 90%** | **Delta-Neutral Funding Rate** (ซื้อเหรียญจริง Spot + เปิด Short Futures 1x มูลค่าเท่ากัน) & **Covered Call** (เก็บค่ามัดจำหุ้นใหญ่) | **ต่ำมาก** (ล็อกราคาขึ้น-ลงหักล้างกันเป็นศูนย์) | สแกนเรต Funding Rate ทุก 8 ชม., คำนวณจุดคุ้มทุนค่าคอมมิชชัน (`0.14%`), และซอยไม้เปิด-ปิดแบบ TWAP |
| **2. 🚀 Alpha-Rocket (พอร์ตล่าแจ็กพอต)** | **10% – 15%** *(หรือใช้เฉพาะดอกผลจากพอร์ตแรก)* | **Liquidation Squeeze + Trend Pyramiding + Long Volatility Options** | **จำกัดชัดเจน** (ยอมแพ้แผลเล็ก 1–2% เพื่อล่ากำไร 5x–30x) | สแกนก้อน Liquidation หนาแน่นทุก 4 ชม., ส่งรายชื่อเหรียญเข้า Freqtrade เพื่อเฝ้ากราฟและทบไม้ขาขึ้นด้วยกำไรลอยตัว |

---

## ⚡ วิธีติดตั้งลง VPS (Ubuntu 22.04 / 24.04 เช่น Hostinger VPS)

ไม่ต้องกดติดตั้งแยกทีละตัว แค่เปิด Terminal ของ VPS แล้วรัน **3 คำสั่งนี้จบครบทั้งระบบ**:

```bash
git clone https://github.com/kpxintelligence/Quant-Dream-Team.git
cd Quant-Dream-Team
chmod +x install.sh setup-keys.sh && ./install.sh
```

> **หมายเหตุ:** สคริปต์ `install.sh` จะดึงโค้ดของ `Vibe-Trading`, `OpenSpace`, และติดตั้ง `Freqtrade` พร้อมสร้างไฟล์ตั้งค่า MCP ให้อัตโนมัติทั้งหมด ใช้เวลาติดตั้งครั้งแรกประมาณ 3–5 นาที

---

## 🔐 วิธีใส่ API Key โบรกเกอร์แบบปลอดภัย 100% (สำหรับคนทำไม่ค่อยเป็น)

เพื่อความปลอดภัยสูงสุด **ห้ามพิมพ์ API Key ลงในช่องแชทคุยกับ AI เด็ดขาด** ให้ทำตาม 2 ขั้นตอนนี้:

### ขั้นที่ 1: กฎเหล็กตอนสร้าง API Key ในเว็บ Binance หรือ OKX
1. ✅ **ติ๊กถูกเฉพาะ:** `Enable Reading (อ่านพอร์ต)` และ `Enable Spot & Futures Trading (ส่งคำสั่งซื้อขาย)`
2. ❌ **ห้ามติ๊กเด็ดขาด:** ช่อง **`Enable Withdrawals (อนุญาตให้ถอนเงิน)`** ต้องปล่อยว่างไว้เสมอ! *(เมื่อไม่เปิดสิทธิ์ถอนเงิน ต่อให้คีย์หลุดก็ไม่มีใครโอนเงินออกจากพอร์ตคุณได้แม้แต่บาทเดียว)*
3. 🛡️ **ล็อกเลข IP (IP Access Restrictions):** เลือกจำกัดเฉพาะเลข IP ของเครื่อง VPS ของคุณเท่านั้น

### ขั้นที่ 2: รันโปรแกรมตู้เซฟรับรหัส (`setup-keys.sh`)
ในหน้าจอดำ (Terminal) ของ VPS ให้รันคำสั่ง:

```bash
./setup-keys.sh
```

* โปรแกรมจะถามทีละข้อเป็นภาษาไทย
* เวลาคุณคลิกขวาวาง API Key และ Secret Key **หน้าจอจะซ่อนตัวอักษรให้อัตโนมัติ** (ไม่โชว์บนหน้าจอ และไม่ค้างในประวัติคำสั่ง)
* คีย์จะถูกเก็บไว้ในตู้เซฟ `~/.vibe-trading/.broker_secrets.env` ที่ล็อกกุญแจสิทธิ์ `chmod 600`
* แนะนำให้เลือกโหมด **`1` (Dry-Run / โหมดจำลองไม่เสียเงินจริง)** ในช่วงแรกเพื่อดูการทำงานของบอทก่อน

---

## 🤖 วิธีเชื่อมเข้ากับ Grokbot (หรือ Claude / Cursor / OpenClaw)

เมื่อรัน `./install.sh` เสร็จ ระบบจะแสดง JSON สำหรับตั้งค่า MCP บนหน้าจอ (หรือเปิดดูได้จากไฟล์ `~/.vibe-trading/grokbot_mcp_config.json`):

```json
{
  "mcpServers": {
    "vibe-trading": {
      "command": "/root/Vibe-Trading/.venv/bin/vibe-trading-mcp",
      "args": ["--enable-shell-tools"],
      "env": {
        "VIBE_TRADING_ENABLE_SHELL_TOOLS": "1",
        "VIBE_TRADING_DATA_CACHE": "1",
        "VT_MEMORY": "full",
        "VT_MEMORY_CONSOLIDATION": "1",
        "VT_MEMORY_GC": "1",
        "VT_MEMORY_DECAY": "1"
      }
    }
  }
}
```
*(หากไม่ได้ล็อกอินเป็น `root` ให้ใช้ Path ที่สคริปต์แสดงตอนติดตั้งเสร็จ)*

นำ JSON ก้อนนี้ไปใส่ในหน้าตั้งค่า **MCP Servers** ของ Grokbot ของคุณ จากนั้น Grokbot จะมองเห็นเครื่องมือทั้งหมดของ Vibe-Trading และสกิล `barbell-master-policy` ทันที!

---

## 💬 ตัวอย่างคำสั่ง (Prompt) สำหรับสั่ง Grokbot ให้ทำงานแทนเรา 24/7

เมื่อเชื่อม MCP เสร็จแล้ว ก๊อปปี้ข้อความนี้ส่งให้ **Grokbot** ในแชทได้เลย:

### 1. สั่งทดสอบระบบครั้งแรก (โหมดจำลองปลอดภัย)
> ```text
> โหลดสกิล barbell-master-policy แล้วช่วยทำงาน 2 อย่างนี้ให้ฉัน:
> 1. พอร์ตเก็บค่าเช่า (Yield-Vault): ใช้สกิล perp-funding-basis ตรวจเรต Funding Rate ล่าสุดของ BTC-USDT, ETH-USDT, SOL-USDT เทียบกับต้นทุนค่าคอมมิชชัน 0.14% แล้วทดลองรัน delta_neutral_executor.py ในโหมด Dry-Run ให้ดู
> 2. พอร์ตล่าแจ็กพอต (Alpha-Rocket): สแกนหาสัญญาณ Liquidation Squeeze และทดสอบ Alpha Zoo เพื่ออัปเดตทิศทางลงในไฟล์ ~/.vibe-trading/signals/alpha_rocket_signals.json
> ```

### 2. สั่งให้ตั้งตารางเวลาทำงานและพัฒนาตัวเองอัตโนมัติ 24/7
> ```text
> ช่วยตั้งตารางเวลาทำงานอัตโนมัติ (Schedule / Cron) ของตัวเธอเองเป็น 3 กะต่อวันตามกฎใน barbell-master-policy:
> - กะที่ 1 (ทุก 8 ชั่วโมง ก่อนตัดรอบ Funding Rate เวลา 06:30, 14:30, 22:30 น.): เช็คเรต Funding Rate และบริหารพอร์ต Yield-Vault
> - กะที่ 2 (ทุก 4 ชั่วโมง): สแกนหาโอกาสเกิด Liquidation Squeeze / Breakout ที่ Reward:Risk > 5:1 แล้วอัปเดตสัญญาณให้ Freqtrade
> - กะที่ 3 (ทุกเที่ยงคืน 00:00 น.): ทบทวนผลการเทรดของทั้ง 2 พอร์ต รัน sdm_decay_scan เช็คกลยุทธ์เสื่อมสภาพ บันทึกบทเรียนด้วย remember_tool และอัปเกรดกฎในสกิล barbell-master-policy ให้เก่งขึ้นทุกวัน
> ```

---

## 📁 โครงสร้างไฟล์ในโปรเจกต์นี้

```text
Quant-Dream-Team/
├── install.sh                                 # สคริปต์ติดตั้งครบวงจรในคำสั่งเดียว (Vibe-Trading + OpenSpace + Freqtrade + Yield Executor)
├── setup-keys.sh                              # ตู้เซฟรับ API Key โบรกเกอร์แบบซ่อนรหัสหน้าจอ (chmod 600)
├── executors/
│   └── delta_neutral_executor.py              # โค้ดมือปืนพอร์ตที่ 1: ซอยไม้ TWAP ซื้อ Spot + Short Perp 1x
├── strategies/
│   └── AlphaRocketPyramiding.py               # โค้ดมือปืนพอร์ตที่ 2: กลยุทธ์ Freqtrade เฝ้ากราฟ + Trailing Stop + Pyramiding 3 ชั้น
├── skills/
│   └── barbell-master-policy/
│       └── SKILL.md                           # คัมภีร์สกิลและกฎการพัฒนาตัวเองสำหรับฝังเข้าสมอง Grokbot
├── .gitignore                                 # บล็อกการอัปโหลดไฟล์ .env และความลับทุกชนิดขึ้น GitHub
└── README.md                                  # คู่มือการใช้งานฉบับสมบูรณ์
```

---

## ⚠️ คำเตือนความเสี่ยง (Disclaimer)

ซอฟต์แวร์และชุดสคริปต์นี้สร้างขึ้นเพื่อการศึกษา วิจัยเชิงปริมาณ (Quantitative Research) และอำนวยความสะดวกในการจัดการระบบอัตโนมัติเท่านั้น ไม่ใช่คำแนะนำในการลงทุน ผู้ใช้งานควรทดสอบในโหมดจำลอง (`Dry-Run / Paper Trade`) จนเข้าใจกลไกการทำงานอย่างถ่องแท้ก่อนใช้งานจริง และแยกบัญชี (Sub-accounts) เพื่อจำกัดความเสี่ยงเสมอ
