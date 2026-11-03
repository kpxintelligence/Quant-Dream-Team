# กลยุทธ์ ETF ใน Quant: ใช้อะไรและหาเงินอย่างไร

รอบ Kronos/Vibe ก่อนหน้าใช้ ETF อยู่แล้ว รอบนี้เพิ่ม **19 กอง / 8 วิธี / สัดส่วนลงทุน 50%, 75%, 99%** เพื่อทดสอบว่ากฎ ETF แบบอื่นตอบโจทย์ทุน 10 ล้านบาท กำไร 250,000 บาททุกเดือน ภายใต้ drawdown 1 ล้านบาทได้หรือไม่

## ผลที่ต้องอ่านก่อนใช้งาน

**ไม่มีแบบใดผ่านเป้ากำไรทุกเดือนและกรอบความเสี่ยงที่ต้นทุนทั้งสองระดับในปี 2026** ตัวที่คัดจากปี 2022–2025 คือ Multi-asset momentum 126 sessions / top-2 / cap 50% แต่ ม.ค.–ต.ค. 2026 ขาดทุน 216,330.12 บาท และ adverse DD 1,018,649.71 บาท จน hard halt

ตัวเด่นเมื่อเลือกหลังเห็นปี 2026 คือ **Sector momentum 63 sessions / top-3 / cap 99%** กำไรรวม 1,204,585.96 บาท เฉลี่ย 120,458.60 บาท/เดือน ถึง 250,000 บาท 3/10 เดือน adverse DD 724,869.86 บาท ต้นทุนเท่าตัวเหลือเฉลี่ย 94,791.81 บาท/เดือน และ DD 805,618.78 บาท แต่ตัวนี้ **ไม่ผ่านช่วงพัฒนา 2022–2025** จึงไม่เปลี่ยนตัวเลือกย้อนหลังแล้วอ้างว่าเป็นกลยุทธ์ที่ยืนยันแล้ว

[รายงานพร้อมกราฟและผลทั้ง 24 แบบ](reports/etf-strategies-2026/index.html) · [กติกาที่ตรึง](etf-research-protocol.md)

## ETF แต่ละกลุ่มทำหน้าที่อะไร

| กลุ่ม | กองที่ใช้ | ที่มาของผลตอบแทน/บทบาท |
|---|---|---|
| ตลาดหุ้นหลัก | SPY, QQQ, IWM | มูลค่าและผลตอบแทนหุ้นในดัชนีที่กองถือ |
| 11 กลุ่มอุตสาหกรรม | XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY | เลือกกลุ่มที่มีแนวโน้มแข็งแรงจากหุ้นสหรัฐ; ความเสี่ยงหลายกลุ่มอาจเกิดพร้อมกัน |
| สินทรัพย์อื่น | GLD, TLT, DBC | ทอง พันธบัตรรัฐบาลระยะยาว และสินค้าโภคภัณฑ์ ตาม exposure ของแต่ละกอง |
| ส่วนพักเงิน | SGOV | Exposure ตั๋วเงินคลังสหรัฐอายุสั้น; ยังมีความเสี่ยงตลาด/ค่าเงิน |
| กองเน้นรายได้ | JEPI | ผู้จัดการกองผสมหุ้นขนาดใหญ่กับ options overlay เพื่อมุ่งสร้างรายได้ ไม่ได้รับประกันเงินจ่ายหรือกำไร |

แหล่งอธิบายกอง: [State Street sector ETFs](https://www.ssga.com/us/en/individual/capabilities/equities/sector-investing/select-sector-etfs), [iShares SGOV](https://www.ishares.com/us/products/314116/ishares-0-3-month-treasury-bond-etf), [JPMorgan JEPI](https://am.jpmorgan.com/us/en/asset-management/adv/investment-strategies/etf-investing/investment-ideas/why-invest-in-equity-premium-income-etf-jepi/)

ผลรอบนี้ใช้ราคาปรับ dividend/split เป็น **total return** ไม่ใช่บัญชีจำนวนหุ้นกับเงินจ่ายจริง ห้ามนำ yield ของกองมาบวกกำไรนี้ซ้ำ และกำไรเฉลี่ยไม่ได้หมายถึงเงินที่ถอนเข้าใช้จริงทุกเดือน

## ตัวอย่างการทำงานของ sector rotation

```mermaid
flowchart TD
    D[ข้อมูล 11 กลุ่มอุตสาหกรรมที่ปิดแล้ว] --> M[วัด momentum 63 หรือ 126 sessions]
    M --> T[ต้องมากกว่า SGOV และ 0 พร้อมอยู่เหนือ SMA200]
    T --> R[เรียงอันดับ เลือก 1 หรือ 3 กอง]
    R --> V[คุมความผันผวนตะกร้าและย้ายส่วนที่เหลือไป SGOV]
    V --> B[จำกัดทุน 50 / 75 / 99 เปอร์เซ็นต์หลังต้นทุน]
    B --> O[ซื้อที่ open ถัดไป ตรวจ risk ทุกวัน]
    O --> E[หลุด trend ให้ย้ายไป SGOV / แตะ risk ให้พักหรือหยุด]
    E --> P[ปิดสิ้นเดือน รับรู้กำไร หักค่าเดินระบบ]
    P --> A[ตรวจบัญชีและแผนสัญญาณจากสูตรแยก]
```

กำไรเกิดจาก ETF ที่เลือกมีผลตอบแทนเป็นบวกมากพอชดเชยการขาดทุน ค่า fee/slippage และค่าเดินระบบ ไม่ได้เกิดจากการสลับกองเอง หากซื้อกลุ่มที่แข็งแรงช้าแล้วราคากลับตัว หรือเกิดช่วงแกว่งตัว กฎนี้อาจขาดทุนและขาย/ซื้อบ่อย

เลือกน้ำหนักเดือนละครั้ง ตรวจหลุด SMA200 รายวัน ใช้ volatility ที่รู้ก่อนวันซื้อ ไม่มีการเลือกกองจากราคาปิดของวันที่สั่งซื้อแล้วสมมติว่าได้ราคาเปิดวันเดียวกัน สัดส่วน 99% เป็นเพดาน ไม่ใช่ถือหุ้นเสี่ยง 99% ตลอดเวลา เพราะมี SGOV, vol scaling, cash reserve และ risk stop

## ติดตั้งและรัน

ใช้ optional research environment ของโครงการที่มี `requirements/backtest.txt` แยกจากระบบเงินจริง ไม่ต้องใช้ API key หรือ LLM ในการทดลองรอบนี้

```sh
python3 -m venv .venv-research
.venv-research/bin/python -m pip install -r requirements/backtest.txt

# ตรวจ ledger ที่เก็บไว้: ต้องมี cache ที่ hash ตรงกับ input-manifest
.venv-research/bin/python scripts/validate_etf_research.py

# เปิดรายงานที่บันทึกแล้วได้โดยไม่ต้องโหลด cache/โมเดล
open docs/reports/etf-strategies-2026/index.html
```

ต้องมี snapshot เดิมของหก ETF ที่ `~/.vibe-trading/research/recovery-risk-2026/` ตาม [คู่มือ Kronos](kronos-integration.md#ทำซ้ำการทดลอง) และ cache ใหม่ที่ `~/.vibe-trading/research/etf-strategies-2026/` Git ไม่เก็บ market cache เต็มชุด บนเครื่องใหม่ที่ดึงราคาปัจจุบันอาจได้ข้อมูลปรับปรุงซึ่ง hash ต่างจากรายงานนี้

เริ่มการทดลองใหม่ใน directory/cache ใหม่เพื่อไม่ทับหลักฐาน:

```sh
.venv-research/bin/python scripts/run_etf_research.py --phase prepare --directory /tmp/quant-etf-new
.venv-research/bin/python scripts/fetch_etf_history.py --directory /tmp/quant-etf-new --cache /tmp/quant-etf-prices
.venv-research/bin/python scripts/run_etf_research.py --phase develop --directory /tmp/quant-etf-new --cache /tmp/quant-etf-prices
.venv-research/bin/python scripts/run_etf_research.py --phase evaluate --directory /tmp/quant-etf-new --cache /tmp/quant-etf-prices
.venv-research/bin/python scripts/validate_etf_research.py --directory /tmp/quant-etf-new --cache /tmp/quant-etf-prices
```

การตรวจข้อมูลยอม roundoff OHLC 1e-12 relative และเก็บราคาเดิมไว้ ไม่มีการเติมแท่งหรือ clamp ราคาเพื่อทำให้ผลดูดี เก็บ preflight แรกที่หยุดจากสองแท่ง warmup ของ cache เดิมและเหตุผลแก้ไขไว้ด้วย

## ความหมายของผลผ่าน

ปี 2022–2025 เป็นบัญชีต่อเนื่อง เริ่มทุนครั้งเดียว; ปี 2026 เริ่มบัญชีใหม่เพื่อเปรียบเทียบ เป็น diagnostic ที่เคยเห็นช่วงเวลาแล้ว ไม่ใช่ผลต่อเนื่องห้าปีของบัญชีเดียวและไม่ใช่ unseen validation ค่าเฉลี่ย/กำไรบวกในบางช่วงยังไม่ผ่านเป้าเดือนละ 250,000 บาท

ต้นทุนสมมติ fee/slippage อย่างละ 0.05% ต่อขา และทดสอบเท่าตัว ค่าเดินระบบ 5,000 บาท/เดือน FX คงที่ 35 ไม่มีภาษี/FX จริง/order-book impact/default/downtime/settlement/การถอนใช้ Stop ไม่รับประกันว่าจะขายทันก่อนเกิน 1 ล้านบาท ไม่มีการเปิดเงินจริงหรือเชื่อมคำสั่งเข้ากับ Hummingbot จากงานนี้
