**ผลตรวจ Quant Dream Team — 29 ตุลาคม 2026**

> Historical baseline: execution/accounting behavior described below has since been updated. See [implemented corrections and current verification](execution-safety.md) and the [current README](../README.md).


ตรวจ working tree บน branch `codex/dashboard-redesign`, base commit `5d105f4` ซึ่งมีงาน dashboard ที่ยังไม่ commit อยู่ด้วย ขอบเขตหลักคือเส้นทางส่งคำสั่ง การหยุดฉุกเฉิน การคำนวณความเสี่ยง ข้อมูลตลาด และรายงาน ผลตรวจนี้ไม่ใช่การยืนยันระบบที่ deploy อยู่หรือผลการเชื่อมต่อบัญชี broker จริง

ข้อสรุป: ควรแก้ความถูกต้องของ execution และ risk controls ก่อนเปิดใช้เงินจริง พบปัญหาที่ทำซ้ำได้ในการจำลองแบบ offline 8 กรณี โดย mock broker, ปิด network/process execution, ใช้ home ชั่วคราว และไม่อ่าน credentials ของผู้ใช้ รอบนี้ไม่ได้แก้ trading engine

**P1 — ปิดพอร์ตตามจำนวนที่ถือจริง และตรวจยอดที่จับคู่สำเร็จของทั้งสองขา**

- [delta_neutral_executor.py:159](../executors/delta_neutral_executor.py#L159) คำนวณจำนวนทั้งเปิดและปิดจาก `budget / current_price` เมื่อเปิด $1,000 ที่ราคา $100 จะได้ 10 หน่วย แต่ปิดด้วย budget เดิมที่ราคา $200 จะขายเพียง 5 หน่วย และเหลือสถานะค้าง
- [delta_neutral_executor.py:189](../executors/delta_neutral_executor.py#L189) ตั้ง `spot_filled=True` ทันทีที่ได้รับ order object โดยไม่ตรวจ `status` หรือ `filled` ในการจำลองที่ขา spot จับคู่ได้ 5 จาก 10 หน่วย ระบบยังส่งขา perp 10 หน่วยและบันทึก `LIVE_OPEN_FILLED`
- ควรเก็บจำนวนจาก fills จริง แปลงหน่วยสัญญาตามตลาด ตรวจยอดทั้งสองขา และปิดจาก position คงเหลือ หากคำสั่ง timeout ต้องตรวจสถานะกับ broker ก่อนตัดสินใจส่งซ้ำหรือ rollback ห้ามถือว่าการคืน order ID หมายถึงจับคู่ครบแล้ว

**P1 — ให้ HALT และ daily loss limit ครอบคลุมการเพิ่มไม้**

- [AlphaRocketPyramiding.py:267](../strategies/AlphaRocketPyramiding.py#L267) ตรวจเพียงจำนวนไม้และกำไรของ position โดยไม่ตรวจ HALT, daily loss หรือโหมดพักหลังถึงเป้ากำไร การจำลองตั้ง HALT และ daily P&L -10% แล้ว callback ยังคืนคำสั่งเพิ่ม stake $50 ขณะที่ callback เปิด trade ใหม่ปฏิเสธถูกต้อง
- upstream [Freqtrade execution path](https://github.com/freqtrade/freqtrade/blob/develop/freqtrade/freqtradebot.py) เรียก `confirm_trade_entry` เฉพาะ initial entry; [คู่มือ position adjustment](https://www.freqtrade.io/en/stable/strategy-callbacks/#adjust-trade-position) ระบุด้วยว่าการหยุดเปิด trade ใหม่ไม่ได้หยุดเพิ่มสถานะเดิม ข้อนี้ตรวจเทียบกับ upstream ปัจจุบัน ยังไม่ได้ยืนยัน Freqtrade version บนเครื่อง production
- ควรใช้ risk gate เดียวกันก่อนทุกคำสั่งที่เพิ่มความเสี่ยง โดยยังอนุญาตคำสั่งลดความเสี่ยง และทดสอบการกลับมาทำงานหลัง restart
- [server.py:545](../dashboard/server.py#L545) ใช้ `pkill` หยุด executor ซึ่งอาจตัดระหว่างส่งสองขา ควรหยุดอย่างมีขั้นตอนและตรวจสถานะคำสั่งค้าง ก่อนรายงานว่าหยุดสำเร็จ

**P1 — คำนวณ daily P&L จากมูลค่าเงินจริงและ equity**

- [AlphaRocketPyramiding.py:123](../strategies/AlphaRocketPyramiding.py#L123) นำเปอร์เซ็นต์ผลตอบแทนของทุก trade มาบวกกันโดยไม่ถ่วงน้ำหนัก การจำลองกำไร 10% บน $10 (+$1) และขาดทุน 10% บน $1,000 (-$100) ได้ daily P&L 0% ทั้งที่ขาดทุนสุทธิ $99 จึงทำให้ daily loss gate ตัดสินใจผิดได้
- ควรนิยาม equity ตั้งต้นของวัน หักค่าธรรมเนียมและ funding และแยก realized/unrealized P&L; daily loss gate ต้องใช้นิยามเดียวกับตัวเลขบน dashboard รวมถึงกำหนดเขตเวลาของวันให้ชัดเจน

**P1 — เมื่อข้อมูลตลาดหาย ต้องแสดงว่าไม่ทราบและระงับการเพิ่มความเสี่ยง**

- [yield_auto_guard_daemon.py:156](../executors/yield_auto_guard_daemon.py#L156) เริ่ม funding ที่ +0.01% แล้วกลืน exception การจำลอง API ล้มเหลวทำให้แสดงเรตบวก พร้อมรีเซ็ตประวัติ funding ติดลบจาก 2 รอบเป็น 0
- [etf_barbell_engine.py:70](../executors/etf_barbell_engine.py#L70) เริ่ม VIX ที่ 18 และถือว่า SPY อยู่เหนือ SMA200 การจำลอง quote ล้มเหลวทุกตัวก็ยังได้ Growth & Income Mode และแผนซื้อ
- ควรเก็บเวลาข้อมูลล่าสุด สถานะ source และ error; ใช้สถานะ unavailable/stale แทนตัวเลขสมมติ และไม่อนุญาตเปิดหรือเพิ่ม position จากข้อมูลที่ขาดหาย

**P1 — ทำ ETF rebalance จากส่วนต่างของพอร์ต และรายงานผลตามจริง**

- [etf_barbell_engine.py:207](../executors/etf_barbell_engine.py#L207) ส่งเฉพาะ `buy` ตามงบใหม่ ไม่อ่าน positions และไม่มี sell การเรียกสองครั้งด้วยงบ $1,000 สร้างคำสั่งซื้อรวม $2,000 จึงเป็นการซื้อเพิ่ม ไม่ใช่ปรับพอร์ตเดิมเข้าสู่สัดส่วนเป้าหมาย
- [etf_barbell_engine.py:237](../executors/etf_barbell_engine.py#L237) ยังคืน `live_executed` และข้อความสำเร็จแม้ broker จำลองปฏิเสธครบทั้ง 4 คำสั่ง
- ควรอ่าน positions, cash และ open orders แล้วคำนวณส่วนต่างจาก target; แสดง accepted/partial/filled/failed ตามสถานะจริง และให้คำสั่งเดิมที่ถูกเรียกซ้ำไม่ซื้อเพิ่ม

**P2 — แยกข้อมูลพอร์ตจริง Paper และค่าประมาณตลอดเส้นทาง**

- [server.py:587](../dashboard/server.py#L587) อ่านทั้งฐาน live และ dry-run แล้วรวมผลในรายงานเดียว แม้ frontend ที่ปรับใหม่จะแสดง source แล้ว ก็ยังควรแยกยอดคำนวณอย่างเด็ดขาด
- [server.py:624](../dashboard/server.py#L624) ยังใช้ funding คงที่ 0.045% ต่อวันคำนวณรายรับโดยไม่ได้อ่านธุรกรรม funding ที่เกิดจริง ปัจจุบันติดป้าย estimate แล้ว แต่ไม่ควรนำไปรวมกับผลที่รับเงินจริงในยอดหลัก
- [yield_auto_guard_daemon.py:89](../executors/yield_auto_guard_daemon.py#L89) DeFi scanner คืนรายการตัวเลขที่เขียนตายตัวทุกครั้ง ไม่มีการ fetch แหล่งข้อมูลจริงในฟังก์ชัน ควรนำออกจาก live metrics หรือระบุเป็นตัวอย่างอย่างชัดเจน

**P2 — ป้องกันงานซ้ำและเพิ่มการทดสอบ failure paths**

- [server.py:421](../dashboard/server.py#L421) เขียน config กลางแล้วเปิด subprocess ใหม่ทุก request การส่งพร้อมกันอาจเปิดงานหลายชุด และแต่ละ process อาจอ่าน config ที่ถูก request อื่นเขียนทับ
- ควรส่ง immutable job payload พร้อม job ID, ใช้ lock ต่อบัญชี/คู่เทรด, บันทึกสถานะงานและ broker order IDs และป้องกัน request ซ้ำ ข้อมูล risk/state ควรเขียนแบบ atomic หรือใช้ฐานข้อมูล transaction
- เพิ่ม automated checks สำหรับ partial fill, timeout หลัง broker รับคำสั่ง, rollback ล้มเหลว, request ซ้ำ, HALT ระหว่างทำงาน, restart, ข้อมูล stale และ P&L ที่ stake ไม่เท่ากัน พร้อม pin dependency versions ที่ทดสอบแล้ว

สิ่งที่ควรเพิ่มใน dashboard หลังแก้ตัวเลขต้นทาง: กราฟ equity และ drawdown จากพอร์ตจริง, ตาราง positions พร้อม exposure ของสองขา, order timeline และเหตุผลเมื่อถูก risk gate ปฏิเสธ, เวลาอัปเดตของ broker/data feed และสวิตช์ Paper/Live ที่แยกข้อมูลชัดเจน กราฟราคาตลาดที่เพิ่มแล้วมีประโยชน์ แต่ยังตอบไม่ได้ว่าพอร์ตของผู้ใช้กำลังทำผลงานอย่างไร

ลำดับงานที่แนะนำ: execution และ HALT → บัญชี P&L กับ risk gate → ETF/data integrity → งานซ้ำและ failure tests → dashboard ที่อ่านผลจริงจากระบบเหล่านี้ เอกสารและข้อความ UI ควรตัดคำรับประกันเงินต้นหรือป้องกันขาหลุด 100% ให้ตรงกับความสามารถที่ทดสอบได้
