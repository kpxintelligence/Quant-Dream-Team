# Kronos กับการใช้กลยุทธ์เดียว: ตรึงวิธีทดลองก่อนดูผล

โจทย์: ทุน 10 ล้านบาท กำไรสุทธิ 250,000 บาททุกเดือน และ drawdown ไม่เกิน 1 ล้านบาท/10% ใช้ข้อมูล ETF เดิม 2021–ต.ค. 2026 ที่มี hash ตรวจสอบได้ ไม่มีเงินจริง/การถอนเงินหรือเพิ่ม live budget

## โมเดลและข้อมูล

- ใช้โค้ด inference จาก [shiyu-coder/Kronos](https://github.com/shiyu-coder/Kronos) commit `67b630e67f6a18c9e9be918d9b4337c960db1e9a` ที่ vendored ในโครงการ พร้อม MIT license/provenance ไม่ใช้ตัวอย่าง downloader ที่ fallback เป็นข้อมูลสังเคราะห์
- `NeoQuasar/Kronos-small` revision `901c26c1332695a2a8f243eb2f37243a37bea320` และ tokenizer-base revision `0e0117387f39004a9016484a186a908917e22426` (Hugging Face ระบุ lastModified 9 ก.ย. 2025) ดาวน์โหลดไฟล์ safetensors แล้วรันในเครื่อง ไม่ใช้ paid inference API
- อ่าน OHLCV ย้อนหลัง 128 sessions ที่ปิดแล้ว ทำนาย 5 sessions ถัดไปสำหรับ SPY, QQQ, GLD, TLT, DBC ไม่มีราคาหลังจุดตัดใน input ใช้วันซื้อขายใน calendar เป็น future timestamps เท่านั้น
- ค่าตรึง: CPU, 4 threads, temperature 1, top_p 0.9, top_k 0, sample_count 3; seed 123 + วันที่ตัดสินใจ (YYYYMMDD) เฉลี่ย 3 paths ตาม upstream API ไม่เรียกค่าเฉลี่ยหรือสัดส่วน path ว่า probability ที่ปรับเทียบแล้ว
- ใช้ adjusted total-return OHLC และ volume จาก cache; upstream ประมาณ amount = volume × ค่าเฉลี่ย OHLC ไม่ใช่มูลค่าซื้อขายจริงที่ exchange รายงาน
- สร้าง forecast ต้นสัปดาห์และต้นเดือน ก่อน open จากข้อมูลถึง close ก่อนหน้า มีผลจนถึง forecast ถัดไป เปรียบเทียบ predicted close ขั้นที่ 5 กับ close ก่อนหน้า
- ใช้เฉพาะ predicted close ที่เป็นบวก/finite ในกฎเข้า ไม่ใช้ predicted high/low เป็น stop หาก OHLC ไม่เรียงตามนิยาม ให้รายงานจำนวนดังกล่าวโดยไม่แอบแก้ forecast
- ปี 2026 ทุกเดือนเคยเห็นข้อมูล/ผลกลยุทธ์อื่นมาแล้ว จึงเป็น diagnostic ทั้งหมด ไม่อ้างว่าเป็น unseen test หรือ forward paper การเผยแพร่ weights ก่อนปี 2026 ลดข้อสงสัยเรื่องข้อมูลปีนี้ใน checkpoint แต่ไม่ใช่การตรวจสอบ training corpus อย่างอิสระ

## เปรียบเทียบที่ต้องรันทั้งหมด

ใช้ทุนทั้งก้อนในหนึ่งบัญชีต่อกรณี ไม่แบ่งให้หลายบอท เปรียบเทียบสัดส่วน ETF **50%, 75%, 99%** ของ equity โดย 99% เป็นเป้าเกือบเต็มทุนที่อาจถูกลดเพิ่มเติมเพื่อกัน opex/buffer ห้ามเรียกว่าเสี่ยงเพียง 1% ไม่รวม leverage

1. **Momentum เดิม:** `etf-252-1` อัปเดต ETF เดือนละครั้ง คงสัดส่วนสินทรัพย์ที่ผ่าน volatility target กับ SGOV เดิม แต่ normalize ตะกร้าให้รวม 100% ของส่วนลงทุน
2. **Momentum + Kronos gate:** สัดส่วน/ETF เดิม ยอมถือส่วน ETF เสี่ยงเฉพาะเมื่อ forecast >0.20% ส่วนที่ถูกปฏิเสธถือเงินสด ไม่โยกให้สินทรัพย์อื่นอัตโนมัติ SGOV ในแผนเดิมยังถือได้
3. **Kronos เลือกหนึ่ง ETF:** เลือก ETF ที่มี forecast return สูงสุดเกิน 0.20% (เรียงชื่อแก้เสมอ) ลงหนึ่งตัวตาม fraction ที่กำหนด ถ้าไม่มีให้ถือเงินสด ไม่มี SGOV/volatility scaling ในวิธีนี้ จึงเป็นคนละกลยุทธ์ ไม่ตีความว่าเป็นผลของ AI filter เพียงอย่างเดียว

รวม 9 กรณี และเพิ่ม fee/slippage เท่าตัวใน 9 กรณีเดิม โดยไม่เลือก seed/threshold/โมเดลใหม่และไม่เปลี่ยน hurdle 0.20% เพื่อให้ได้ผลดี เกณฑ์นี้ประมาณ round-trip fee + slippage ของต้นทุน base ไม่ใช่การรับประกันกำไรสุทธิ

## บัญชีและความเสี่ยงที่ใช้เหมือนกัน

- เริ่ม 10 ล้านบาทเดือนมกราคม 2026 ครั้งเดียว ต่อเนื่องถึงตุลาคม ไม่ reset HWM/floor/ขาดทุนเมื่อพักหรือเปลี่ยนเดือน
- ขนาดลงทุน = min(fraction × equity หลังต้นทุนคำสั่ง, equity หลังต้นทุน − opex ที่ยังเหลือ − buffer 50,000 บาท) เปลี่ยนจากการคูณ cushion ในงานก่อน เพื่อทดสอบเพิ่มเงินเข้าตลาดจริง
- กัน opex ครบ 12 เดือนที่ 5,000 บาท/เดือน; ไม่มีดอกเบี้ยเงินสด คำนวณ fees/slippage ก่อนส่งคำสั่งจำลอง ห้ามเงินสดติดลบ
- ลดขนาดทุก session เมื่อเกิน cap เพิ่ม/เปลี่ยนแผนเฉพาะต้นสัปดาห์ ต้นเดือน หรือกลับจาก cooldown; หาก filter ปิด ขายเมื่อถึงการปรับแผนที่ open
- Pause เมื่อ current DD ถึง 800,000 บาท หรือ daily loss จาก previous close ถึง min(2%,200,000 บาท), รอ 5 sessions แล้ว RECOVERY; daily trigger ยังทำงานใน RECOVERY กลับ ACTIVE เมื่อ current DD ≤400,000 บาท
- Hard floor = HWM − 1 ล้านบาท ถึงแล้วหยุดถาวร ราคา gap อาจทำให้เกินกรอบ ต้องรายงาน overshoot จริง ห้ามตัดขาดทุนให้พอดีเพดาน
- ปิดทุกสิ้นเดือนรวมค่าปิดเพื่อเทียบ realized net profit กับเป้า ไม่ถอนเงิน ไม่เติมทุน FX 35 THB/USD; fee/slippage base อย่างละ 0.05% ต่อขา, stress อย่างละ 0.10%; ไม่รวมภาษี/FX จริง/default/downtime/settlement
- รายงานทุกกรณีโดยไม่ประกาศผู้ชนะที่เลือกหลังเห็นผลเป็นกลยุทธ์ยืนยันแล้ว แสดงจำนวนเดือนถึงเป้า, loss จาก HWM, เดือนหยุด, ค่าใช้จ่าย, actual exposure และ forecast เทียบ naive last-close baseline

Kronos ให้สัญญาณพยากรณ์ ส่วน Quant ทำ sizing/บัญชี/ข้อจำกัด การทดสอบรันโมเดลได้ไม่ใช่หลักฐานกำไร 250,000 บาท อ้างอิง [paper](https://arxiv.org/abs/2508.02739), [model card](https://huggingface.co/NeoQuasar/Kronos-small) และ [ความเสี่ยงจากการกระจุกตัว](https://www.finra.org/investors/insights/concentration-risk)
