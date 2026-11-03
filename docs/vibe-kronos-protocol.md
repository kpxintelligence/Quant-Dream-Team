# ทดลอง Vibe-Trading + Kronos ผ่านทีมวิจัยในเครื่อง

ผู้ใช้ส่งคำอธิบายสถาปัตยกรรมและขอให้ลอง ไม่ได้ส่งกฎเข้า–ออกใหม่ งานนี้แปลงแนวคิดเป็น **เอเจนต์เสนอสมมติฐานหนึ่งชุด → ตรึงกฎ → backtest แบบ deterministic → ตรวจบัญชี → รายงาน** ไม่ตีความว่าการเพิ่มเอเจนต์ทำให้ผลตอบแทนสูงขึ้นเอง

## สิ่งที่ตรึงก่อนเรียกทีม

- HKUDS/Vibe-Trading commit `2ac20879389f0e0104b59ad2f2076db75cd41fb2` (MIT), optional Python 3.12 environment; ใช้ SwarmRuntime/worker/ChatLLM/MCP ของ upstream จริง
- ใช้ Qwen 2.5 7B ที่มีใน Ollama local CPU/GPU runtime ของเครื่อง ผ่าน localhost เท่านั้น ไม่มี paid/cloud inference เอเจนต์ทำงานทีละตัว จำกัด 5 roles × ไม่เกิน 4 iterations, output ไม่เกิน 800 tokens ต่อการเรียก; timeout ต่อ worker 180 วินาที ไม่มี auto-retry ข้ามชุดกลยุทธ์
- ตรึง revision/digest ของโมเดลท้องถิ่นก่อนเรียก ไม่อ้างว่า local LLM ไม่มีความรู้อนาคตใน training corpus
- บทบาท Macro, Catalyst, Quant, Risk และ PM; ใช้ project-specific preset ไม่ใช่ bundled investment committee ทุกความสามารถ กำหนด Route ไว้ใน wrapper ไม่อ้างว่าทดสอบ natural-language router ทุกตลาดแล้ว
- อ่านราคา/forecasts จาก snapshot Quant เดิม ใช้ 245 Kronos forecasts ที่รันจริงในงานก่อน ไม่มีโมเดลพยากรณ์ใหม่ในรอบนี้ ไม่มี current news เข้า historical simulation
- Macro ได้เพียง price-regime proxies ณสิ้นปี 2025 ไม่ใช่ข้อมูล GDP/CPI/vintage ส่วน Catalyst ไม่มีคลังข่าวแบบ point-in-time ต้องรายงาน unavailable/abstain ไม่สร้างข่าวทดแทน
- Quant ได้ข้อค้นพบงาน Kronos เดิม (ซึ่งเห็นปี 2026 แล้ว) เพื่อเสนอสมมติฐานลด turnover/เพิ่ม confirmation ดังนั้น **ทั้งช่วง ม.ค.–ต.ค. 2026 เป็น diagnostic** ไม่ใช่ unseen, out-of-sample หรือหลักฐานรายได้ในอนาคต
- เป้าทุน 10 ล้านบาท กำไรสุทธิ 250,000 บาททุกเดือน drawdown ไม่เกิน 1 ล้านบาท/10%; ไม่มีถอนใช้ เติมทุน หรือส่งคำสั่ง broker

## สิทธิ์ของเอเจนต์และขอบเขตข้อเสนอ

ใช้ MCP tools ที่อ่าน evidence, บันทึกข้อเสนอครั้งเดียว และเรียก simulator ที่กำหนดไว้ ไม่มี shell, write_file ทั่วไป, live broker หรือ market downloader ให้เอเจนต์ ฝั่งโปรแกรมตรวจ schema และ hashes ซ้ำ ไม่ให้เอเจนต์แก้ risk limits หรือตัวเลขผลลัพธ์

Quant เลือกได้หนึ่งข้อเสนอจากเมนูที่กำหนด (ไม่รัน grid เพื่อหาผู้ชนะ):

| ตัวแปร | ค่าที่อนุญาต |
|---|---|
| predicted return ขั้นต่ำ | 0.2%, 0.5%, 1%, 2% |
| ระยะก่อนเปลี่ยนไปถือ ETF อีกตัว | 5, 10, 20 sessions |
| price confirmation | ไม่มี / close > SMA60 / close > SMA60 และ momentum 20 sessions > 0 |
| ส่วนต่าง forecast ก่อนเปลี่ยนตัว | 0, 0.5, 1 percentage point |

ถือ ETF เสี่ยงหนึ่งตัวหรือเงินสด; สัดส่วน 50% ของ equity หลังต้นทุน ตามกรณี baseline เดิม เลือก predicted return สูงสุดในตัวที่ผ่านเกณฑ์ (เรียงชื่อแก้เสมอ) ทุกการคัดใช้ข้อมูลถึง close ก่อนหน้าเท่านั้น เมื่อสินทรัพย์เดิมไม่ผ่านเกณฑ์ให้เปลี่ยน/ออกได้โดยไม่รอ min_hold; min_hold จำกัดเฉพาะการสลับระหว่างตัวที่ยังผ่านเกณฑ์ Stop และ hard halt มีลำดับเหนือกฎถือเสมอ

ตรวจสัญญาณต้นสัปดาห์/ต้นเดือนเหมือนงานก่อน นับระยะถือจากแผนเป้าหมาย ไม่ reset เพราะการปิดรับรู้กำไรสิ้นเดือนหรือ risk pause เมื่อแผนเปลี่ยนตัวจึงเริ่มนับใหม่; ไม่มีการโยกไป SGOV กฎนี้เป็นสมมติฐานเพื่อทดสอบ ไม่ใช่คำกล่าวอ้างจากผู้พัฒนา Kronos หรือ Vibe-Trading

## การทดสอบและเกณฑ์รายงาน

- 4 บัญชีแยก: Kronos top-1 50% เดิม กับข้อเสนอใหม่ ที่ต้นทุน base และ double-cost เทียบทั้งสองระดับด้วยต้นทุนเดียวกัน
- reuse บัญชี ExposureAccount/risk controller เดิม: reserve opex 12 เดือน + buffer 50,000 บาท, pause ที่ DD 800,000/daily loss min(2%,200,000), cooldown 5 sessions, recovery ไม่ reset HWM, hard floor 1 ล้านบาทหยุดถาวรและแสดง overshoot จริง
- fee/slippage อย่างละ 0.05% ต่อขา (stress 0.10%), opex 5,000 บาท/เดือน, FX 35 สมมติ ปิดทุกสิ้นเดือนเพื่อวัด realized profit; adjusted total-return units ไม่ใช่หุ้น/ปันผลเงินจริง ไม่รวมภาษี, FX จริง, order-book impact, default, downtime และ settlement
- บันทึก proposal และ hashes ก่อน simulator ประเมิน หลังมีผลแล้วไม่อนุญาตให้เปลี่ยน proposal ใน run เดิม ผลไม่ดีไม่ใช่เหตุให้ลบ/ทับหลักฐาน
- ตรวจ ledger ด้วย auditor แยกที่ไม่เรียก simulator, สร้าง signal plans ใหม่และตรวจ future-price invariance, เทียบ baseline ต้องตรงกับรายงาน Kronos เดิม
- รายงานตัวเลขจาก simulator/auditor เท่านั้น ข้อความ LLM เป็นบทวิเคราะห์ที่แยกจากผลคำนวณ เก็บ messages/tool traces/status/token usage จริง; หากทีมทำงานไม่ครบต้องแสดง incomplete/failed ไม่ใช้คำตอบจำลองแทน LLM
- ผ่านเป้าหมายเมื่อครบทุกเดือนและผ่าน risk budget ทั้งสองระดับต้นทุนเท่านั้น แม้ผ่านย้อนหลังยังต้องมีข้อมูลใหม่/forward paper ก่อนพิจารณาเงินจริง
