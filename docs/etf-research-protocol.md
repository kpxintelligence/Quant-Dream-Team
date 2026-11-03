# ทดลองกลยุทธ์ ETF เพิ่มจาก Kronos

โจทย์: ทุนจำลอง 10 ล้านบาท กำไรสุทธิ 250,000 บาท **ทุกเดือน** และ drawdown ไม่เกินทั้ง 1 ล้านบาท/10% รอบก่อนใช้ ETF อยู่แล้ว แต่จำกัดการเลือกด้วย Kronos รอบนี้เปลี่ยนกฎและเพิ่ม universe โดยไม่ใช้ LLM หรือ forecast ใหม่

## ชุดทดลองที่กำหนดก่อนคำนวณ

ใช้ ETF สหรัฐ 19 กอง: SPY, QQQ, GLD, TLT, DBC, SGOV จาก snapshot เดิม; เพิ่ม IWM, JEPI และ sector SPDR ทั้ง 11: XLB, XLC, XLE, XLF, XLI, XLK, XLP, XLRE, XLU, XLV, XLY ไม่มี leveraged/inverse ETF

8 วิธี × exposure cap 50/75/99% = 24 configurations ทดสอบต้นทุนสองระดับรวม 48 บัญชีต่อช่วง แต่ละบัญชีใช้ทุน 10 ล้านบาทแยกกัน ไม่บวกกำไรข้ามบัญชี

1. **SPY**: เป้าหมายถือ SPY ภายใต้ risk controller และ cap เป็น benchmark ที่ใช้กฎเสี่ยง/ต้นทุนเดียวกัน ไม่ใช่ buy-and-hold ที่ไม่จำกัด drawdown
2. **JEPI**: เป้าหมายถือ JEPI ภายใต้กฎเดียวกัน ใช้ total return ไม่แยกเงินจ่ายจริง; การจ่ายเงินไม่ได้เท่ากับกำไรสุทธิ
3. **พอร์ตผสม**: น้ำหนักตั้งต้น SPY 40%, QQQ 20%, GLD 20%, TLT 20%; ส่วนที่ราคาปิดไม่เหนือ SMA200 ย้ายไป SGOV
4. **Multi-asset rotation**: SPY/QQQ/IWM/GLD/TLT/DBC ใช้ momentum 126 sessions เลือกอันดับสูงสุด 2 ตัว
5.–8. **Sector rotation**: 11 sectors ใช้ momentum 63/126 sessions × เลือกอันดับ 1/3 ตัว

Rotation ต้องมี momentum มากกว่าทั้ง 0 และ SGOV และ previous close >SMA200 จัดอันดับแบบ deterministic (score มากก่อน แล้ว ticker) แบ่งเท่ากันตามจำนวนเป้าหมาย ตัวที่ขาดให้ SGOV ไม่เพิ่มน้ำหนักตัวที่เหลือ

พอร์ตผสม/rotation คำนวณผลตอบแทนย้อนหลัง 20 sessions ของตะกร้าที่เสนอ เพื่อคุม volatility ที่ 15% ต่อปี ถ้าสูงกว่านี้ลดน้ำหนักส่วนเสี่ยงแล้วให้ SGOV ส่วนที่เหลือ ไม่เพิ่ม leverage ไม่ใช่การรับประกัน volatility อนาคต

## เวลาและการส่งคำสั่งจำลอง

- เลือก/ปรับน้ำหนักหลักเดือนละครั้ง ใช้ราคาปิดถึงวันก่อนหน้า ส่งที่ open ของวันซื้อขายแรกในเดือน
- ตรวจ SMA200 ของเป้าหมายที่ถือทุกวันสำหรับพอร์ตผสม/rotation ถ้าหลุดให้ย้ายส่วนนั้นไป SGOV ที่ open ถัดไป ไม่หาตัวแทน/กลับเข้าก่อนเดือนใหม่ SPY/JEPI benchmark ไม่ใช้ตัวกรองนี้
- Exposure cap ใช้ 50/75/99% ของ equity หลังหักต้นทุน จำกัดเงินสำรองค่าเดินระบบและเงินเผื่อ 50,000 บาท ไม่มีการกู้ การลดขนาดเมื่อ cap ถูกทะลุยังตรวจทุก open
- ใช้ recovery risk controller เดิม: daily loss 200,000 บาทหรือ 2% (ตัวที่ต่ำกว่า), soft DD 800,000 บาท, พัก 5 sessions แล้วกลับตามกฎเดิม; hard DD 1 ล้านบาทหยุดตลอดบัญชี สถานะ/HWM ไม่ reset ข้ามเดือนหรือปี
- ประเมินราคา open/close และ intraday-low adverse equity การขายหลังตรวจสัญญาณมี slippage/gap ได้ ไม่สมมติขายทันที่ราคาก่อนกระโดด
- ปิดสถานะสิ้นเดือนเพื่อรับรู้กำไร หัก opex 5,000 บาท แล้วเข้าตามสัญญาณเมื่อเดือนใหม่ ค่าใช้จ่ายดังกล่าวรวมในผล ไม่ถอนใช้หรือเติมทุน

## ข้อมูลและการเลือก

- ข้อมูล 2021 สำหรับ warmup; ปี **2022–2025 เป็นบัญชีต่อเนื่อง 48 เดือน** เริ่มทุนครั้งเดียวต่อ configuration
- ตรึง source/protocol/universe/parameter list ก่อน fetch และประเมิน; source raw ทุกไฟล์เก็บ SHA256/provenance ตรวจ OHLCV และปฏิทิน XNYS ครบ แถวหาย/ซ้ำ/ค่าผิดให้หยุด ไม่มีแท่งสังเคราะห์
- 6 ETF เดิมไม่ถูกแก้/ดาวน์โหลดทับ เพิ่มเฉพาะ 13 กองใหม่เทียบ calendar เดียวกัน การปรับ dividend/split ใช้ adjusted total-return units ย้อนหลัง ไม่ใช่ share/dividend ledger จริง ข้อมูลนี้อาจถูกผู้ให้บริการปรับแก้ได้
- ตัวตรวจ OHLC ที่ปรับแล้วใช้ relative tolerance 1e-12 สำหรับ roundoff ระดับเครื่อง และบันทึกแถวที่อยู่ใน tolerance โดยไม่แก้ราคา เหตุผล: preflight แรกพบสองแถว warmup จาก cache เดิมคลาดประมาณ 1e-16 relative; เก็บ freeze/error เดิมและตรึงใหม่ก่อนคำนวณกลยุทธ์ ไม่เปลี่ยนพารามิเตอร์ลงทุน
- คัดจาก 2022–2025 เท่านั้น ต้องกำไรรวมบวกและผ่าน risk ทั้งสองต้นทุน เรียงตามจำนวนเดือนถึงเป้าที่แย่กว่าระหว่างสองต้นทุน, กำไรรวมที่แย่กว่า, ID หากไม่มีตัวผ่าน เลือก CASH และแสดงตัวอันดับสูงสุดเป็น diagnostic แยก
- ตรึง selection+hash ก่อนประเมิน **ม.ค.–ต.ค. 2026** เป็นบัญชีใหม่เริ่ม 10 ล้านบาทเพื่อเทียบงานเดิม ไม่ใช่การต่อกำไร 2022–2025 และไม่ใช่ unseen เพราะช่วงนี้เคยดูในการวิจัยอื่นแล้ว ไม่ปรับกฎตามผลรอบนี้
- แสดงทุก configuration ที่ 2026 เพื่อเห็นความไวต่อสัดส่วน แต่ไม่เปลี่ยนตัวเลือกจากอันดับกำไรปี 2026; ตัวเด่นที่เลือกหลังเห็นผลต้องระบุว่า retrospective

## ต้นทุน หลักฐาน และเกณฑ์ผ่าน

Fee/slippage base อย่างละ 0.05% ต่อขา; stress อย่างละ 0.10%; FX 35 บาท/USD คงที่ ผลราคากองสะท้อนค่าใช้จ่ายกองทุนอยู่แล้ว ไม่หัก expense ratio ซ้ำ ไม่รวมภาษี/FX จริง/order-book impact/default/downtime/settlement

ผ่านเป้าก็ต่อเมื่อเดือนที่ทดสอบทั้งหมดมีทั้ง equity P&L และ realized net ≥250,000 บาท และผ่าน DD ทั้งสองต้นทุน แสดง gap snapshot stress 10/20/50/100% แยกจากผลประวัติ กรอบ DD จากอดีตไม่รับประกันอนาคต

ทุกบัญชีผ่าน independent ledger replay; ตรวจแผนสัญญาณจากสูตรแยก ไม่ใช้ผล LLM อ้างกำไร เก็บ hashes/checks ทุกบัญชี และ full ledgers ของ candidate ที่ตรึงกับ SPY99/JEPI99 ในปี 2026 เพื่อควบคุมขนาด Git; บัญชีอื่นสร้างใหม่ได้จาก code/data ที่ตรึง

แหล่งข้อมูลโครงสร้างกอง: [State Street sectors](https://www.ssga.com/us/en/individual/capabilities/equities/sector-investing/select-sector-etfs), [JPMorgan JEPI](https://am.jpmorgan.com/us/en/asset-management/adv/investment-strategies/etf-investing/investment-ideas/why-invest-in-equity-premium-income-etf-jepi/), [iShares SGOV](https://www.ishares.com/us/products/314116/ishares-0-3-month-treasury-bond-etf) ใช้อธิบายประเภทกอง ไม่อ้างว่าผู้จัดการกองรับรองกลยุทธ์นี้
