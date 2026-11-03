# ทดลองทุน 50 ล้านบาทใน Quant

เป้าหมายใหม่คือ **กำไรสุทธิสูงสุดในชุดที่ทดสอบ ภายใต้ขอบเขตความเสี่ยง** ไม่ใช่การบังคับให้ทุกเดือนบวก250,000บาท และไม่ใช่การอนุมัติเงินจริง

ยังใช้วงเงินขาดทุนจากยอดสูงสุด1ล้านบาทเดิม จึงคิดเป็น2%ของทุน50ล้าน ไม่ได้ขยายวงเงินเป็น5ล้านเพียงเพราะทุนเพิ่ม การทดสอบนี้ไม่ได้เปลี่ยนconfigของGrowth/Hummingbot/Alpacaหรือเปิดlive budget

[รายงานพร้อมกราฟ](reports/capital-50m-liquidity-2026/index.html) · [สรุปผลบนGitHub](reports/capital-50m-liquidity-2026/README.md) · [กติกาที่ตรึง](capital-liquidity-research-protocol.md)

## กลไกหาเงิน

1. ETFเสี่ยง เช่นSPY/QQQ/GLD/TLTหรือsectorETF สร้างผลตอบแทนจากสินทรัพย์ที่กองถือ กฎtrend/momentumเลือกน้ำหนักจากข้อมูลแท่งที่ปิดแล้ว ไม่รู้ราคาวันถัดไป
2. สัดส่วนที่ไม่ใช้กับETFเสี่ยงพักในSGOV ซึ่งถือexposureตั๋วเงินคลังสหรัฐระยะสั้น ตาม [ข้อมูลiShares](https://www.ishares.com/us/products/314116/ishares-0-3-month-treasury-bond-etf) ไม่ใช่เงินฝากเงินบาทและมีความเสี่ยงFX
3. ส่วนที่เกินเพดานสภาพคล่องถือUSD cash สมมติผลตอบแทนเงินสด0% ไม่เติมดอกเบี้ยสมมติ
4. เปรียบเทียบถือข้ามเดือนกับขายทั้งหมดทุกสิ้นเดือน เพื่อวัดต้นทุนขายแล้วซื้อกลับ กำไรมูลค่าพอร์ตกับกำไรrealizedแสดงแยกกัน
5. คัดกลยุทธ์ด้วยกำไรสุทธิหลังfee/slippage/ค่าเดินระบบ และต้องผ่านrisk/capacityทั้งต้นทุนปกติและเท่าตัวก่อน ไม่มีการเอากำไรของหลายบัญชีมาบวกเข้าทุนก้อนเดียว

```mermaid
flowchart TD
    A[19 ETFs: ข้อมูลที่ปิดแล้ว] --> B[สัญญาณ trend / momentum]
    B --> C[แบ่ง risky sleeve 10/25/50/75/99%]
    C --> D[ส่วนที่เหลือตั้งเป้า SGOV]
    D --> E[จำกัดถือครองด้วย ADV20 วันก่อนหน้า]
    E --> F[ซื้อไม่ได้ เก็บเป็น USD cash]
    E --> G[คำนวณคำสั่งหลังต้นทุนและเงินสำรอง]
    G --> H[ตรวจ daily stop / drawdown / gap]
    H --> I[ถือข้ามเดือน หรือปิดสิ้นเดือน]
    I --> J[ตรวจบัญชีและจัดอันดับ net profit]
```

## วิธีคัดและสิ่งที่ผลนี้ยังพิสูจน์ไม่ได้

ใช้บัญชีต่อเนื่อง2022–2025คัดก่อน แล้วเปิดผล2026ที่เคยเห็นแล้วจากงานก่อน ไม่ใช่holdoutใหม่ ผลปี2026แสดง10เดือนครบถึง30ตุลาคม ไม่ annualize และไม่ถือว่ากำไรเฉลี่ยคือเงินถอนทุกเดือน

รอบแรก186บัญชีdevelopmentไม่มีผู้ผ่านเพราะบางคำสั่งSGOVใหญ่กว่าสภาพคล่องอดีต จึงเพิ่มกติกาจำกัดinventoryด้วย0.9%ของADVย้อนหลัง20วันแล้วเก็บเงินส่วนเกินเป็นcash ทดสอบใหม่372บัญชี เปิดเผย [ผลรอบแรก](reports/capital-50m-2026/README.md) ไว้ ไม่ลบข้อมูลที่ไม่ผ่านหรือผ่อนเพดานrisk

งานนี้เป็นETF engineแบบกฎตายตัว ไม่เรียกKronos/Vibeใหม่หรือรวมกำไรCrypto/DeFi/Hummingbot บทบาทAgentวิจัยเสนอสมมติฐานได้ แต่บัญชี deterministic และauditorเป็นผู้ตรวจผล ไม่มีการโหวตของLLMที่รับประกันกำไร

## ติดตั้งและดูรายงาน

```sh
python3 -m venv .venv-research
.venv-research/bin/python -m pip install -r requirements/backtest.txt

# เปิดรายงานที่บันทึกไว้ ไม่ต้องมี market cache หรือ API key
open docs/reports/capital-50m-liquidity-2026/index.html

# สร้างกราฟ/HTMLใหม่จากผลที่บันทึกแล้ว
.venv-research/bin/python scripts/render_capital_report.py

# ตรวจ ledger ด้วยข้อมูลต้นทาง ต้องมี cache ที่ hash ตรงกัน
.venv-research/bin/python scripts/validate_capital_liquidity_research.py
```

ใช้cache19ETFที่ `~/.vibe-trading/research/etf-strategies-2026/` ตาม [วิธีเตรียมข้อมูลETF](etf-strategies.md#ติดตั้งและรัน) ข้อมูลเต็มอยู่นอกGit บนเครื่องใหม่ต้องมีsnapshotเดิมเพื่อยืนยันhashเดียวกัน ดึงข้อมูลราคาที่ถูกปรับปรุงภายหลังแล้วอาจไม่ให้ผลตรงรายงาน ห้ามเปลี่ยนhashเดิมให้ผ่านโดยไม่เปิดstudyใหม่

รันใหม่ด้วยค่าเดิมในdirectoryใหม่:

```sh
.venv-research/bin/python scripts/run_capital_liquidity_research.py --phase prepare --directory /tmp/quant-capital-repeat
.venv-research/bin/python scripts/run_capital_liquidity_research.py --phase develop --directory /tmp/quant-capital-repeat
.venv-research/bin/python scripts/run_capital_liquidity_research.py --phase evaluate --directory /tmp/quant-capital-repeat
.venv-research/bin/python scripts/validate_capital_liquidity_research.py --directory /tmp/quant-capital-repeat
```

ค่าเริ่มต้นทุน50ล้าน fixed FX35 ค่าใช้จ่าย5,000บาท/เดือน DD1ล้าน CLI `--loss-budget-thb` เปลี่ยนได้เฉพาะตอนprepareของstudyใหม่ ไม่แก้ผลที่freezeแล้ว และไม่ถือเป็นสิทธิเปิดเงินจริง

## ไฟล์หลัก

| ไฟล์ | หน้าที่ |
|---|---|
| `quant_core/capital_research.py` | บัญชีทุนแปรผัน risk controllerแบบabsolute cap, carry/monthly และprofit-first selection |
| `quant_core/capital_liquidity_research.py` | จำกัดจำนวนหน่วยด้วยpriorADV และเก็บเงินที่ลงไม่ได้เป็นcash |
| `scripts/run_capital_liquidity_research.py` | freeze source/data, develop, freeze selection, evaluate; ห้ามเขียนทับหลักฐาน |
| `scripts/validate_capital_research.py` | สร้างsignal/ADVซ้ำและreplayเงินสด หน่วยถือครอง ต้นทุน เดือนและdrawdown |
| `scripts/validate_capital_liquidity_research.py` | ตรวจจำนวนหน่วยที่clipตามADVและscaleจากสูตรแยก |
| `scripts/render_capital_report.py` | สร้างกราฟ/ตารางจากJSON ไม่ตัดสินใจเทรด |
| `tests/test_capital_research.py` | ทดสอบmonthlyMTM/realized, fixedopex, absolute limits, future independence, liquidity/corruptledger |

## จากงานวิจัยไปสู่การใช้ทุนจริง

ยังไม่มีหลักฐานว่าระบบรักษาDDเงินบาทจริงหรือทำกำไรสูงสุดในอนาคตได้ งานถัดไปที่เปลี่ยนความน่าเชื่อถือของผลคือบัญชีรวมUSD/THBและราคาhedgeจริง, ภาษี/ค่าบริการตามบัญชีผู้ใช้, broker paper fillsกับขนาดคำสั่งจริง และforward periodที่ยังไม่เคยใช้ปรับกลยุทธ์

เงิน50ล้านในUSDหากUSDอ่อนลง2%กระทบราว1ล้านบาท แม้ETFไม่ตก จึงไม่อาจเรียกผลย้อนหลังที่ตรึงFXว่าเป็นการรักษาเงินต้นเงินบาทสำเร็จ ต้องคงเรื่องนี้อยู่ในงบความเสี่ยงเดียวกับการเทรด ไม่ใช้leverageหรือเพิ่มวงเงินขาดทุนเพื่อให้ตัวเลขกำไรดูสูงขึ้น
