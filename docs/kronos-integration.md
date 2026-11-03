# Kronos ใน Quant Dream Team

ทดลองรัน [shiyu-coder/Kronos](https://github.com/shiyu-coder/Kronos) ในเครื่องจริงแล้ว และเพิ่มเป็นโมดูลวิจัยในโปรเจกต์ Quant ใช้ Python 3.12 แยก environment จาก Dashboard/Freqtrade ไม่ต้องติดตั้งเป็น skill ของ Codex

**สิ่งที่ได้:** โมเดลอ่านแท่งราคา → สร้างราคาคาดการณ์ → กรองหรือจัดอันดับ ETF → จำลองบัญชีพร้อมต้นทุนและข้อจำกัดความเสี่ยง รายงานรอบแรกยังไม่ผ่านเป้ากำไร 250,000 บาททุกเดือนจากทุน 10 ล้านบาท อ่าน [ผลครบ 18 กรณีและกราฟ](reports/kronos-concentration-2026/index.html)

## Kronos คืออะไร และส่วนไหนใช้แล้ว

Kronos เป็น foundation model สำหรับลำดับข้อมูลการเงิน เช่น open/high/low/close/volume มี tokenizer แปลงตัวเลขเป็น tokens แล้วใช้ Transformer ทำนายลำดับถัดไป ไม่ต้องเขียน RSI/MACD เป็น input ให้โมเดล รุ่นที่ทดสอบคือ `Kronos-small` จำนวน 24,741,376 parameters และ tokenizer-base 3,958,042 parameters ตามที่นับจากโมเดลที่โหลดจริง

| ส่วน | ทำอะไร | สถานะใน Quant |
|---|---|---|
| Tokenizer | แปลงและถอดรหัสแท่งราคาเป็น token representation | โหลด weights จริงและใช้แล้ว |
| Kronos-small | สร้างลำดับ tokens ถัดไปและถอดกลับเป็น OHLCV | รัน CPU แล้ว 245 forecasts |
| Predictor | normalize ข้อมูล, เตรียม timestamp, สุ่มหลาย paths และคืนค่าเฉลี่ย | ใช้ 128 sessions ย้อนหลัง ทำนาย 5 sessions เฉลี่ย 3 paths |
| Kronos gate | อนุญาตส่วน ETF เสี่ยงของ Momentum เมื่อ predicted return มากกว่า 0.20% | ทดสอบแล้ว ส่วนที่ไม่ผ่านถือเงินสด |
| Kronos top-1 | จัดอันดับ SPY/QQQ/GLD/TLT/DBC เลือกเพียงหนึ่ง ETF หรือถือเงินสด | ทดสอบสัดส่วน 50%, 75%, 99% แล้ว |
| Quant account/risk | คำนวณขนาด, cash, fee/slippage, กำไรรายเดือน, pause/hard halt | ตรวจ ledger แยกจาก simulator แล้ว |
| Fine-tuning / Qlib | ฝึกเพิ่มเติมและทำ portfolio research ตามตัวอย่าง upstream | ยังไม่ได้ฝึกหรือทดสอบใน Quant |
| Web UI ของ upstream | หน้าทดลอง forecast ของ Kronos | ไม่ได้ติดตั้ง; มีรายงาน HTML ของ Quant |
| Hummingbot / broker | เปลี่ยนสัญญาณเป็นคำสั่งและจัดการ fills | ยังไม่ได้เชื่อม Kronos เข้ากับ executor |

```mermaid
flowchart LR
    A[ราคาจริงที่ปิดแล้ว 128 sessions] --> B[Tokenizer]
    B --> C[Kronos-small บน CPU]
    C --> D[ราคา 5 sessions ข้างหน้า]
    D --> E{วิธีใช้สัญญาณ}
    E --> F[กรอง Momentum]
    E --> G[จัดอันดับ เลือกหนึ่ง ETF]
    F --> H[Quant sizing และ risk]
    G --> H
    H --> I[บัญชีจำลอง หักต้นทุน]
    I --> J[กำไรรายเดือน DD และกราฟ]
```

**กำไรมาจากอะไร:** ซื้อ ETF ตามสัญญาณแล้วได้ผลตอบแทนระหว่างถือ หักค่าเข้า–ออกและค่าเดินระบบ การเปิดโมเดลหรือ forecast ถูกบางครั้งไม่ได้สร้างเงินเอง ในงานนี้ใช้ราคาปรับ total return จึงไม่ใช่ ledger หุ้นจริงกับรายการปันผลเงินสดจาก broker เงินสดที่ไม่ได้ลงทุนไม่รับดอกเบี้ย

## โค้ดจาก Git ที่นำเข้ามา

ตรึง upstream commit `67b630e67f6a18c9e9be918d9b4337c960db1e9a` และเก็บแกน inference สามไฟล์ใน [`vendor/kronos/model`](../vendor/kronos/model) พร้อม [MIT license](../vendor/kronos/LICENSE) และ [hash/provenance](../vendor/kronos/UPSTREAM.json) ปรับ `from model.module` เป็น relative import เพื่อไม่ชน package ชื่อ `model` อื่น และปรับ whitespace เท่านั้น

ไม่ได้เรียก example downloader ของ upstream: [`examples/get_date_new.py`](https://github.com/shiyu-coder/Kronos/blob/67b630e67f6a18c9e9be918d9b4337c960db1e9a/examples/get_date_new.py#L354) มีเส้นทางสร้างข้อมูลตัวอย่างเมื่อทุก provider ล้มเหลว งานนี้ใช้ cache ราคาจริงของ Quant ที่ตรวจ calendar/hash แล้ว และหยุดเมื่อข้อมูลไม่ครบ

| ไฟล์ใน Quant | หน้าที่ |
|---|---|
| `quant_core/kronos_research.py` | สร้าง input เฉพาะอดีต, กรอง/จัดอันดับ, account สัดส่วนคงที่, simulation |
| `scripts/fetch_kronos_models.py` | ดาวน์โหลดเฉพาะ public model card/config/safetensors ตาม revision |
| `scripts/run_kronos_research.py` | ตรึง input/code/data/model hashes ก่อน inference แล้วประเมิน 18 กรณี |
| `scripts/predict_kronos_research.py` | โหลด weights ในเครื่อง สร้าง forecasts โดยไม่ได้อ่าน future prices |
| `scripts/validate_kronos_research.py` | สร้าง cash/positions/costs/risk และ signal plans ใหม่จากหลักฐาน ตรวจยอดตรงกัน |
| `scripts/validate_kronos_runtime.py` | เทียบผลโมเดลกับ numerical fixtures ของ upstream ที่ตรึง |
| `scripts/render_kronos_report.py` | สร้างกราฟ HTML และ Markdown จากผลที่บันทึก |

## ติดตั้งส่วนเสริม

รันจาก root ของ repository ใช้ Python 3.12 และ `uv` ที่มีอยู่ในเครื่อง แยกจาก `.venv` หลัก รุ่น dependencies ที่รันจริงเก็บใน [`requirements/kronos.lock`](../requirements/kronos.lock)

```sh
uv venv --python 3.12 .venv-kronos
uv pip install --python .venv-kronos/bin/python -r requirements/kronos.lock
.venv-kronos/bin/python scripts/fetch_kronos_models.py
```

คำสั่งสร้าง venv ใช้เมื่อติดตั้งครั้งแรก ไม่ต้องสร้างทับ environment ที่ใช้งานได้แล้ว การดาวน์โหลดใช้ Hugging Face public files ไม่ใช้ API key หรือบริการ inference แบบเสียเงิน หลังดาวน์โหลด predictor ตั้ง offline mode และรันในเครื่อง ค่าใช้จ่ายยังมีทรัพยากรเครื่อง/ไฟฟ้า/เครือข่ายของผู้ใช้

Weights อยู่ที่ `~/.vibe-trading/research/kronos-models/` นอก Git และมี `manifest.json` ตรวจ SHA256:

| Checkpoint | Revision |
|---|---|
| `NeoQuasar/Kronos-small` | `901c26c1332695a2a8f243eb2f37243a37bea320` |
| `NeoQuasar/Kronos-Tokenizer-base` | `0e0117387f39004a9016484a186a908917e22426` |

ถ้าต้องการ cache อื่น ใช้ `--directory /path/to/models` กับ fetch และ `--models /path/to/models` กับ prepare/predict/runtime validation ทดสอบแล้วเฉพาะ **CPU 4 threads บน macOS arm64**; lock นี้บันทึก environment ที่ใช้จริง ไม่ใช่หลักฐานว่าทุก OS/GPU ผ่านแล้ว

### ตรวจโมเดลจริงด้วย fixtures ของ upstream

ขั้นตอน clone ใช้ครั้งแรก ถ้ามี clone เดิมให้ตรวจ commit ก่อน ไม่ checkout ทับงานแก้ไขของตัวเอง

```sh
git clone https://github.com/shiyu-coder/Kronos.git "$HOME/.vibe-trading/research/vendor/Kronos"
git -C "$HOME/.vibe-trading/research/vendor/Kronos" checkout --detach 67b630e67f6a18c9e9be918d9b4337c960db1e9a
.venv-kronos/bin/python scripts/validate_kronos_runtime.py --directory /tmp/quant-kronos-runtime
```

ผลที่ทดสอบจริงผ่าน greedy prediction สองกรณี context 256/512 ด้วย relative tolerance `1e-5` ดู [runtime-validation.json](reports/kronos-concentration-2026/runtime-validation.json) เป็นการตรวจ numerical compatibility ไม่ใช่การตรวจว่าทำกำไร และไม่ได้รันทุก test ของ upstream

## ทำซ้ำการทดลอง

ส่วนบัญชี/กราฟใช้ `.venv` หลักและ dependencies ใน `requirements/backtest.txt` ส่วน browser QA ใช้ `requirements/test.lock` และ Chromium ตาม README หลัก

```sh
.venv/bin/python -m pip install -r requirements/backtest.txt
.venv/bin/python scripts/validate_kronos_research.py
.venv/bin/python scripts/render_kronos_report.py
```

**ข้อมูลที่ต้องมีเพิ่มจาก Git:** `~/.vibe-trading/research/recovery-risk-2026/prices.json.gz` และ `manifest.json` จากงาน ETF ก่อนหน้า รวมประวัติปี 2021–30 ต.ค. 2026 Git เก็บ input bundles/forecasts/ledgers/provenance ของรอบนี้ แต่ไม่ได้เก็บ market cache เต็มชุด การ clone Git อย่างเดียวจึงยังรัน account auditor เต็มชุดไม่ได้ ดู [วิธีเตรียม cache งานก่อน](reports/recovery-risk-2026/README.md#ทำซ้ำ) และใช้ snapshot เดิมที่ตรวจ hash ตรงกับ `frozen.json`

ข้อมูลที่ผู้ให้บริการดาวน์โหลดใหม่อาจแก้ย้อนหลัง ให้ใช้ directory ใหม่และประเมินเป็นงานใหม่ ห้ามเปลี่ยน hash ของหลักฐานเดิมให้ validator ผ่าน งานชุดใหม่ไม่ต้องเหมือนกำไรชุดเก่าและไม่กลายเป็น unseen test

```sh
# เก็บผลใหม่แยก ไม่เขียนทับรอบที่เผยแพร่แล้ว
.venv/bin/python scripts/run_kronos_research.py --phase prepare --directory /tmp/quant-kronos-reproduction
.venv-kronos/bin/python scripts/predict_kronos_research.py --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/run_kronos_research.py --phase evaluate --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/validate_kronos_research.py --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/render_kronos_report.py --directory /tmp/quant-kronos-reproduction
```

หากใช้ price cache อื่น ให้ส่ง `--cache /path/to/cache` ให้ prepare/evaluate/validate ด้วย Predictor อ่านเฉพาะ input bundle ที่ prepare ตัดจากอดีต ไม่อ่าน cache เต็มชุด ไม่ดึงราคาจาก provider ระหว่าง inference

## ผลรอบแรกและสิ่งที่เรียนรู้

49 วันตัดสินใจ × 5 ETF = 245 forecasts ใช้ CPU inference รวม 23.28 วินาที ไม่รวมโหลด weights ใช้ seed `123 + YYYYMMDD`, temperature 1, top_p 0.9 และ 3 paths ตาม [protocol ที่ตรึง](kronos-research-protocol.md) ทดลอง 3 วิธี × 3 สัดส่วนเงิน × 2 ระดับต้นทุนบนบัญชีทุน 10 ล้านบาทต่อกรณี

| Kronos เลือกหนึ่ง ETF | กำไรสุทธิ 10 เดือน | เฉลี่ย/เดือน | เดือนถึง 250,000 | Adverse drawdown |
|---|---:|---:|---:|---:|
| ใช้ทุน 50% | 972,590.60 บาท | 97,259.06 บาท | 2/10 | 776,651.60 บาท |
| ใช้ทุน 75% | 1,056,196.54 บาท | 105,619.65 บาท | 4/10 | 1,018,092.98 บาท |
| ใช้ทุน 99% | 568,623.96 บาท | 56,862.40 บาท | 1/10 | 1,149,379.53 บาท |

50% ผ่านกรอบขาดทุนในต้นทุน base ของประวัติชุดนี้ แต่เมื่อ fee/slippage เพิ่มเท่าตัวเหลือกำไร 235,949.65 บาท และ drawdown 1,001,908.14 บาท จึงยังไม่เลือกใช้เงินจริง ส่วน 75%/99% เกินกรอบและถูก hard halt การลงเงินมากขึ้นจึงไม่ได้เพิ่มกำไรเป็นเส้นตรง

ข้อจำกัดที่พบจริง:

- MAE ของผลตอบแทนที่พยากรณ์สูงกว่าวิธีใช้ราคาปิดล่าสุดคงเดิมทั้ง 5 ETF โมเดลทำงานได้ แต่ยังไม่พิสูจน์ว่าราคาที่คาดแม่นกว่า benchmark ง่าย ๆ
- มี predicted OHLC ที่เรียงผิดนิยาม 67 จาก 1,225 แท่ง เก็บผลดิบไว้ครบและใช้เฉพาะ predicted close จึงยังไม่เหมาะนำ predicted high/low ไปกำหนด stop โดยตรง
- 3 paths ที่เฉลี่ยไม่ใช่ความน่าจะเป็นที่ calibrate แล้ว และ forecast windows ซ้อนกัน ผล 245 ชุดไม่ได้เป็น 245 การทดลองอิสระ
- ปี 2026 เคยเห็นผลจากการทดลองก่อนหน้าทั้งหมด จึงเป็น diagnostic; weights เผยแพร่ก่อนปี 2026 ตาม metadata แต่ไม่ได้ตรวจ training corpus ทั้งหมดอย่างอิสระ
- หัก fee/slippage สมมติอย่างละ 0.05% ต่อขาและ opex 5,000 บาท/เดือนแล้ว ใช้ FX 35 คงที่ ไม่รวมภาษี, FX จริง, order-book impact, default, downtime และ settlement ไม่มีถอนใช้/เติมเงิน/ส่งคำสั่งเงินจริง
- เป้าเกือบเต็มทุน 99% ยังกันค่าเดินระบบและ buffer 50,000 บาท ความเสียหายจาก gap สามารถเกิน 1 ล้านบาทได้แม้มี stop

## สิ่งที่ต่อยอดได้จากโครงสร้างนี้

1. **เปรียบเทียบ signal บน Crypto** — ส่งแท่ง BTC/ETH เข้า predictor เดิม แล้วเปรียบเทียบกับ momentum/ราคาคงเดิมบนช่วงเวลาที่กำหนดล่วงหน้า ต้องมีข้อมูลครบและต้นทุน/funding ตามตลาด ไม่ถือว่าผล ETF ใช้แทนได้
2. **ลด turnover และทดสอบความเชื่อมั่นของสัญญาณ** — วัดว่า forecast ขนาดใดพอครอบคลุมต้นทุน ใช้ช่วงพัฒนากำหนดกติกาแล้วเก็บช่วงทดสอบใหม่แยก ไม่ปรับ threshold หลังเห็นกำไรของชุดทดสอบ
3. **ทำ shadow signal ให้ Hummingbot** — บันทึกสัญญาณเทียบกับราคาจริงโดยยังไม่ส่งคำสั่ง จากนั้นจึงทดสอบ stale-data checks, mapping คู่เงิน, quantities, fills และ risk budget ก่อนพิจารณา executor
4. **Fine-tune สำหรับตลาด/กรอบเวลาเฉพาะ** — upstream มีโค้ดรองรับ แต่ต้องแยก training/validation/test ตามเวลาและประเมินต้นทุนเครื่อง งานรอบนี้ยังไม่ได้ฝึกเพิ่มเติม

แหล่งอธิบายโมเดล: [upstream repository](https://github.com/shiyu-coder/Kronos), [paper](https://arxiv.org/abs/2508.02739), [model card](https://huggingface.co/NeoQuasar/Kronos-small) ส่วนผลกำไรในเอกสารนี้เป็นผลจำลองของ Quant ไม่ใช่คำกล่าวอ้างจาก paper
