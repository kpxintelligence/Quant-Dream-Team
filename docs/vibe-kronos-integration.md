# Vibe-Trading + Kronos ในโปรเจกต์ Quant

แนวทางที่ผู้ใช้ส่งมาประกอบด้วยสองชั้น: **Kronos สร้างสัญญาณพยากรณ์** และ **Vibe-Trading จัดทีมวิจัย/เรียกเครื่องมือ/ตรวจความเสี่ยง/ส่งรายงาน** ข้อความนั้นยังไม่ได้ให้กฎเข้า–ออก จึงเพิ่มชุดทดลองที่ให้ทีมเสนอสมมติฐานหนึ่งชุดแล้วทดสอบด้วยบัญชี Quant

ใช้ [HKUDS/Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) commit `2ac20879389f0e0104b59ad2f2076db75cd41fb2` จริง ติดตั้งเป็น optional Python package ใน `.venv-vibe` ของโครงการ ไม่ติดตั้ง skills ลง Codex ไม่เปลี่ยน Dashboard/Freqtrade environment และไม่ต้องใช้ paid LLM API รุ่น source/ไฟล์ที่ตรวจและ license อยู่ใน [lock](../vendor/vibe-trading.lock.json)

## ลำดับการทำงาน

```mermaid
flowchart TD
    U[โจทย์ทุน 10 ล้าน กำไร 250000 ต่อเดือน DD ไม่เกิน 1 ล้าน] --> R[Route: project preset]
    R --> M[Macro: ตรวจ price proxies]
    R --> C[Catalyst: ตรวจว่ามีข่าวย้อนหลังหรือไม่]
    R --> Q[Quant: เสนอสมมติฐานหนึ่งชุด]
    K[Kronos forecasts ที่บันทึกไว้] --> E[Quant evidence MCP]
    D[ราคาจริงและ manifest เดิม] --> E
    E --> M
    E --> C
    E --> Q
    M --> V[Risk: ทบทวนหลักฐานและข้อจำกัด]
    C --> V
    Q --> P[ตรึง proposal และ hash]
    P --> V
    V --> PM[PM: เรียก run_backtest]
    PM --> B[Quant simulator: baseline และ proposal ที่ต้นทุนสองระดับ]
    B --> A[Auditor: สร้างบัญชีใหม่และตรวจยอด]
    A --> O[Deliver: Run Card กราฟ กำไรรายเดือน และ tool traces]
```

**กำไรเกิดจากผลตอบแทนของ ETF ที่เลือกถือ** เอเจนต์ช่วยเสนอและตรวจสมมติฐาน ไม่สร้างรายได้จากจำนวนเอเจนต์หรือข้อความวิเคราะห์ การจำลองใหม่ใช้เงินทุน 10 ล้านบาทแยกต่อกรณี ห้ามบวกกำไรข้ามกรณีเหมือนใช้เงินก้อนเดียว

| บทบาท | ข้อมูล/เครื่องมือที่ได้รับ | หน้าที่จริงในรอบนี้ |
|---|---|---|
| Macro | `get_evidence(macro)` | อ่าน momentum/volatility/ตำแหน่งเทียบ SMA ณสิ้นปี 2025 เป็น price proxies ไม่ใช่ GDP/CPI vintage |
| Catalyst | `get_evidence(catalyst)` | ระบุว่าไม่มี point-in-time news archive จึง abstain จากการอ้างข่าว |
| Quant | `get_evidence(quant)`, `submit_policy` | อ่านผล Kronos เดิมและเลือกสมมติฐานเดียวจากเมนูที่กำหนด |
| Risk | `get_evidence(risk)` และรายงาน upstream | ตรวจงบความเสี่ยง ต้นทุน และหลักฐานที่ยังขาด แก้ risk limit ไม่ได้ |
| PM | `run_backtest` และข้อทบทวน Risk | สั่งรัน simulator/auditor แล้วสรุปผลที่เครื่องมือคืนมา |

ทุกบทบาทใช้ Qwen 2.5 7B เดียวกันผ่าน Ollama ในเครื่อง จึง **ไม่ใช่ห้าโมเดลอิสระ** และความเห็นสอดคล้องกันไม่ได้เป็นหลักฐานเพิ่มห้าเท่า รันผ่าน `SwarmRuntime`, worker, `ChatLLM` และ stdio MCP ของ upstream จริงด้วย `max_workers=1` เพื่อลดการใช้หน่วยความจำ จำกัด 4 iterations/บทบาท และ 800 output tokens/การเรียก

## สิ่งที่เชื่อมและขอบเขต

- Route เลือก project preset `quant_kronos_lab` โดย wrapper ที่กำหนด ไม่ได้ทดสอบ natural-language router ของ upstream ทุกกรณี
- Ground ใช้ snapshot ที่ตรวจ hash แล้ว ไม่มีการดึงข่าวปัจจุบันมาใส่การทดสอบย้อนหลัง
- ใช้ 245 Kronos forecasts จากงานก่อน เป็นผลของโมเดลจริงที่เก็บไว้ ไม่ได้เรียก Kronos สร้าง forecasts ใหม่ในรอบทีมวิจัยนี้
- Test ใช้บัญชี/risk controller ของ Quant เพื่อเทียบได้กับงานเดิม ไม่ได้ใช้ engine ทุกตลาดของ upstream หรือแทน backtest ด้วยข้อความ LLM
- Deliver เก็บ `run-card.json`, `ledgers.json.gz`, auditor validation, `swarm/<id>/events.jsonl`, worker messages/summaries และ `tool-trace.jsonl` ตัวเลขรายงานหลักสร้างจากบัญชี ส่วนความเห็น LLM เก็บแยกไว้
- เครื่องมือที่เปิดมีเพียงอ่าน evidence, submit proposal ครั้งเดียว และ backtest แบบที่กำหนด ไม่มี shell, file editor ทั่วไป, broker tools หรือคำสั่งเงินจริง
- ยังไม่ได้ทดสอบ Web UI/Electron/Pixel Office, Shadow Account import, broker connectors, fine-tuning, all-market engines หรือเชื่อมสัญญาณเข้ากับ Hummingbot จากงานนี้

## การติดตั้ง

รันจาก root ของ Quant ใช้ Python 3.12 และ `uv` ที่มีอยู่ รุ่น dependencies ทั้งหมดอยู่ใน lock; upstream package ตรึง Git commit ไม่ดึง branch ล่าสุดอัตโนมัติ

```sh
uv venv --python 3.12 .venv-vibe
uv pip install --python .venv-vibe/bin/python -r requirements/vibe.lock
```

ใช้คำสั่งสร้าง venv เฉพาะการติดตั้งครั้งแรก ต้องมี Ollama ที่ `http://127.0.0.1:11434` และโมเดล local `qwen2.5:7b` ก่อนเริ่ม wrapper จะตรวจ digest ของ weights ก่อนรัน และหยุดหากโมเดลไม่พร้อม/เปลี่ยน ไม่มี cloud fallback ไม่ต้องมี OpenAI/Anthropic API key

ในเครื่องที่ใช้ทดลองมีโมเดลนี้อยู่แล้ว การรันไม่เสียค่า inference API แต่ใช้หน่วยความจำ/ไฟฟ้าของเครื่อง หากเครื่องอื่นยังไม่มีโมเดล ต้องเตรียมโมเดลและพื้นที่ดาวน์โหลดเองก่อน ไม่ตีความว่าการมีชื่อ Ollama provider เท่ากับโมเดลพร้อม

ราคา cache ต้องมี `~/.vibe-trading/research/recovery-risk-2026/prices.json.gz` และ `manifest.json` ที่ hash ตรงกับรายงาน Kronos เดิม ดู [ข้อกำหนดข้อมูล](kronos-integration.md#ทำซ้ำการทดลอง) การ clone Git อย่างเดียวไม่รวม market cache เต็มชุด

## เรียกใช้งาน

```sh
# ตรวจผลที่บันทึกไว้ โดยไม่เรียก LLM ใหม่
.venv-vibe/bin/python scripts/run_vibe_research.py --phase validate

# ให้ทีมเสนอสมมติฐานและทดสอบใหม่ใน directory แยก
.venv-vibe/bin/python scripts/run_vibe_research.py --phase prepare --directory /tmp/quant-vibe-new-run
.venv-vibe/bin/python scripts/run_vibe_research.py --phase run --directory /tmp/quant-vibe-new-run
.venv-vibe/bin/python scripts/run_vibe_research.py --phase validate --directory /tmp/quant-vibe-new-run
```

`prepare` ตรึง source/data/forecast/evidence/model hashes ก่อนเรียกทีม `run` สร้าง subprocess ที่รับเฉพาะ environment พื้นฐานและ local provider config ไม่รับ API keys จาก process แม่ ใช้ `VIBE_TRADING_HOME` แยกสำหรับ run นี้ โดยไม่เปลี่ยน `HOME` ของผู้ใช้ และจำกัด dotenv/preset lookup ใน process ให้ใช้ project preset ตาม source ที่ตรึง

ไม่แก้ไฟล์ package ที่ติดตั้งหรือ config ของผู้ใช้ การตั้ง lookup lists สองแห่ง (`_ENV_CANDIDATES` และ `USER_PRESETS_DIR`) เป็น adapter เฉพาะ revision นี้ เพราะ upstream ยัง hardcode ที่อยู่ global จึงต้องตรวจ source hashes ก่อนรัน การอัปเดต upstream ต้องทดสอบ adapter ใหม่

ข้อเสนอที่ submit แล้วแก้ไม่ได้ใน run เดิม การเรียก backtest ซ้ำคืนผลและตรวจหลักฐานเดิม ไม่มีการลองหลายข้อเสนอเงียบ ๆ จนได้กำไรที่ต้องการ ถ้า runtime ล้มเหลวให้เก็บหลักฐานไว้และรันครั้งถัดไปใน directory ใหม่

## การตีความผล

รันจริงครบทั้ง 5 บทบาทใน 105.62 วินาที, 11 iterations, 6 MCP tool calls, input 14,943 / output 1,472 tokens ตาม runtime ผลกฎที่เอเจนต์เสนอ: forecast 5 sessions >1%, ราคาปิดล่าสุด >SMA60, จำกัดการเปลี่ยนจากเป้าหมายที่ยังผ่านเกณฑ์ให้อย่างน้อย 10 sessions, switch margin 0, cap 50% การออกเมื่อสัญญาณไม่ผ่านหรือ risk exit ไม่ต้องรอครบ 10 sessions ตัวนับอิงแผน ไม่ reset ตามการปิดสิ้นเดือนหรือการพักความเสี่ยง

| กรณี | กำไรรวม 10 เดือน | เฉลี่ยต่อเดือน | Adverse DD | เดือนถึง 250,000 |
|---|---:|---:|---:|---:|
| Kronos เดิม / ปกติ | 972,590.60 | 97,259.06 | 776,651.60 | 2/10 |
| กฎ Vibe / ปกติ | 531,897.57 | 53,189.76 | 565,131.92 | 2/10 |
| Kronos เดิม / ต้นทุนเท่าตัว | 235,949.65 | 23,594.97 | 1,001,908.14 | 2/10 |
| กฎ Vibe / ต้นทุนเท่าตัว | 270,492.93 | 27,049.29 | 744,942.64 | 2/10 |

ตัวเลขเป็นบาท **ยังไม่ผ่านเป้ารายได้** แม้กฎใหม่ผ่านกรอบย้อนหลังทั้งสองต้นทุน แต่ snapshot shock 10% บางจุดมี DD 1,023,430.74 บาท (ต้นทุนปกติ) และ 1,192,098.99 บาท (เท่าตัว) จึงยังทะลุกรอบได้ รายงานตรวจบัญชีอิสระรวม 546 events / 3,344 marks / 395 sizing decisions ไม่ได้ใช้คำสรุปของ LLM เป็นหลักฐานกำไร

เก็บข้อความเอเจนต์ดิบและ [ข้อคลาดเคลื่อนที่ตรวจพบ](reports/vibe-kronos-2026/narrative-review.json) เช่น Macro เรียก snapshot สิ้นปี 2025 ว่า current, Quant อธิบายขั้นต่ำการถือไม่ตรงเงื่อนไข exit ทั้งหมด และ PM ไม่ย้ำข้อจำกัดข้อมูลที่เคยเห็นแล้ว/ไม่ใช่ live ผล completed ของ runtime จึงแปลว่ากระบวนการทำงานครบ ไม่ใช่คำตอบทุกประโยคถูกต้อง

อ่าน [รายงานรอบนี้](reports/vibe-kronos-2026/index.html) และ [กฎการทดลอง](vibe-kronos-protocol.md) ก่อนดูค่าเฉลี่ย ผลปี 2026 เคยเห็นแล้วทั้งหมด รวมถึงเป็นข้อมูลที่ให้ Quant ใช้เสนอสมมติฐาน จึงเป็น diagnostic ไม่ใช่ unseen test เอเจนต์ไม่ได้ตัดสินใจทีละวันในอดีต: เอเจนต์เสนอกฎหนึ่งครั้ง แล้วโปรแกรม replay กฎนั้นจากข้อมูลที่ปิดแล้ว

คิด fee/slippage และค่าเดินระบบตามสมมติฐานเดียวกับ Kronos เดิม แต่ไม่มีภาษี/FX จริง/order-book impact/default/downtime/settlement และไม่มีการถอนใช้ กำไรเฉลี่ยไม่ใช่เงินเข้าทุกเดือน ส่วน max drawdown จากประวัติไม่ใช่ขีดจำกัดความเสียหายที่รับประกันในอนาคต

แหล่งอธิบายโครงสร้าง: [Vibe-Trading source](https://github.com/HKUDS/Vibe-Trading/tree/2ac20879389f0e0104b59ad2f2076db75cd41fb2), [Kronos source](https://github.com/shiyu-coder/Kronos) ผลการลงทุนในรายงานเป็นการจำลองของ Quant ไม่ใช่ผลตอบแทนที่ repository เหล่านี้รับรอง
