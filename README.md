# Quant Dream Team

คู่มือติดตั้งและหลักการทำงานของระบบบอท Crypto / US ETF ภาษาไทย อธิบายตามโค้ดใน repository รวมถึงสิ่งที่ทำงานอัตโนมัติ สิ่งที่ต้องสั่งเอง และส่วนที่ยังเป็นแนวทางสำหรับ AI ภายนอก

Quant Dream Team ใช้แนวคิด **Barbell**: แยกการเก็บ Funding / วิเคราะห์ ETF ออกจากการเทรดตามแนวโน้ม แล้วใช้ dashboard และไฟล์นโยบายร่วมกันควบคุมระบบ สัดส่วนเริ่มต้น 85/15 เป็นนโยบายที่ตั้งไว้ ไม่ใช่การแบ่งเงินระหว่างบัญชีให้อัตโนมัติ

> **สถานะปัจจุบัน:** เหมาะสำหรับศึกษา ทดลองหน้าเว็บ และทดสอบ Dry-run / Paper พบข้อผิดพลาดใน execution, HALT, daily P&L และ ETF rebalance ที่ยังต้องแก้ก่อนใช้เงินจริง ดู [ข้อจำกัดและงานที่ต้องแก้](#known-limitations) คำอธิบายนี้ไม่ได้รับประกันผลตอบแทนหรือการรักษาเงินต้น และการติดตั้งสำเร็จไม่ได้ยืนยันว่าเชื่อมต่อ broker หรือจับคู่คำสั่งสำเร็จ

![หน้า dashboard — ข้อมูลพอร์ตตัวอย่าง](docs/images/dashboard-desktop.png)

## สารบัญ

1. [ภาพรวมและองค์ประกอบ](#architecture)
2. [เตรียมเครื่องและเข้าถึง private repository](#requirements)
3. [ทดลองบนเครื่อง: Preview และ Dashboard backend](#local-install)
4. [ติดตั้งชุดเต็มบน Linux VPS](#vps-install)
5. [API keys และความหมายของแต่ละโหมด](#credentials-and-modes)
6. [Core: บอทแต่ละตัวทำงานอย่างไร](#bot-core)
7. [Risk Governor และ HALT](#risk-governor)
8. [AI / MCP / Policy เชื่อมกันอย่างไร](#ai-integration)
9. [ไฟล์ข้อมูลและ API](#data-and-api)
10. [ดูแลระบบ อัปเดต สำรองข้อมูล และแก้ปัญหา](#operations)
11. [การทดสอบ](#testing)
12. [ข้อจำกัดและงานที่ต้องแก้](#known-limitations)

<a id="architecture"></a>
## 1. ภาพรวมและองค์ประกอบ

ระบบมี frontend แบบ HTML/CSS/JavaScript, backend แบบ FastAPI, executor Python ที่คุยกับ exchange ผ่าน CCXT และกลยุทธ์ที่ให้ Freqtrade เป็นผู้รัน ไม่มี frontend build step หรือ Node.js runtime ที่จำเป็นสำหรับเปิด dashboard

```mermaid
flowchart TD
    User[ผู้ใช้ผ่าน browser] --> UI[Dashboard]
    UI --> API[FastAPI / PIN authentication]
    AI[AI client ภายนอก] --> MCP[Vibe-Trading MCP]
    MCP --> Files[Signals / Risk policy / Skill files]
    API --> Files
    API --> TWAP[Yield TWAP executor]
    API --> Cross[Cross-exchange executor]
    API --> ETF[ETF analysis / Alpaca orders]
    Files --> FT[Freqtrade + AlphaRocketPyramiding]
    Files --> Guard[Yield Auto-Guard]
    Guard --> TWAP
    TWAP --> Crypto[Crypto exchange ผ่าน CCXT]
    Cross --> Crypto
    FT --> Crypto
    ETF --> Alpaca[Alpaca Paper หรือ Live]
    ETF --> Yahoo[Yahoo Finance market data]
    TWAP --> Logs[Logs / Freqtrade SQLite]
    Cross --> Logs
    FT --> Logs
    Logs --> API
```

| องค์ประกอบ | หน้าที่จริง | เริ่มทำงานเมื่อใด |
| --- | --- | --- |
| [Dashboard](dashboard/server.py) | แสดงข้อมูล ตั้งค่า และเรียก execution API | เปิดด้วย Python หรือ systemd service |
| [Yield TWAP](executors/delta_neutral_executor.py) | ซื้อ Spot + Short Perp หรือสั่งปิดสองขาแบบแบ่งไม้ | ผู้ใช้/AI เรียก หรือ Auto-Guard สั่งปิด |
| [Yield Auto-Guard](executors/yield_auto_guard_daemon.py) | ตรวจ Funding, นับรอบติดลบ และสั่ง unwind ตามเกณฑ์ | service วนรอบเอง หรือเรียกตรวจหนึ่งรอบ |
| [Cross-exchange arbitrage](executors/cross_exchange_arb_executor.py) | Long Perp กระดานหนึ่ง + Short Perp อีกกระดาน | สั่งผ่าน API/ฟังก์ชัน ไม่มี daemon เปิดออเดอร์เอง |
| [Alpha Rocket](strategies/AlphaRocketPyramiding.py) | กลยุทธ์ breakout, bias filter, stop loss และเพิ่มไม้เมื่อมีกำไร | Freqtrade service |
| [ETF Barbell](executors/etf_barbell_engine.py) | วิเคราะห์ ETF/VIX และสร้างแผนซื้อผ่าน Alpaca | ผู้ใช้/AI เรียก ไม่มี service ตั้งเวลา rebalance |
| Risk Governor | ค่าควบคุมความเสี่ยงที่ strategy อ่านจาก JSON | ตรวจใน callbacks ของ Alpha Rocket |
| Vibe-Trading | เครื่องมือวิจัย/ข้อมูลและ MCP จากอีก repository | AI client ต้องเรียก MCP server |
| OpenSpace | เครื่องมือเสริมสำหรับ skill evolution | installer พยายามติดตั้ง แต่ไม่มี evolution loop ที่รันให้ใน repo นี้ |
| Hummingbot / deploy | source code สำหรับต่อยอดภายนอก | installer clone ไว้ แต่ไม่ได้เปิด Hummingbot/Gateway service |

**ตัวที่ installer เปิดเป็น service มี 3 ตัว:** Dashboard, Freqtrade และ Yield Auto-Guard การมี source code ของ Hummingbot หรือ config MCP ไม่ได้หมายความว่า AI agent, Gateway หรือบอท Hummingbot ทำงานอยู่แล้ว

<a id="requirements"></a>
## 2. เตรียมเครื่องและเข้าถึง private repository

### เครื่องสำหรับทดลอง

- Python 3.11 ขึ้นไป, Git และ browser รุ่นปัจจุบัน
- Preview ใช้ Python standard library; Dashboard backend ใช้ dependencies ใน [dashboard/requirements.txt](dashboard/requirements.txt)
- กราฟ TradingView ต้องใช้อินเทอร์เน็ตและโหลด script/iframe ภายนอก แม้ข้อมูลพอร์ตในหน้า Preview จะเป็นตัวอย่าง

### เครื่องสำหรับติดตั้งชุดเต็ม

ใช้ Linux ที่มี `systemd` และ `apt-get` เช่น Ubuntu 24.04 พร้อมบัญชีผู้ใช้ปกติที่ใช้ `sudo` ได้ installer ใช้ `python3` จาก PATH ตลอด จึงต้องตรวจเวอร์ชันก่อน โดย [Freqtrade ระบุ Python 3.11 ขึ้นไป](https://www.freqtrade.io/en/stable/installation/#requirements)

```bash
python3 --version
git --version
command -v systemctl
```

บน Ubuntu ที่ยังไม่มีเครื่องมือพื้นฐาน:

```bash
sudo apt-get update
sudo apt-get install -y git curl python3 python3-venv python3-pip python3-dev build-essential libssl-dev libffi-dev gh
```

Ubuntu รุ่นที่ `python3` ยังต่ำกว่า 3.11 ต้องจัดเตรียม Python ให้ตรง requirement ก่อน ไม่ควรถือว่าการมีคำสั่ง `python3` เพียงอย่างเดียวพอแล้ว

macOS ใช้ Preview และ backend ในเครื่องได้ แต่ installer ไม่สร้าง `launchd` service และ hardening script ออกแบบสำหรับ Linux; Windows ให้ใช้ Linux VM/WSL ที่รองรับบริการที่ต้องใช้ การติดตั้ง Freqtrade บน ARM64 มีเงื่อนไขเพิ่มเติมตามคู่มือ upstream จึงไม่ถือว่า full stack ผ่านการทดสอบทุกแพลตฟอร์มแล้ว

### Clone private repository

บัญชี GitHub ต้องได้รับสิทธิ์ใน `kpxintelligence/Quant-Dream-Team` ก่อน Clone ผ่าน HTTPS โดยให้ GitHub CLI จัดการ credential:

```bash
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git
git clone https://github.com/kpxintelligence/Quant-Dream-Team.git
cd Quant-Dream-Team
```

หากตั้ง SSH key กับ GitHub ไว้แล้ว ใช้ `git clone git@github.com:kpxintelligence/Quant-Dream-Team.git` แทน ไม่ใส่ access token ลงใน URL, README หรือ command history ดูวิธีล็อกอินจาก [GitHub CLI](https://cli.github.com/manual/gh_auth_login)

installer ยัง clone `kpxintelligence/Vibe-Trading` และ repository upstream อื่นด้วย ถ้า dependency เป็น private บัญชีบน VPS ต้องมีสิทธิ์เข้าถึง dependency นั้นแยกต่างหาก การล็อกอินใน browser บนคอมไม่ได้ทำให้ Git บน VPS ล็อกอินตาม

<a id="local-install"></a>
## 3. ทดลองบนเครื่อง: Preview และ Dashboard backend

### 3.1 Preview — ดูหน้าตาโดยไม่รัน trading backend

จากโฟลเดอร์ repository:

```bash
python3 dashboard/preview.py
```

เปิด [http://127.0.0.1:8800/?preview=1](http://127.0.0.1:8800/?preview=1) หากพอร์ตถูกใช้แล้ว:

```bash
DASHBOARD_PREVIEW_PORT=8801 python3 dashboard/preview.py
```

จากนั้นเปิด `http://127.0.0.1:8801/?preview=1`

Preview อ่าน `dashboard/static/demo.json`, ไม่ import trading backend, ปฏิเสธ `/api/` และคำขอแก้ไขข้อมูล ปุ่มบันทึก/ส่งคำสั่งถูกปิด ข้อมูลพอร์ตเป็นตัวอย่าง ส่วนกราฟราคาเป็น public widget ของ TradingView ไม่ใช่กราฟผลตอบแทนจากบัญชีผู้ใช้ กด `Ctrl+C` เพื่อหยุด server

### 3.2 Dashboard backend — อ่าน/เขียน state จริงของเครื่อง

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r dashboard/requirements.txt
DASHBOARD_HOST=127.0.0.1 .venv/bin/python dashboard/server.py
```

เปิด [http://127.0.0.1:8800/](http://127.0.0.1:8800/) ในอีก terminal เรียก protected endpoint ครั้งแรกเพื่อให้ระบบสร้าง PIN หากยังไม่มี แล้วอ่าน PIN ในเครื่อง:

```bash
curl -s -o /dev/null http://127.0.0.1:8800/api/overview
cat "$HOME/.vibe-trading/.dashboard_token"
```

การเรียกครั้งแรกโดยไม่มี PIN ได้ HTTP 401 เป็นพฤติกรรมปกติ ถ้ากำหนด `DASHBOARD_ACCESS_KEY` ใน environment ไว้ ระบบจะใช้ค่านั้นแทนไฟล์ PIN ไม่ต้องสร้างคีย์ broker เพื่อทดลอง UI

backend ใช้ `~/.vibe-trading` และโฟลเดอร์ runtime ใต้ home ของผู้ใช้จริง จึงต่างจาก Preview: ปุ่มแก้ไข config, HALT และ execution มีผลต่อระบบที่ติดตั้งอยู่ การรัน backend อย่างเดียวไม่ได้ติดตั้งหรือเริ่ม Freqtrade/Yield service; ปุ่ม TWAP ต้องพบ executor ที่ `~/yield-executor/delta_neutral_executor.py` ด้วย

<a id="vps-install"></a>
## 4. ติดตั้งชุดเต็มบน Linux VPS

### 4.1 ก่อนรัน installer

รันด้วยผู้ใช้ที่จะเป็นเจ้าของบอท เช่นผู้ใช้ปกติที่ใช้ sudo ได้ ไม่รัน `sudo bash install.sh` ทั้งไฟล์ เพราะตำแหน่งติดตั้งอิง `$HOME` และ service อิง `$USER`

สำหรับเครื่องที่เคยติดตั้ง: ตรวจ config และสำรองข้อมูลก่อน installer ไม่ใช่ตัวอัปเดตที่รักษาทุกค่าไว้เสมอ โดยจะคง Freqtrade config เดิมถ้ามีอยู่แล้ว แต่เขียนทับไฟล์ MCP, `.env`, strategy, executors, policy และ systemd units บางส่วน อีกทั้งเริ่มบริการใหม่ จึงอาจใช้โหมด Live เดิมหาก config เดิมตั้งไว้

### 4.2 รันติดตั้ง

```bash
bash install.sh
```

ลำดับที่สคริปต์ทำ:

1. ติดตั้งแพ็กเกจพื้นฐานผ่าน apt และสร้าง `~/.vibe-trading/signals`, `skills`, `memory`
2. Clone/pull Vibe-Trading ไป `~/Vibe-Trading`, สร้าง `.venv`, ติดตั้ง `[keyring]` และ FastAPI/Uvicorn/CCXT/Pydantic
3. เขียน `.env` ของ Vibe-Trading เปิด shell tools และกำหนด allowed write roots
4. Clone OpenSpace และพยายามติดตั้ง `openspace-ai`; ส่วนนี้อาจล้มเหลวแล้ว installer ทำต่อได้
5. คัดลอก executor ทั้ง 4 ตัวไป `~/yield-executor`
6. สร้าง `~/freqtrade-alpha/.venv`, ติดตั้ง Freqtrade/Pandas/NumPy/CCXT และคัดลอก strategy
7. หากไม่มี Freqtrade config จะสร้างแบบ `dry_run: true`, wallet จำลอง 1,000 USDT, stake 100 USDT, สูงสุด 3 trades, futures/isolated และ BTC/ETH/SOL
8. หากไม่มีไฟล์ Alpha signals จะสร้าง bias `long` เริ่มต้นสำหรับทั้ง 3 คู่ ค่านี้เป็นค่า seed ของ installer ไม่ใช่ผลวิเคราะห์จาก AI
9. คัดลอก policy/security-audit skill และ Dashboard HTML/CSS/JS ไป runtime directory; สร้าง PIN ถ้ายังไม่มี
10. สร้างและเริ่ม systemd services ทั้ง 3 ตัว; clone Hummingbot และ hummingbot/deploy เพื่อเตรียมต่อยอด
11. เขียน MCP config ที่ `~/.grok/config.toml` และ `~/.vibe-trading/grokbot_mcp_config.json`

Freqtrade กับ Guard เริ่มทำงานหลังติดตั้งใหม่ โดย Freqtrade เริ่มจาก Paper/Dry-run และ Guard ใช้ค่า `dry_run` ใน Yield config หรือ default `true` เมื่อไม่มีไฟล์ **ไม่มี global switch ตัวเดียวที่เปลี่ยนทุก engine เป็น Paper/Live พร้อมกัน**

### 4.3 ตรวจ service หลังติดตั้ง

```bash
systemctl is-active quant-dream-dashboard quant-dream-freqtrade quant-dream-yield-guard
sudo systemctl status quant-dream-dashboard --no-pager
sudo systemctl status quant-dream-freqtrade --no-pager
sudo systemctl status quant-dream-yield-guard --no-pager
sudo journalctl -u quant-dream-freqtrade -n 80 --no-pager
```

ทั้ง 3 ตัวควรเป็น `active` และ log ไม่มีการวน restart จาก config/dependency error installer ติดตั้ง dependencies แบบไม่ pin version และบางคำสั่งอนุญาตให้ล้มเหลวแล้วทำต่อ จึงต้องตรวจผลจริง ไม่ใช้ข้อความท้าย installer เป็นหลักฐานว่าทุกส่วนพร้อม

Dashboard default bind `127.0.0.1:8800` แม้ข้อความท้าย installer จะแสดง Public IP ก็ไม่ได้เปิดผ่าน Public IP อัตโนมัติ ตรวจจาก `sudo ss -ltnp | grep ':8800'` ได้

### 4.4 เปิดผ่าน Tailscale จากมือถือหรือคอมอื่น

```bash
bash harden-security.sh
```

สคริปต์จะติดตั้ง/เชื่อม Tailscale, อ่าน IPv4 ของ tailnet, ติดตั้ง UFW/Fail2Ban บน apt-based Linux และเขียน Dashboard service ใหม่ให้ bind กับ Tailscale IP

กฎ UFW ที่เพิ่มคือ default deny incoming, allow outgoing, จำกัดความถี่ SSH ที่พอร์ต 22, allow traffic ผ่าน `tailscale0` และ deny dashboard port บน interface อื่น หาก VPS ใช้ SSH พอร์ตอื่น ต้องเพิ่มกฎอนุญาตพอร์ตนั้นก่อนเปิด firewall และอย่าเพิ่งปิด session เดิมจนตรวจการเชื่อมต่อใหม่ได้

```bash
tailscale status
tailscale ip -4
sudo ufw status verbose
sudo systemctl status quant-dream-dashboard --no-pager
```

ติดตั้ง Tailscale บนอุปกรณ์ที่จะเข้าใช้งานและให้มีสิทธิ์เข้าถึง VPS ใน tailnet จากนั้นเปิด `http://<TAILSCALE_IPV4>:8800/` และกรอก PIN การเป็น Private repo ควบคุมการเข้าถึง source code; Tailscale/PIN ควบคุมการเข้าถึง dashboard ซึ่งเป็นคนละระบบกัน ดูรายละเอียดการติดตั้งเครือข่ายจาก [Tailscale Linux](https://tailscale.com/docs/install/linux)

<a id="credentials-and-modes"></a>
## 5. API keys และความหมายของแต่ละโหมด

### 5.1 ตั้งค่าผ่าน Dashboard

เมนู **การเชื่อมต่อ & กฎ** รับคีย์ Yield, Alpha, Alpaca และชื่อ topic ของ ntfy แล้วบันทึกที่ `~/.vibe-trading/.broker_secrets.env` ด้วย permission `0600` ค่า Alpha ที่เว้นว่างอาจใช้คีย์ Yield แทน backend ยังพยายาม sync ชื่อ exchange/key/secret ลง `~/freqtrade-alpha/user_data/config.json` หากไฟล์นี้มีอยู่

ช่องคีย์ที่เว้นว่างหมายถึงคงค่าเดิม ไม่ใช่ลบคีย์ การบันทึกคีย์ไม่เปลี่ยน `dry_run` ของ Freqtrade และไม่ยืนยันว่า broker ยอมรับคีย์นั้นแล้ว ให้ใช้คีย์ของ Paper account ในช่วงทดสอบ และจำกัดสิทธิ์คีย์เฉพาะที่จำเป็น ไม่ให้สิทธิ์ถอนเงิน

บางโมดูลอ่านไฟล์ secrets ตอน import และใช้ `os.environ.setdefault` จึงอาจคงคีย์เก่าใน process หลังบันทึกค่าใหม่ ต้อง restart process ที่เกี่ยวข้องในช่วงที่ไม่มีงาน execution ค้าง และตรวจ config ก่อน restart

### 5.2 ทางเลือก: terminal wizard

```bash
bash setup-keys.sh
```

เลือกโหมด `1` เพื่อเริ่ม Dry-run wizard รับคีย์ Crypto, เขียน secrets และ Yield config เท่านั้น ไม่ตั้ง Alpaca/ntfy และไม่ sync Freqtrade config แบบ endpoint ของ dashboard อีกทั้งเขียน secrets file ใหม่ทั้งไฟล์ หากเคยตั้ง Alpaca/ntfy ไว้ ค่านั้นอาจหาย จึงควรเลือกวิธีตั้งค่าหลักเพียงวิธีเดียว

### 5.3 ตัวแปรที่แต่ละระบบใช้

| ตัวแปร | ผู้ใช้ค่า / ความหมาย |
| --- | --- |
| `BROKER_EXCHANGE` | exchange ที่บันทึกใน secrets; Yield execution อ่าน exchange จาก target config เป็นหลัก |
| `YIELD_API_KEY`, `YIELD_API_SECRET` | Spot/Perp ของ Yield และฝั่ง Long ใน Cross-exchange |
| `ALPHA_API_KEY`, `ALPHA_API_SECRET` | ส่งต่อเข้า Freqtrade config ผ่าน dashboard; เป็นคีย์ฝั่ง Short ของ Cross-exchange ด้วย |
| `ALPACA_API_KEY`, `ALPACA_API_SECRET` | คีย์สำหรับส่งคำสั่ง ETF |
| `ALPACA_BASE_URL` | default `https://paper-api.alpaca.markets`; รองรับ live endpoint `https://api.alpaca.markets` ด้วย แต่ UI ไม่ได้มีตัวเลือก URL นี้ |
| `NTFY_TOPIC` | ปลายทางส่งแจ้งเตือน/รายงานที่ `ntfy.sh`; เว้นว่างจะไม่ส่ง |
| `DASHBOARD_HOST`, `DASHBOARD_PORT` | default `127.0.0.1` และ `8800` |
| `DASHBOARD_ACCESS_KEY` | override PIN จาก environment ของ dashboard process |
| `DASHBOARD_PREVIEW_PORT` | เปลี่ยนพอร์ตเฉพาะ Preview |
| `DASHBOARD_ALLOW_UNAUTH_TEST` | ช่องทางทดสอบเฉพาะเมื่อไม่มี token; ห้ามตั้งบนบริการที่ใช้งานจริง |

`ALPACA_BASE_URL` ไม่ได้ถูกเก็บโดยแบบฟอร์ม keys ปัจจุบัน และการบันทึกฟอร์มจะเขียน secrets ใหม่ จึงควรกำหนด URL นี้ใน environment ของ process ที่รัน ETF ให้ชัดเจน

### 5.4 Preview, Dry-run, Paper, Live ต่างกันอย่างไร

| โหมด | ส่ง order API หรือไม่ | ข้อมูล/ผลที่เห็น |
| --- | --- | --- |
| Dashboard Preview | ไม่ส่ง และไม่เรียก backend API | ข้อมูลพอร์ตสมมติ + กราฟราคาสาธารณะ |
| Yield/Cross `dry_run=true` | ไม่ส่งคำสั่งซื้อขาย แต่ยัง fetch ราคาได้ | แผนแบ่งไม้และ log จำลอง |
| Freqtrade `dry_run=true` | ใช้ระบบเทรดจำลองของ Freqtrade | ข้อมูลตลาดกับ wallet/order จำลอง |
| ETF `dry_run=true` | ไม่ส่งคำสั่ง Alpaca | วิเคราะห์ตลาดและคืนแผนสัดส่วน |
| ETF `dry_run=false` + Alpaca Paper endpoint | ส่ง order API จริงไปบัญชี Paper | คำสั่ง/ผลจำลองที่ broker Paper ดูแล |
| Live | ส่งคำสั่งไป broker/account จริงตาม engine config | มีผลต่อเงินและสถานะจริง |

หาก ETF ไม่มีคีย์ ระบบจะคืน `dry_run` แม้ request ระบุ `false`; ชื่อสถานะ `live_executed` ในโค้ด ETF ก็ไม่ได้พิสูจน์ว่าเป็นบัญชีเงินจริง เพราะใช้ Paper endpoint ได้ ต้องดูทั้ง flag, endpoint, account และ order status ประกอบกัน

รายการ exchange ใน allowlist (`binance`, `okx`, `bybit`, `bitget`, `gate`, `kucoin`, `hyperliquid`) เป็นเพียงชื่อที่โค้ดยอมรับ ไม่ใช่การรับรองว่ารองรับ auth, passphrase, contract size และชนิดตลาดครบทุกกระดาน

<a id="bot-core"></a>
## 6. Core: บอทแต่ละตัวทำงานอย่างไร

### 6.1 Yield Vault — Spot + Perpetual TWAP

ไฟล์: [executors/delta_neutral_executor.py](executors/delta_neutral_executor.py) ฟังก์ชันหลัก `execute_twap_delta_neutral(...)`

**แนวคิด:** ถือ Spot ฝั่งซื้อและ Perpetual ฝั่ง Short ของสินทรัพย์เดียวกัน เพื่อให้ความไวต่อราคาของสองขาหักล้างกันโดยประมาณ และรับ/จ่าย Funding ของ Perp ผลสุทธิยังขึ้นกับส่วนต่างราคา ค่าธรรมเนียม slippage การจับคู่จริง และ margin ของแต่ละขา

**Input:** `exchange`, `action`, `symbol_spot`, `symbol_perp`, `total_notional_usdt`, `twap_slices`, `interval_sec`, `dry_run` จาก `yield_vault_target.json` หรือ arguments ของฟังก์ชัน

ลำดับทำงาน:

1. ตรวจ action, allowlist ของ exchange และวงเงินมากกว่า 0 ไม่เกิน `max_notional_cap_usdt` ซึ่ง default 5,000 USDT ต่อการเรียก
2. ถ้า HALT ทำงาน จะบล็อกการเปิดเงินจริง แต่ยังอนุญาตเส้นทางปิดสถานะ
3. สร้าง CCXT client สองตัวด้วยคีย์ Yield: ตัวหนึ่ง Spot อีกตัวเลือก `defaultType: swap`
4. จำกัดจำนวนไม้ 1–50 และช่วงพัก 0–300 วินาทีใน executor; API รับช่วงพัก 1–300 วินาที
5. แบ่ง `slice_usdt = total_notional_usdt / slices` แล้วอ่านราคา Spot ทุกไม้ คำนวณ `qty = round(slice_usdt / price, 6)`
6. Dry-run บันทึกแผนเท่านั้น; Live พยายามตั้ง leverage ของ Perp เป็น 1 แล้วส่งคำสั่งตามตาราง
7. ถ้าขาแรกส่งสำเร็จและขาที่สองเกิด exception จะพยายามส่งคำสั่งกลับทิศของ Spot แล้วหยุดไม้ถัดไป
8. บันทึก JSONL และอาจส่ง ntfy จากนั้นพักก่อนทำไม้ต่อไป

| action | ขาที่ 1 | ขาที่ 2 |
| --- | --- | --- |
| `open` | Market Buy Spot | Market Sell Perp |
| `close` | Market Sell Spot | Market Buy Perp พร้อม `reduceOnly` |

ตัวอย่างการแบ่งงาน: งบ 1,000 USDT, 5 slices ทำให้แต่ละขาของแต่ละ slice ใช้ notional ประมาณ 200 USDT ค่านี้ไม่ใช่งบเงินสดรวมที่รับประกันว่าครอบคลุมทั้ง Spot, futures margin และ fees

การรันไฟล์ตรง ๆ จะอ่าน target file และสร้างไฟล์ตัวอย่าง Dry-run หากไม่มีไฟล์ แต่หากมี config เดิมจะใช้ค่านั้นทันที จึงไม่มี `--dry-run` ที่เพิ่มท้ายคำสั่งเพื่อ override ได้

```bash
"$HOME/Vibe-Trading/.venv/bin/python" "$HOME/yield-executor/delta_neutral_executor.py"
```

**Output:** `~/.vibe-trading/signals/yield_execution_log.jsonl` เช่น `DRY_RUN_OPEN_SLICE`, `LIVE_OPEN_FILLED`, `BLOCKED_BY_RISK_CAP` ปัจจุบันคำว่า `FILLED` อาศัยการส่ง order ได้ ไม่ได้ยืนยัน filled quantity ของ broker ครบ และ `close` ยังใช้ budget/ราคาปัจจุบันแทนจำนวนที่ถือจริง นี่คือข้อบกพร่องที่ต้องแก้ ไม่ใช่คุณสมบัติการปิดพอร์ตที่เชื่อถือได้แล้ว

### 6.2 Yield Auto-Guard — เฝ้า Funding และสั่ง unwind

ไฟล์: [executors/yield_auto_guard_daemon.py](executors/yield_auto_guard_daemon.py) ฟังก์ชันหลัก `run_guard_cycle(...)`

service ทำงานหนึ่งรอบแล้วพัก **900 วินาที** ดังนั้นช่วงห่างจริงคือเวลาประมวลผลบวก 15 นาที ลำดับในหนึ่งรอบ:

1. อ่าน `yield_guard_state.json` เพื่อดึงจำนวนรอบ Funding ติดลบ และ flag `auto_unwind_enabled`
2. อ่านคู่เทรด/exchange/budget/mode จาก `yield_vault_target.json` ถ้าไม่มีใช้ค่าเริ่มต้น BTC/Binance/1,000 USDT/Dry-run
3. ดึง Funding ของคู่ active จาก exchange แล้วแปลง ratio เป็นเปอร์เซ็นต์
4. หาก Funding ติดลบ เพิ่ม `negative_funding_streak`; ถ้าไม่ติดลบรีเซ็ตเป็น 0
5. หาก auto-unwind เปิดอยู่ และติดลบ **ตั้งแต่ 3 รอบตรวจ** หรือ rate **≤ -0.025%** จะเรียก Yield executor ด้วย `action="close"` โดยใช้ `dry_run` จาก target config
6. สแกน Funding ข้าม exchange และคืนรายการ DeFi แล้วเขียน state ล่าสุด

**3 รอบหมายถึงรอบตรวจ ไม่ใช่ 3 รอบจ่าย Funding หรือ 24 ชั่วโมง** ถ้าเรียกตรวจเองถี่ ๆ ก็เพิ่มตัวนับได้เร็วขึ้น และค่าที่นับอาจเป็น Funding quote เดิมซ้ำกัน โค้ดไม่ได้เช็ค timestamp ว่าเป็น funding settlement คนละครั้ง

`--once` ทำเพียงหนึ่งรอบแล้วจบ แต่รอบนั้นยังสามารถสั่งปิดพอร์ตได้ตาม config จึงไม่ใช่โหมดอ่านอย่างเดียว:

```bash
"$HOME/Vibe-Trading/.venv/bin/python" "$HOME/yield-executor/yield_auto_guard_daemon.py" --once
```

**Output:** `yield_guard_state.json` มี active pair, exchange, funding rate, negative streak, guard status, cross-exchange candidates และ DeFi list ปัจจุบัน `daemon_running: true` เป็นค่าที่ฟังก์ชันเขียน ไม่ใช่การตรวจสุขภาพ process จริง

ข้อจำกัดสำคัญ: เมื่อ funding fetch ล้มเหลว โค้ดยังใช้ +0.01% และอาจรีเซ็ต streak; เมื่อ unwind จบไม่ได้ตรวจยอดคงเหลือหรือทำเครื่องหมาย position ว่าปิดแล้ว จึงต้องแก้ก่อนใช้ guard กับเงินจริง

### 6.3 Cross-exchange Funding Arbitrage — Long/Short คนละกระดาน

มีสองส่วนแยกกัน:

- **Scanner** อยู่ใน Auto-Guard: ดึง Funding ของ BTC/ETH/SOL จาก Binance, OKX และ Bybit เลือก rate ต่ำสุดเป็นฝั่ง Long และสูงสุดเป็นฝั่ง Short
- **Executor** อยู่ใน [cross_exchange_arb_executor.py](executors/cross_exchange_arb_executor.py): รับคู่กระดานและคำสั่งจากผู้ใช้/API แล้วส่ง order ไม่มีการเปิดตามทุกโอกาสที่ scanner พบโดยอัตโนมัติ

สูตรที่ scanner ใช้:

```text
spread_8h_pct = highest_rate_pct - lowest_rate_pct
annualized_spread_pct = spread_8h_pct × 3 × 365
```

นี่คือการ extrapolate rate ปัจจุบันโดยสมมติ 3 รอบต่อวัน ไม่ใช่ผลตอบแทนทบต้นหรือผลสุทธิหลังค่าใช้จ่าย ยังไม่ normalize funding interval ของแต่ละตลาดและไม่หักค่าธรรมเนียม/slippage

Executor ตรวจเพดานวงเงินและ HALT, แบ่งไม้ TWAP, คำนวณ qty จากราคาฝั่ง Short แล้วส่ง Long buy → Short sell สำหรับเปิด; สำหรับปิดใช้ Long sell และ Short buy แบบ reduce-only ถ้าขาที่สองเกิด error จะพยายามย้อนขาแรก

**การผูกคีย์ปัจจุบัน:** ฝั่ง Long ใช้ `YIELD_*`, ฝั่ง Short ใช้ `ALPHA_*` หรือ fallback ไป Yield ไม่ได้เลือกคีย์ตามชื่อ exchange อัตโนมัติ การตั้งคีย์ Freqtrade จึงเกี่ยวพันกับคีย์ฝั่ง Short ของโมดูลนี้ ต้องแก้การแยก credentials ก่อนใช้งานหลาย exchange จริง

**Output:** บันทึกลง Yield execution log เดียวกันและคืน status ให้ API ข้อจำกัดเรื่อง partial fill, timeout, contract size และจำนวนตอนปิดคล้าย Yield executor การส่งสอง order ต่อกันและ rollback ไม่ใช่ transaction แบบ atomic ที่ exchange รับประกัน

### 6.4 Alpha Rocket — กลยุทธ์ที่รันภายใน Freqtrade

ไฟล์: [strategies/AlphaRocketPyramiding.py](strategies/AlphaRocketPyramiding.py) คลาส `AlphaRocketPyramiding` ใช้ Freqtrade interface version 3, timeframe **15 นาที**, เปิดได้ทั้ง Long/Short และเปิด position adjustment

Freqtrade ดูแลการดึงแท่งราคา order lifecycle, wallet และ persistence ส่วน strategy นี้ส่งกฎเข้าออกผ่าน callbacks รอบ process ใน config เริ่มต้นตั้งไว้ 5 วินาที แต่ไม่ได้เปลี่ยน timeframe ของสัญญาณให้เป็น 5 วินาที

**A. อ่าน bias ภายนอก**

Strategy อ่าน `alpha_rocket_signals.json` โดย key ต้องเป็น symbol รูปแบบ futures เช่น `BTC/USDT:USDT` ตัวอย่างตั้งให้รอทั้งหมด:

```json
{
  "BTC/USDT:USDT": {"bias": "neutral", "reason": "รอผลวิเคราะห์"},
  "ETH/USDT:USDT": {"bias": "neutral", "reason": "รอผลวิเคราะห์"},
  "SOL/USDT:USDT": {"bias": "neutral", "reason": "รอผลวิเคราะห์"}
}
```

รองรับ `long`, `short`, `neutral`; หาก strategy ไม่พบคู่จะใช้ neutral ส่วน `reason` ใช้อธิบาย ไม่ได้เป็นเงื่อนไขคณิตศาสตร์ ตัว strategy ไม่เรียก LLM และไม่มีระบบหมดอายุสัญญาณในปัจจุบัน

**B. คำนวณ indicators และจุดเข้า**

| รายการ | กฎในโค้ด |
| --- | --- |
| Indicators | EMA20, EMA50, ค่าเฉลี่ย volume 20 แท่ง และ high/low สูงสุด/ต่ำสุดย้อนหลัง 20 แท่งโดย shift 1 |
| เข้า Long | close > previous high20, EMA20 > EMA50, volume > 1.5 × volume MA20 และ bias = long |
| เข้า Short | close < previous low20, EMA20 < EMA50, volume > 1.5 × volume MA20 และ bias = short |
| Exit signal Long | close < EMA50 |
| Exit signal Short | close > EMA50 |

เมื่อมี entry signal จะตรวจ HALT, daily loss และ daily profit policy ใน `confirm_trade_entry` ก่อนเปิด trade ใหม่ Entry order ตั้งเป็น limit; exit/stoploss ตั้งเป็น market และขอใช้ `stoploss_on_exchange` ซึ่งยังขึ้นกับความสามารถของ exchange/config จริง

**C. คำนวณขนาดไม้แรก**

`custom_stake_amount` นำ proposed stake คูณ `stake_multiplier` หาก daily P&L แตะครึ่งหนึ่งของเพดานขาดทุนจะลด multiplier เหลือครึ่ง และถ้าถึงเป้ากำไรในโหมด `house_money_trailing` จะคูณลดอีก 0.25 ก่อนปรับให้ไม่ต่ำกว่า minimum stake และไม่เกิน maximum stake ตามเส้นทางที่โค้ดรองรับ

คำว่า house money ใน implementation นี้หมายถึงลดขนาดไม้ ไม่ได้แยกกำไรออกจากเงินต้นหรือโอนกำไร 80% ไปบัญชีอื่น

**D. เพิ่มไม้เมื่อกำไรวิ่งไปตามทาง (Pyramiding)**

| จำนวน entry ที่สำเร็จแล้ว | current profit ที่เริ่มเพิ่ม | stake ที่ขอเพิ่ม |
| --- | --- | --- |
| 1 | ≥ 3% | 0.5 × (`trade.stake_amount / 1`) |
| 2 | ≥ 6% | 0.5 × (`trade.stake_amount / 2`) |
| 3 | ≥ 10% | 0.5 × (`trade.stake_amount / 3`) |

strategy มีเพดาน Freqtrade `max_entry_position_adjustment=3`; governor default `max_pyramiding_levels=2` จึงอนุญาตสองครั้งแรกตามการเช็ค count ในโค้ด จำนวนเงินที่ใช้เพิ่มยังมาจาก wallet ไม่ใช่การเบิกเฉพาะกำไรลอยตัว และ callback นี้ยังไม่มี HALT/daily-loss gate ของตัวเอง

**E. Stop loss, trailing และ time stop**

- ค่า `stoploss` ตั้งต้น -2%; custom stoploss เลือก base -1.2% สำหรับ conservative, -1.8% balanced และ -2.5% สำหรับ mode อื่น
- หลัง current profit ≥ `auto_breakeven_trigger_pct` ฟังก์ชันคืน `max(base_sl, -(current_profit - lock_profit))` โดยแปลงเปอร์เซ็นต์ governor เป็น ratio ก่อน นี่เป็นค่าที่ส่งให้ Freqtrade ไม่ใช่หลักฐานว่าราคาหยุดถูกวางที่ +0.25% ของทุนแล้ว ต้องตรวจ semantics ของ callback โดยเฉพาะ Short/leverage
- เปิด trailing stop ด้วย positive 1.2%, offset 2.0% และ trailing เฉพาะหลังถึง offset
- `custom_exit` ขอออกเมื่อถือเกิน `time_stop_hours` (default 6 ชั่วโมง) และ current profit ยังต่ำกว่า breakeven trigger ค่า time stop อ่านจากไฟล์ governor แต่ไม่มีช่องใน payload ของ UI ปัจจุบัน

### 6.5 ETF Barbell — วิเคราะห์ regime และส่งแผนซื้อไป Alpaca

ไฟล์: [executors/etf_barbell_engine.py](executors/etf_barbell_engine.py) แยก `analyze_etf_barbell(...)` กับ `execute_alpaca_etf_rebalance(...)`

**ขั้นวิเคราะห์:** อ่านข้อมูลรายวันจาก Yahoo Finance ของ SPY, QQQ, GLD, SGOV, IBIT และ VIX คำนวณ SMA50/SMA200 แล้วใช้ SPY เทียบ SMA200 และ VIX เลือก target allocation ดังนี้:

| เงื่อนไข | Regime | SPY/QQQ | GLD | SGOV/Cash | Alpha ETF |
| --- | --- | ---: | ---: | ---: | ---: |
| SPY ≥ SMA200 และ VIX < 22 | Growth & Income | 55% | 20% | 15% | 10% |
| SPY ≥ SMA200 และ 22 ≤ VIX < 28 | Caution | 35% | 25% | 35% | 5% |
| เงื่อนไขอื่น | Fortress | 0% | 30% | 70% | 0% |

ถ้าประวัติราคามีไม่ถึง 200 จุด โค้ดเฉลี่ยตามจำนวนที่มี จึงไม่ได้รับรองว่าค่าในช่อง SMA200 ใช้ครบ 200 วันเสมอ

ส่วน Alpha ETF ตรวจ TQQQ, SOXL, IBIT: close ต้องสูงกว่า high20 และ SMA20 พร้อม VIX < 26 จึงแสดง breakout และคำนวณราคา stop -2%, breakeven trigger +1.5% เป็นข้อมูลแนะนำ **ไม่ได้ส่ง stop-loss orders ของ ETF ตามค่าที่แสดงให้โดยอัตโนมัติ**

ส่วน Covered Call คำนวณ strike จาก `max(price × 1.04, cost_basis × 1.015)` แล้วปัดราคา หากไม่ส่ง cost basis จะใช้ราคาปัจจุบัน ไม่มีการอ่าน options chain, delta, premium หรือส่งคำสั่งขาย option ผลตอบแทนรายเดือนที่แสดงก็เป็นค่าประมาณที่กำหนดไว้ในโค้ด

**ขั้น execution:** รับ budget แล้วแปลง allocation เป็น notional ของ SPY, GLD, SGOV, TQQQ (bucket SPY/QQQ ซื้อ SPY ตัวเดียว และ Alpha bucket ซื้อ TQQQ ตัวเดียว ไม่ได้เลือกจาก breakout scanner) จากนั้น:

1. ถ้า HALT และไม่ใช่ Dry-run จะปฏิเสธ
2. ถ้า Dry-run หรือไม่มี Alpaca keys จะคืน plan
3. หากส่งจริง จะ POST `/v2/orders` ทีละรายการเป็น market buy, time-in-force day และข้ามรายการต่ำกว่า $5
4. บันทึก order ID หรือ error ของแต่ละรายการใน response

ชื่อฟังก์ชันว่า rebalance แต่ปัจจุบันยังไม่อ่าน holdings, ไม่คำนวณส่วนต่างจาก target และไม่มี sell จึงควรเข้าใจเป็น **ซื้อเพิ่มตามสัดส่วน** การเปลี่ยนเป็น Fortress ไม่ได้ขายหุ้นเดิมออกให้อัตโนมัติ และ status รวมยังอาจบอก `live_executed` แม้ทุก order error

การเรียกไฟล์ `etf_barbell_engine.py` ตรง ๆ รัน analysis เท่านั้น; การส่ง Alpaca orders ต้องเรียก execution function หรือ endpoint ที่เกี่ยวข้อง

### 6.6 Dashboard, รายงาน และการแจ้งเตือน

หน้าเว็บมี 7 เมนู: ภาพรวม, Yield Vault, Alpha Rocket, US ETF, ควบคุมความเสี่ยง, บันทึกการทำงาน และการเชื่อมต่อ & กฎ

- Backend ส่ง HTML/static และป้องกันทุก business API ด้วย header `X-Dashboard-Key`; เปรียบเทียบ token ด้วย `hmac.compare_digest`
- ใส่ PIN ผิด 5 ครั้งต่อ IP ภายในช่วง 15 นาทีจะถูกปฏิเสธชั่วคราว ตัวนับเก็บในหน่วยความจำ process
- Frontend เก็บ PIN เฉพาะ browser session ของแท็บ รีเฟรช overview/report ทุก 60 วินาทีเมื่อเชื่อมต่อและแท็บแสดงอยู่ โดยรักษาฟอร์มที่ยังไม่บันทึก
- Funding table ดึง Binance public data ของ BTC/ETH/SOL/BNB; ค่า annualized ใช้ rate × 3 × 365 และค่าประมาณคืนทุนใช้ค่าคอมมิชชันสมมติ 0.14% ไม่ได้ตรวจ fee tier จริง
- รายงานรายวันอ่าน trade ที่ปิดในวันที่ UTC ปัจจุบันจาก SQLite ของ Freqtrade ปัจจุบันอาจรวม live และ dry-run ถ้าพบทั้งสองฐาน และบวก Funding ประมาณ 0.045% ของ Yield notional ต่อวัน
- Frontend ติดป้ายแหล่งข้อมูลและค่าประมาณแล้ว แต่ backend ยังไม่ใช่บัญชี NAV/equity ที่ reconcile กับ broker ครบ จึงไม่มี equity curve ย้อนหลังจากเงินจริงให้สร้างได้อย่างถูกต้อง
- ป้าย installed ของเครื่องมืออิงการพบ directory/file ไม่ใช่ heartbeat หรือ health check ของ process
- ntfy ใช้ส่งเหตุการณ์ execution/risk และรายงานที่ผู้ใช้กดส่ง ไม่มี service ตั้งเวลาส่ง daily report อัตโนมัติ ชื่อ topic ไม่ใช่ระบบยืนยันตัวผู้รับแบบเต็มรูปแบบ

รายละเอียด frontend และผลทดสอบอยู่ใน [Dashboard redesign](docs/dashboard-redesign.md)

<a id="risk-governor"></a>
## 7. Risk Governor และ HALT

Risk Governor ไม่ใช่ process แยก แต่เป็นไฟล์ `~/.vibe-trading/signals/risk_governor.json` ที่ dashboard เขียนและ strategy อ่าน

| ค่า | Default | ผลใน implementation ปัจจุบัน |
| --- | ---: | --- |
| `risk_mode` | `balanced` | เลือก base custom stoploss; preset หน้าเว็บเปลี่ยนหลายค่าร่วมกัน |
| `daily_profit_target_pct` | 1.5 | ใช้กับ policy เมื่อถึงเป้ารายวัน |
| `daily_max_loss_pct` | 1.5 | บล็อก initial entries เมื่อ P&L ต่ำกว่า/เท่ากับค่าติดลบของ limit |
| `on_target_reached` | `house_money_trailing` | ลด stake เหลือ 0.25 เท่าเมื่อถึงเป้า; ถ้า `lock_and_rest` จะบล็อก initial entries |
| `auto_breakeven_trigger_pct` | 1.2 | เงื่อนไข custom stoploss และ time stop |
| `auto_breakeven_lock_pct` | 0.25 | ค่าที่ใช้ในสูตร custom stoploss |
| `max_pyramiding_levels` | 2 | จำกัดเงื่อนไขเพิ่มไม้ของ strategy |
| `stake_multiplier` | 1.0 | คูณ proposed stake ของ initial entry |
| `port1_ratio_pct` / `port2_ratio_pct` | 85 / 15 | นโยบายแสดงผล ยังไม่ย้ายเงินจริงระหว่างบัญชี |
| `principal_protection_house_money_only` | false | มี field เก็บไว้ แต่ยังไม่บังคับแยกเงินต้น/กำไรใน execution |
| `time_stop_hours` | 6.0 ใน strategy | ถือครบเวลาพร้อมกำไรไม่ถึง trigger จะขอ exit; ต้องตั้งในไฟล์เอง |

Preset หน้าเว็บปัจจุบัน:

| Preset | เป้ารายวัน | Limit ขาดทุน | Trigger | Port 1/2 | เพิ่มไม้สูงสุด | Stake multiplier |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Conservative | 0.6% | 0.5% | 0.8% | 95/5 | 1 | 0.5 |
| Balanced | 1.5% | 1.5% | 1.2% | 85/15 | 2 | 1.0 |
| Aggressive | 3.5% | 3.0% | 1.5% | 75/25 | 3 | 1.5 |

Preset ต้องกดบันทึกจึงมีผล ค่าเป้าหมายเป็นเงื่อนไขควบคุม ไม่ใช่คาดการณ์ผลตอบแทน ส่วน daily P&L ปัจจุบันคำนวณจากผลรวมเปอร์เซ็นต์ของ closed trades ไม่ใช่ account return ถ่วงน้ำหนัก ต้องแก้สูตรนี้ก่อนอาศัย loss limit ป้องกันเงินจริง

**ปุ่ม HALT ทำอะไร:** เขียน `HALT_ALL_TRADING.lock`, ตั้ง Yield target เป็น Dry-run ถ้ามีไฟล์ และเรียก `pkill` กับ Yield executor/Freqtrade การปลด HALT ลบ lock file แต่ไม่ได้เปลี่ยน Yield กลับเป็น Live ให้อัตโนมัติ

HALT ปัจจุบันไม่ใช่การ cancel/close ทุก order กับ broker และไม่ได้รับรองว่า position หมดแล้ว systemd ตั้ง `Restart=always` จึงอาจเปิด Freqtrade process กลับมา ขณะที่ callback เพิ่มไม้ยังขาด HALT gate การดูแลสถานะค้างต้องตรวจจาก broker ประกอบ หลีกเลี่ยงการตีความข้อความ “หยุดแล้ว” เป็น “ปิดทุกสถานะแล้ว”

<a id="ai-integration"></a>
## 8. AI / MCP / Policy เชื่อมกันอย่างไร

AI client, MCP server และ trading engine เป็นคนละชั้น:

1. **AI client** วิเคราะห์/ตัดสินใจตามคำสั่งและสิทธิ์ที่ผู้ใช้กำหนด
2. **Vibe-Trading MCP** เปิด tools ให้ client ใช้ข้อมูลหรือเขียนไฟล์ที่อนุญาต
3. **JSON signal/policy** เป็นช่องทางส่งข้อมูลให้ deterministic executor/strategy
4. **Executor/Freqtrade** ประมวลผลเงื่อนไขและส่ง order ตามโค้ด

installer เขียน config ที่ชี้ไป `~/Vibe-Trading/.venv/bin/vibe-trading-mcp` พร้อม `--enable-shell-tools` และ allowed write roots แต่ **ไม่ได้สร้างบัญชี AI, login AI client, สร้าง group chat หรือ scheduler** การมี `~/.grok/config.toml` เพียงอย่างเดียวจึงไม่ได้พิสูจน์ว่า client ใดเชื่อมต่อได้ ต้องตั้ง client ที่รองรับ MCP stdio และตรวจ tool discovery จริง

ตรวจว่า executable ถูกติดตั้งก่อน:

```bash
test -x "$HOME/Vibe-Trading/.venv/bin/vibe-trading-mcp"
```

ใช้ `~/.vibe-trading/grokbot_mcp_config.json` เป็นตัวอย่างปรับเข้ากับ client ของตนเอง หาก client เป็นบริการบน cloud จะเรียก executable บน VPS โดยตรงไม่ได้โดยไม่มี connector/runtime ที่รองรับ ไม่ควรเปิด MCP หรือ shell tools สู่ public network เพื่อข้ามขั้นตอนนี้

บทบาท AI ที่ออกแบบไว้มี 3 กลุ่ม ไม่ใช่ daemon 3 ตัวที่ repo สร้างให้:

| บทบาท | งาน | สิ่งที่ส่งต่อ |
| --- | --- | --- |
| Yield & ETF Manager | พิจารณา Funding, ต้นทุน และ regime ETF | Yield target / คำขอวิเคราะห์หรือ execution ที่ผ่านเงื่อนไข |
| Alpha Hunter | วิเคราะห์ bias และเหตุผลรายคู่ | `alpha_rocket_signals.json` |
| Risk & Evolution | ทบทวน log, policy และข้อจำกัด | ข้อเสนอปรับ risk/skill ที่ตรวจสอบได้ |

[barbell-master-policy](skills/barbell-master-policy/SKILL.md) เป็นข้อความกำกับ AI ไม่ใช่กฎทุกข้อที่ runtime enforce แล้ว เช่นกำหนดให้คืนค่าธรรมเนียมภายใน 5 วัน, แยกกำไร 80/20 หรือพัฒนาตัวเองตอนเที่ยงคืน ยังไม่มี implementation ครบใน engine ส่วน policy ที่บอก Funding ติดลบ 3 รอบเท่ากับ 24 ชั่วโมงไม่ตรงกับ Guard ที่ตรวจทุก 15 นาที

OpenSpace ถูกเตรียมเป็น dependency แต่ไม่มีโค้ดใน repo นี้ที่เรียก evolution API ตามเวลา Hummingbot ถูก clone source ไว้แต่ executor ที่ใช้งานใน repo เป็น CCXT Python โดยตรง ไม่ได้เรียก Hummingbot controller/Gateway จำนวน tools/strategies, ค่าใช้บริการ AI และความสามารถของ client ต้องตรวจจาก upstream/บัญชีที่ใช้ ไม่รับรองว่าใช้งาน LLM ได้ฟรีหรือมีจำนวน tools คงที่

<a id="data-and-api"></a>
## 9. ไฟล์ข้อมูลและ API

### 9.1 โครงสร้าง source code

```text
Quant-Dream-Team/
├── README.md
├── install.sh                     # ติดตั้ง runtime และ systemd
├── harden-security.sh             # Tailscale / UFW / Fail2Ban
├── setup-keys.sh                   # wizard ตั้งค่าคีย์ Crypto
├── dashboard/
│   ├── server.py                  # FastAPI และ API orchestration
│   ├── preview.py                 # static preview ที่ไม่ import trading code
│   ├── index.html
│   ├── requirements.txt
│   └── static/                    # CSS, JS, favicon, demo fixtures
├── executors/
│   ├── delta_neutral_executor.py
│   ├── cross_exchange_arb_executor.py
│   ├── yield_auto_guard_daemon.py
│   └── etf_barbell_engine.py
├── strategies/AlphaRocketPyramiding.py
├── skills/
│   ├── barbell-master-policy/
│   └── security-audit/
├── tests/
└── docs/                          # รายงานตรวจ และรายละเอียด dashboard
```

### 9.2 ตำแหน่งที่ installer สร้างบนเครื่อง

| Path | ข้อมูล / ผู้ใช้งาน |
| --- | --- |
| `~/Vibe-Trading/.venv` | Python environment ของ Dashboard, Yield และ MCP |
| `~/freqtrade-alpha/.venv` | Python environment ของ Freqtrade |
| `~/freqtrade-alpha/user_data/config.json` | ค่ารัน Freqtrade และ exchange credentials |
| `~/freqtrade-alpha/user_data/strategies/` | strategy ที่ถูกคัดลอกไปใช้งานจริง |
| `~/yield-executor/` | executor runtime ทั้ง 4 ไฟล์ |
| `~/quant-dashboard/` | Dashboard runtime: server, HTML, static assets |
| `~/.vibe-trading/.dashboard_token` | PIN ที่ backend สร้าง/installer เตรียม |
| `~/.vibe-trading/.broker_secrets.env` | broker keys และ ntfy settings |
| `~/.vibe-trading/HALT_ALL_TRADING.lock` | สถานะหยุดฉุกเฉิน |
| `~/.vibe-trading/signals/yield_vault_target.json` | งาน/ค่าตั้งต้นของ Yield |
| `~/.vibe-trading/signals/yield_execution_log.jsonl` | log ของ Yield และ Cross-exchange |
| `~/.vibe-trading/signals/yield_guard_state.json` | ผล Guard รอบล่าสุด |
| `~/.vibe-trading/signals/alpha_rocket_signals.json` | bias ให้ Freqtrade |
| `~/.vibe-trading/signals/risk_governor.json` | policy และตัวเลขความเสี่ยง |
| `~/.vibe-trading/signals/etf_portfolio_state.json` | ผลวิเคราะห์ ETF ล่าสุด ไม่ใช่ holdings จาก broker |
| `~/.vibe-trading/skills/`, `memory/` | policy/skill และ memory files สำหรับเครื่องมือภายนอก |
| `~/OpenSpace`, `~/hummingbot`, `~/hummingbot-deploy` | dependencies/source สำหรับต่อยอด |

ไฟล์ source กับ runtime เป็นคนละชุด การแก้ strategy ใน repository ไม่ได้แก้ไฟล์ที่ Freqtrade service โหลดอยู่ทันที และ dashboard ที่รันจาก repo ยังอ้าง runtime paths ใต้ home หลายจุด

### 9.3 API contract โดยย่อ

ทุก endpoint ในตารางต้องมี `X-Dashboard-Key` ส่วน `/` และ `/static/*` เป็นหน้า shell/assets ที่ไม่ต้องใส่ PIN

| Method / Endpoint | หน้าที่ | ผลข้างเคียงสำคัญ |
| --- | --- | --- |
| GET `/api/overview` | config, masked keys, installed flags, log ล่าสุด | ไม่ตรวจ broker connection หรือ process heartbeat |
| GET `/api/funding-rates` | Funding table จาก Binance | เรียก public market API |
| POST `/api/keys` | บันทึก keys/topic | เขียน secrets และพยายามแก้ Freqtrade config |
| POST `/api/yield-config` | บันทึก Yield target | `run_now=true` เปิด subprocess หากพบ executor |
| POST `/api/alpha-signals` | เขียน bias | มีผลต่อการพิจารณาสัญญาณรอบถัดไป |
| POST `/api/risk-governor` | เขียน policy | strategy อ่านค่าเมื่อ callback ทำงาน |
| POST `/api/skill` | แก้ policy Markdown | ไม่ได้เปลี่ยน Python strategy โดยตรง |
| GET `/api/etf-barbell` | วิเคราะห์ ETF | fetch ตลาดและเขียน ETF state |
| GET `/api/yield-guard` | อ่าน Guard state | ถ้า `refresh=true` หรือยังไม่มี state จะรัน guard ซึ่งอาจ unwind ได้ |
| POST `/api/cross-exchange-arb` | เรียก Cross executor | ส่ง order ได้เมื่อไม่ใช่ Dry-run; งานทำใน request |
| POST `/api/etf-rebalance` | สร้างแผน/ส่ง Alpaca orders | ขึ้นกับ dry_run, keys และ Alpaca endpoint |
| POST `/api/halt?enable=true` | เปิด HALT | เขียนไฟล์/แก้ Yield mode/หยุด process ตามชื่อ |
| POST `/api/halt?enable=false` | ปลด HALT | ไม่ย้อนค่า dry_run ของ Yield กลับให้อัตโนมัติ |
| GET `/api/daily-report?demo=false` | รายงานวันที่ UTC ปัจจุบัน | อ่าน SQLite และคำนวณ Funding ประมาณ |
| POST `/api/daily-report/notify` | ส่งรายงาน | ส่ง ntfy หากตั้ง topic |

`GET /api/yield-guard` มีผลข้างเคียงด้าน execution ในโค้ดปัจจุบัน จึงไม่ควรนำไปใช้เป็น health check ที่ poll อัตโนมัติโดยเข้าใจว่าอ่านอย่างเดียว

<a id="operations"></a>
## 10. ดูแลระบบ อัปเดต สำรองข้อมูล และแก้ปัญหา

### Service และ log

| Service | Process | Restart policy |
| --- | --- | --- |
| `quant-dream-dashboard` | `~/Vibe-Trading/.venv/bin/python ~/quant-dashboard/server.py` | always, พัก 3 วินาที |
| `quant-dream-freqtrade` | Freqtrade trade + AlphaRocketPyramiding | always, พัก 10 วินาที |
| `quant-dream-yield-guard` | Yield Auto-Guard loop | always, พัก 10 วินาที |

```bash
sudo journalctl -u quant-dream-dashboard -n 100 --no-pager
sudo journalctl -u quant-dream-freqtrade -n 100 --no-pager
sudo journalctl -u quant-dream-yield-guard -n 100 --no-pager
```

ใช้ `sudo journalctl -u <service-name> -f` เพื่อติดตาม log ต่อเนื่อง ในกรณีหยุดเพื่อ maintenance หลังตรวจว่าไม่มีงาน execution ค้างและได้จัดการ positions/open orders แล้ว:

```bash
sudo systemctl stop quant-dream-yield-guard quant-dream-freqtrade quant-dream-dashboard
```

การหยุด service ไม่เท่ากับปิดสถานะที่ exchange หากกด HALT แล้ว process กลับมาเพราะ Restart policy ต้องตรวจด้วย `systemctl` ไม่ใช้การฆ่า process ซ้ำเป็นวิธีจัดการถาวร

### อัปเดตโค้ด

1. ตรวจ `git status` และสำรอง config, policy, keys และฐานข้อมูลก่อน
2. ดึง revision ที่ต้องการด้วย `git pull --ff-only` บน checkout ที่ไม่มีงานค้างขัดกัน; จด commit ที่ใช้งานด้วย `git rev-parse HEAD`
3. ทดสอบใน environment แยกก่อนคัดลอก runtime และบันทึก dependency versions ที่ผ่านทดสอบ
4. คัดลอกเฉพาะส่วนที่ต้องอัปเดต แล้ว restart service ที่เกี่ยวข้องหลังตรวจ mode/config

ตัวอย่างอัปเดต **เฉพาะ dashboard** จาก root ของ repo ใน maintenance window:

```bash
cp dashboard/server.py dashboard/index.html "$HOME/quant-dashboard/"
cp -R dashboard/static "$HOME/quant-dashboard/"
sudo systemctl restart quant-dream-dashboard
```

ไม่ควรรัน installer ซ้ำเป็นค่าเริ่มต้นสำหรับทุก update เพราะอาจเขียนทับ policy/MCP และ service ที่ harden ให้ bind Tailscale ไว้แล้ว หากจำเป็นต้องติดตั้งใหม่ต้องตรวจ/ทำ hardening ซ้ำหลังติดตั้ง

### ข้อมูลที่ควรสำรอง

สำรอง `~/.vibe-trading`, Freqtrade `user_data/config.json`, strategies, SQLite และ systemd unit/drop-in ที่ปรับไว้ เก็บสำเนาที่มี secrets ด้วยสิทธิ์เข้าถึงจำกัดและเข้ารหัส; ไม่ commit ลง Git สำหรับ SQLite ให้ใช้กลไก SQLite backup หรือหยุดการเขียนก่อนคัดลอก ไม่ถือว่าคัดลอกไฟล์ฐานข้อมูลที่กำลังเขียนอยู่เป็น backup ที่สอดคล้องเสมอ

### Troubleshooting

| อาการ | ตรวจอะไร / แก้อย่างไร |
| --- | --- |
| Clone แล้ว 404 / repository not found | ใช้บัญชีที่มีสิทธิ์ private repo, `gh auth status`, `gh auth setup-git`; ตรวจสิทธิ์ Vibe-Trading แยกด้วย |
| เปิด Public IP:8800 ไม่ได้ | เป็นปกติเมื่อ bind loopback/Tailscale ให้ใช้ IP ที่ service bind จริง; ไม่ต้องเปิด public firewall เพื่อแก้ |
| PIN ใช้ไม่ได้ | ตรวจว่าเข้าพอร์ต/backend ถูกตัว, environment `DASHBOARD_ACCESS_KEY` override ไฟล์หรือไม่; 429 คือ lockout จาก PIN ผิด |
| พอร์ต 8800 ถูกใช้ | หยุดเฉพาะ process ที่เป็นของงานนี้หรือใช้พอร์ตอื่น; Preview ใช้ `DASHBOARD_PREVIEW_PORT`, backend ใช้ `DASHBOARD_PORT` |
| กราฟราคาไม่ขึ้น | ตรวจการบล็อก TradingView script/iframe, network และกดโหลดกราฟใหม่; widget นี้ไม่ต้องใช้ broker API key |
| เห็น “ไม่มีข้อมูล” ในรายงาน | ตรวจฐาน SQLite และ closed trades; อย่าตีความ fixture/estimate เป็นยอดบัญชีจริง |
| บันทึก Yield แล้วไม่มี execution | ตรวจ `run_now`, path `~/yield-executor/delta_neutral_executor.py`, Python env และ log; response บันทึกสำเร็จไม่ใช่ order filled |
| Freqtrade restart วน | ดู journal: Python/dependency version, config schema, exchange futures support, pair symbols, strategy import; config ที่ installer สร้างอาจต้องปรับตาม Freqtrade version |
| Freqtrade ไม่เข้า order | ตรวจ bias, breakout/volume, HALT, loss gate, wallet และ order status; installer seed long ไม่ได้ข้ามเงื่อนไขกราฟ |
| OKX/กระดานอื่น auth ไม่ผ่าน | ตรวจ auth fields ที่ exchange ต้องการ; UI ปัจจุบันไม่มี passphrase และไม่ได้รับรองทุก exchange |
| เปลี่ยนคีย์แล้ว process ยังใช้ค่าเก่า | modules อาจอ่านคีย์ตอน import; restart ใน maintenance window หลังตรวจงานค้าง/โหมด |
| Funding/ETF fetch error | ดูข้อความ error และอายุข้อมูล; fallback บางจุดยังแสดงค่าปกติ ต้องแก้ตาม known limitations |
| ntfy ไม่ส่ง | ตรวจ topic และ network; API แจ้งว่าไม่ได้ตั้ง topic ไม่ได้แปลว่าส่งถึงมือถือแล้ว |
| ไม่มี AI ทำงานทุก 4/8 ชั่วโมง | repo ไม่มี scheduler ของ AI เหล่านั้น ต้องตั้ง runtime/client ภายนอกเอง |

<a id="testing"></a>
## 11. การทดสอบ

ใช้ชุดทดสอบ dashboard ที่แยก state และ mock การกระทำภายนอก:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r dashboard/requirements.txt
.venv/bin/python -m pip install httpx playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest discover -s tests -p test_dashboard.py -v
.venv/bin/python tests/test_dashboard_browser.py
```

- `test_dashboard.py`: API authentication, report source labels/empty state, config validation, HALT และ notifications โดยใช้ temporary home และ mock process/network ที่เกี่ยวข้อง
- `test_dashboard_browser.py`: เปิด local preview server, intercept API fixtures และแทน TradingView ด้วย test widget เพื่อตรวจ navigation, forms, error states, confirmations, layout และ chart loading behavior
- `--screenshots`: ให้ browser tests เขียนภาพใน `docs/images/`
- `--axe /absolute/path/to/axe.min.js`: เพิ่ม automated accessibility checks เมื่อมี axe-core ในเครื่อง

Syntax check ที่ไม่เริ่ม trading services:

```bash
bash -n install.sh harden-security.sh setup-keys.sh
python3 -m py_compile dashboard/server.py dashboard/preview.py executors/*.py strategies/*.py
git diff --check
```

**อย่ารัน `tests/test_system.py` บนเครื่องที่มีบอท/บัญชีใช้งานอยู่:** ชุดเดิม import backend กับ home จริง เขียน risk config เรียก HALT/`pkill`, ดึงข้อมูลภายนอก และเรียก Guard ที่อาจอ่าน target config จริง ให้ใช้ VM/container ทิ้งได้ที่ไม่มี credentials/process จริงหากต้องทดสอบไฟล์นี้

ผลทดสอบ frontend/API ไม่ได้ยืนยันกำไรของ strategy หรือความถูกต้องของ exchange execution ต้องมีการทดสอบ partial fills, timeout หลัง broker รับคำสั่ง, duplicate requests, restart recovery และการ reconcile positions เพิ่มเติมก่อนใช้เงินจริง ผลตรวจและขอบเขตที่ทดสอบไว้ดูใน [รายงานตรวจโครงการ](docs/project-review-2026-10-29.md)

<a id="known-limitations"></a>
## 12. ข้อจำกัดและงานที่ต้องแก้

รายการต่อไปนี้เป็นข้อบกพร่องที่พบจากโค้ด/การจำลอง ไม่ใช่ฟีเจอร์ที่แก้เสร็จแล้ว:

| ลำดับ | ประเด็น | งานที่ควรทำ |
| --- | --- | --- |
| P1 | ปิด Yield/Cross จาก budget ÷ current price แทนยอดที่ถือ | บันทึก fills และปิดจาก remaining positions จริง |
| P1 | คิดว่าคำสั่งสำเร็จทันทีที่ได้ order object | ตรวจสถานะ/จำนวนจริง, reconcile สองขา และแก้ timeout/rollback |
| P1 | Alpha position adjustment ข้าม HALT/daily loss gate | ใช้ risk gate ก่อนทุกคำสั่งที่เพิ่ม exposure |
| P1 | Daily P&L เป็นผลรวมเปอร์เซ็นต์ราย trade | คำนวณจาก equity/มูลค่าเงินจริง พร้อม fees/funding และแยก unrealized |
| P1 | Market data failure กลายเป็นค่า default ที่ดูปกติ | แสดง unavailable/stale และบล็อกการเพิ่มความเสี่ยง |
| P1 | ETF rebalance ซื้อเพิ่มอย่างเดียว และ status สำเร็จทั้งที่ error | คำนวณ delta จาก holdings และรายงานผลตาม order lifecycle |
| P2 | ไม่มี idempotency/job lock และใช้ config กลางเขียนทับกัน | queue งานด้วย immutable payload, job ID และ per-account lock |
| P2 | รายงานรวม live/paper และ Funding ประมาณ | แยก ledger/source และใช้ธุรกรรม Funding ที่เกิดจริง |
| P2 | DeFi scanner คืน static fallback list ทุกครั้ง | ต่อ data provider จริงหรือระบุ demo/remove จาก live metrics |
| P2 | Multi-exchange auth/precision/contract size ยังไม่ครบ | แยก credentials ต่อ exchange และทดสอบ adapter แต่ละตลาด |
| P2 | Dependencies ไม่ pin และ optional install อาจ fail เงียบ | lock versions, ตรวจ health และเพิ่ม failure-path CI |

ตัวอย่างที่ทำซ้ำได้ในการตรวจ: เปิด 10 หน่วยแต่ปิดเหลือ 5 เมื่อราคาขึ้นสองเท่า; กำไร $1 และขาดทุน $100 กลับคำนวณเปอร์เซ็นต์รวมเป็น 0%; และ ETF order ถูกปฏิเสธครบแต่ response รวมยังระบุ `live_executed` ดูหลักฐานและตำแหน่งโค้ดใน [รายงานฉบับเต็ม](docs/project-review-2026-10-29.md)

แนวทางต่อยอด dashboard หลังแก้ข้อมูลต้นทาง: equity/drawdown จากพอร์ตจริง, holdings พร้อม net exposure ของสองขา, order timeline, data freshness และ health ของ service การทำกราฟเหล่านี้ควรอ่าน ledger/positions จริงแทนการสร้างเส้นจากตัวเลขสมมติ

เอกสารนี้อธิบาย implementation ที่ตรวจเมื่อ **29 ตุลาคม 2026** การติดตั้ง full stack บน VPS และการส่งคำสั่ง broker จริงไม่ได้ถูกทดสอบในรอบเขียนคู่มือนี้
