# Quant Dream Team

**ล่าสุด — ผู้ใช้เลือกวงเงินขาดทุน5ล้านบาท (10%) สำหรับทุนจำลอง50ล้าน:** [รายงานพร้อมกราฟ](docs/reports/capital-50m-risk5m-2026/index.html) · [สรุปผล](docs/reports/capital-50m-risk5m-2026/README.md) · [กติกาใหม่](docs/capital-risk5m-protocol.md) — รันใหม่372บัญชีโดยเปลี่ยนเฉพาะloss budget ตัวที่คัดจาก2022–2025 (`multi-126-2-25-carry`) ได้กำไร **1,347,355.76บาท / 10เดือน** ส่วนcandidateที่เด่นหลังเห็น2026ในกลุ่มผ่านทั้งสองช่วงคือ `sector-63-3-50-carry`: กำไร **3,856,939.72บาท**, เฉลี่ย **385,693.97บาท/เดือน**; ต้นทุนเท่าตัวเฉลี่ย **350,221.90บาท/เดือน** แต่มี4เดือนขาดทุนและไม่ได้เป็นตัวที่เลือกไว้ก่อน ผู้เด่นสูงสุดย้อนหลัง `sector-63-3-99-carry` กำไร6,637,099.65บาทใน2026แต่ไม่ผ่านdevelopment จึงไม่แทนselection ผลยังไม่รวมภาษี/FXจริง ไม่ใช่รายได้ที่รับประกัน และไม่มีคำสั่งเงินจริง

**รอบก่อน — ทุน50ล้าน / วงเงินขาดทุน1ล้าน:** [รายงานพร้อมกราฟ](docs/reports/capital-50m-liquidity-2026/index.html) · [สรุปผล](docs/reports/capital-50m-liquidity-2026/README.md) · [หลักการและรันซ้ำ](docs/capital-50m-guide.md) — คงวงเงินขาดทุนเดิม **1 ล้านบาท จึงเป็น 2% ของทุนใหม่** ทดสอบ 93 แบบ × 2 ต้นทุน แยกพัฒนา2022–2025กับวินิจฉัย2026 ตัวที่คัดล่วงหน้า `balanced-10-carry` กำไร **1,268,184.75 บาท / 10 เดือน**, DD **330,659.96 บาท**; ต้นทุนเท่าตัวกำไร **1,141,873.75 บาท**, DD **381,749.05 บาท** ยังต่ำกว่า SGOV-only ในปี2026 ส่วนตัวเด่นเมื่อเลือกย้อนหลัง `sector-63-1-10-carry` กำไร **1,949,384.64 บาท** แต่ไม่ผ่านช่วงพัฒนาที่ต้นทุนเท่าตัว จึงไม่เปลี่ยน selection ผลนี้ยังไม่รวมภาษี/FXจริง ไม่ใช่รายได้รายเดือนที่รับประกัน ไม่ใช่ผลทุกAgent และไม่มีการเปิดเงินจริง เก็บรอบแรกที่ไม่ผ่านสภาพคล่องและการเพิ่ม holding cap ไว้ตรวจสอบครบ

คู่มือติดตั้งและหลักการทำงานของระบบบอท Crypto / US ETF ภาษาไทย อธิบายตามโค้ดใน repository รวมถึงสิ่งที่ทำงานอัตโนมัติ สิ่งที่ต้องสั่งเอง และส่วนที่ยังเป็นแนวทางสำหรับ AI ภายนอก

Quant Dream Team ใช้แนวคิด **Barbell**: แยกการเก็บ Funding / วิเคราะห์ ETF ออกจากการเทรดตามแนวโน้ม แล้วใช้ dashboard และไฟล์นโยบายร่วมกันควบคุมระบบ สัดส่วนเริ่มต้น 85/15 เป็นนโยบายที่ตั้งไว้ ไม่ใช่การแบ่งเงินระหว่างบัญชีให้อัตโนมัติ

**โจทย์ใหม่: Growth Portfolio ทุนบอท 1–5 ล้านบาท** — เพิ่มบัญชีรวมเป็นบาท กราฟผลตอบแทนที่ปรับเงินฝาก–ถอน งบเสี่ยงต่อครั้ง/รวม ล็อกขาดทุนข้าม restart และนำเข้าแผน `day-trader-skill` เป็นสถานการณ์ Paper เชื่อมรายงาน Alpha/Hummingbot Paper; การเพิ่มสถานะ Live ถูกล็อกในรุ่นนี้ อ่าน [วิธีเริ่มใช้และข้อจำกัด](docs/growth-portfolio.md) แล้วเปิดหน้า **พอร์ตเติบโต** (`/#growth`) นโยบาย Growth แยกจาก preset Barbell เดิม

> **สถานะปัจจุบัน:** เหมาะสำหรับศึกษา ทดลองหน้าเว็บ และทดสอบ Dry-run / Paper แก้ execution lifecycle, HALT, accounting และ ETF rebalance พร้อมชุดทดสอบแบบแยกจาก broker แล้ว แต่ยังไม่ได้ทดสอบส่งคำสั่ง live หรือ full VPS deployment ดู [ข้อจำกัดและงานที่ต้องแก้](#known-limitations) คำอธิบายนี้ไม่ได้รับประกันผลตอบแทนหรือการรักษาเงินต้น และการติดตั้งสำเร็จไม่ได้ยืนยันว่าเชื่อมต่อ broker หรือจับคู่คำสั่งสำเร็จ

**เพิ่ม Hummingbot CEX / DeFi:** มีตัวติดตั้ง API + MQTT + database, บอท CEX Paper, การจัดการบอทและ Gateway quote ผ่าน Dashboard ทดสอบ Docker runtime บน macOS แล้ว; Live ปิดและยังไม่ได้ทดสอบเงินจริง อ่าน [ติดตั้งและใช้งาน](docs/hummingbot.md) กับ [หลักฐานและข้อจำกัด](docs/hummingbot-validation.md)

เริ่มอ่านแบบมีภาพ: **[Git แต่ละตัวทำอะไร และรายได้มาจากไหน](docs/repositories-and-income-th.md)** · **[หลักการรักษาทุนก่อนคาดหวังรายได้เกษียณ](docs/capital-preservation.md)**

![หน้า dashboard — ข้อมูลพอร์ตตัวอย่าง](docs/images/dashboard-desktop.png)

**Day Trader ในโปรเจกต์:** รัน 11 เครื่องมือจากหน้า **พอร์ตเติบโต → Day Trader** หรือ `.venv/bin/python -m quant_core.day_trader` ได้โดยตรง มีคำอธิบายรายตัวและส่งแผนเข้า Growth Paper โดยไม่ต้องอัปโหลดไฟล์ ไม่ต้องติดตั้ง skills ใน Codex/Claude อ่าน [คู่มือการทำงานครบทั้ง 11 ตัว](docs/day-trader-skills.md)

**ทดลองย้อนหลัง 1 ล้านบาท / 1 ปี:** มี [รายงานปี 2024 พร้อมกราฟ](docs/reports/day-trader-2024/index.html) และ [วิธีทดลอง/คำสั่งรันซ้ำ](docs/day-trader-backtest-protocol.md) เปรียบเทียบ ORB 126 แบบ รวมต้นทุนและ risk limits แยกผล walk-forward จากผู้ชนะที่เลือกหลังเห็นครบปี ข้อมูล community มีช่องว่างที่ระบุในรายงาน ผลนี้เป็นงานวิจัยเบื้องต้น ไม่ใช่ผลเงินจริงหรือการทดสอบทั้ง 11 skills พร้อมกัน

**จำลองทุน 10 ล้านบาทด้วยข้อมูลปี 2024 ชุดเดียวกัน:** [รายงานพร้อมกราฟและผลทั้ง 12 เดือน](docs/reports/day-trader-2024-10000000thb/index.html) · [สรุปบน GitHub](docs/reports/day-trader-2024-10000000thb/README.md) — รันใหม่ด้วย `--capital-thb 10000000` ได้ Walk-forward ปลายปี **9,734,227.50 บาท**, ขาดทุนสุทธิ **265,772.50 บาท (−2.66%)**, เฉลี่ยขาดทุน **22,147.71 บาท/เดือน** หลังค่าธรรมเนียมและ slippage ตามสมมติฐาน มีเดือนกำไร 1 เดือน ขาดทุน 4 เดือน และถือเงินสด 7 เดือน ไม่มีการถอนเงินหรือส่งคำสั่งเงินจริง ยังไม่รวมภาษี ผล FX และค่าใช้จ่ายระบบ ไม่ได้เพิ่มเพดานบัญชี Growth 5 ล้านบาท

**Dream Team แยกจาก Day Trader — วิจัยทุน 10 ล้านบาท / ปี 2024:** [รายงานพร้อมกราฟและผลรายเดือน](docs/reports/dream-team-2024-10000000thb/index.html) · [สรุปบน GitHub](docs/reports/dream-team-2024-10000000thb/README.md) · [กติกาและรันซ้ำ](docs/dream-team-backtest-protocol.md) ทดสอบสองกรณีคนละบัญชี: **Yield 85% + เงินสด 15% กำไร 234,058.57 บาท (+2.34%)** และ **ETF Barbell กำไร 2,370,117.73 บาท (+23.70%)** หลังต้นทุนสมมติ ไม่ใช่ผลของทั้งระบบหรือรายได้ที่รับประกัน Yield ปิดตาม guard วันที่ 3 พ.ค. แล้วถือเงินสด ส่วน ETF ใช้ตาราง rebalance เดือนละครั้งที่เพิ่มสำหรับงานวิจัย; เทียบซื้อถือ SPY ด้วยต้นทุนเดียวกันได้ +24.86% จึงยังไม่แสดงว่ากฎ ETF ชนะตลาดในปีนั้น Alpha Rocket, Cross-exchange, Hummingbot และ DeFi ยังไม่ถูกนำมาคิดกำไรเพราะไม่มี historical AI/order-book/pool snapshots ครบปี ห้ามบวกกำไรสองกรณีเหมือนใช้ทุนก้อนเดียว

**กฎเข้มเกินไปทำให้ Day Trader ขาดทุนหรือไม่:** [ผลเปรียบเทียบพร้อมกราฟ](docs/reports/day-trader-rule-diagnostics/index.html) · [สรุปบน GitHub](docs/reports/day-trader-rule-diagnostics/README.md) · [วิธีทดลอง](docs/day-trader-rule-diagnostics.md) — ทุน 10 ล้านบาท / ปี 2024 เดิม: ปิดเกณฑ์หยุดและลดขนาดระดับพอร์ตแล้วเลือกกลยุทธ์ใหม่ทุกเดือนยังขาดทุน **265,772.50 บาทเท่าเดิม** ส่วน Default ORB ขาดทุนเพิ่มจาก **994,477.40 เป็น 4,247,959.45 บาท** เมื่อปิดเกณฑ์กลุ่มนี้ ขยาย stop 1.5 เท่าพร้อมลดจำนวนหุ้นตามงบเสี่ยงช่วยให้ Walk-forward ขาดทุนน้อยลง แต่ยังขาดทุน **157,175.20 บาท** การสมมติให้ fee และ slippage ลดจากอย่างละ 0.10% เป็น 0.02% ต่อขาให้ผล **+58,307.55 บาท** เมื่อตรึงกลยุทธ์รายเดือนเดิม และ **+199,372.95 บาท** เมื่อเลือกใหม่ ต้นทุนต่ำนี้ยังไม่ใช่ราคาจาก broker ที่ยืนยันแล้ว ผลเป็นการวินิจฉัยปีที่เห็นแล้ว ไม่ได้เปลี่ยนมาตรการความเสี่ยงของบัญชีใช้งาน

**ทุนก้อนเดียว 10 ล้านบาท / ถอนใช้เดือนละ 250,000 บาท:** [รายงานและกราฟเงินคงเหลือ](docs/reports/income-withdrawal-2024/index.html) · [สรุปบน GitHub](docs/reports/income-withdrawal-2024/README.md) · [กติกาและรันซ้ำ](docs/income-withdrawal-protocol.md) — กรณีหลักกันสำรอง **3.06 ล้านบาท** (รวมค่าเดินระบบสมมติ 5,000 บาท/เดือน), ETF **3.94 ล้านบาท**, Yield **3 ล้านบาท** รันใหม่ตามทุนที่แบ่ง ผลปี 2024 จ่ายครบ 3 ล้านบาท แต่กำไรหลังต้นทุนสมมติเพียง **943,969.59 บาท** จึงเหลือเงินรวม **7,943,969.59 บาท** เงินต้นลด **2,056,030.41 บาท**; กรณีสำรอง 6 เดือนเริ่มจ่ายไม่ครบเดือนกรกฎาคมเมื่อไม่มีการขายเงินต้นมาจ่ายแทน การจ่ายครบจากเงินสำรองไม่ใช่หลักฐานว่ากำไรรองรับรายได้ประจำ มีผลเปรียบเทียบเพิ่ม Day Trader, ETF, SPY และเงินสด ทั้งหมดยังไม่รวมภาษี/FX จริง และไม่เปลี่ยนบัญชีใช้งานหรือ Live lock

**ค้นหากลยุทธ์ใหม่ให้สร้างกำไร 250,000 บาท/เดือน — ทุน 10 ล้านบาท, drawdown ไม่เกิน 1 ล้านบาท/10%:** [รายงานปีทดสอบ 2025 และกราฟครบ 12 เดือน](docs/reports/profit-target-2025/index.html) · [ผลทุกแบบ](docs/reports/profit-target-2025/README.md) · [กติกาและรันซ้ำ](docs/monthly-profit-research-protocol.md) — ทดสอบ breakout/EMA trend บน BTC/ETH **36 แบบ** เลือกจากปี 2022–2024 และบันทึกค่าก่อนทดสอบปี 2025 ได้ `breakout-40-200-r0.75-both` กำไรสุทธิหลังต้นทุนสมมติ **357,946.48 บาท/ปี**, เฉลี่ย **29,828.87 บาท/เดือน**, ถึงเป้าเพียง **1/12 เดือน**; drawdown ตาม mark ปิดแท่ง **6.46%**, ขอบเขต adverse intrabar **670,592.99 บาท (6.52%)** เมื่อเพิ่ม fee/slippage เท่าตัวเหลือกำไร **76,422.87 บาท/ปี** จึง **ยังไม่ผ่านเป้ารายได้ที่ต้องการ** แม้ผ่านคัดกรองความเสี่ยง ผลกำไรรายเดือนรวม unrealized ซึ่งแยกแสดงในรายงาน ไม่มีการถอนเงินต้น/เปิดเงินจริง และไม่ใช่ผล backtest รวม Alpha Rocket/Grok, 11 skills, Hummingbot หรือ DeFi

**ขยายการค้นหาเป็นหลายกลไกกำไร:** [ผล carry / BTC–ETH relative value / ETF rotation](docs/reports/diversified-profit-2026/index.html) · [18 แบบและวิธีรันซ้ำ](docs/reports/diversified-profit-2026/README.md) · [กติกาแบ่งทุนและงบความเสี่ยง](docs/diversified-profit-protocol.md) — ทดสอบ 18 แบบและ 35 สัดส่วนทุน เลือกจากปี 2022–2025 แล้วตรวจ ม.ค.–ก.ย. 2026 โดยแยกเงินทุนจากงบขาดทุน และปิดสถานะสิ้นเดือนเพื่อรับรู้ผลจริง ได้ ETF rotation `etf-252-1` พร้อม trigger รวม **800,000 บาท** เพื่อเผื่อ gap ก่อนเพดาน 1 ล้านบาท ผลช่วงใหม่กำไร **1,168,009.95 บาท**, เฉลี่ย **129,778.88 บาท/เดือน**, drawdown **877,251.17 บาท** แต่กำไรเกิดในเดือนมกราคม จากนั้น halt และถือเงินสด จึงถึงเป้าเพียง **1/9 เดือน** ส่วน breakout เดิมบนช่วงเดียวกันเฉลี่ย **46,647.46 บาท/เดือน**; ผลใหม่ยังไม่รองรับรายได้ประจำ 250,000 บาท ค่าเฉลี่ยไม่ใช่เงินที่ได้ทุกเดือน งานชุดนี้ไม่รวมตุลาคมเพราะข้อมูล crypto ขาด และไม่มีการถอนเงินจริง/เพิ่ม live budget

**กลับเข้าเทรดหลังหยุด ช่วยรายได้หรือไม่:** [ผลและกราฟ ม.ค.–ต.ค. 2026](docs/reports/recovery-risk-2026/index.html) · [12 แบบและวิธีรันซ้ำ](docs/reports/recovery-risk-2026/README.md) · [กติกา](docs/recovery-risk-protocol.md) — ตรึง ETF เดิม แล้วคัดกฎลงทุนจากงบขาดทุนที่เหลือบนบัญชีต่อเนื่องปี 2022–2025 โดยไม่ reset HWM ข้ามปี ได้ `cushion-6-wait-5` (ไม่มี leverage) ผลปี 2026 แบบกลับเทรดกำไร **370,493.31 บาท / 10 เดือน**, เฉลี่ย **37,049.33 บาท/เดือน**, ถึงเป้า **1/10 เดือน**, adverse drawdown **800,362.28 บาท** ต่ำกว่าแบบ sizing เดียวกันแต่หยุดถาวร **255,274.19 บาท** จึง **ยังไม่เลือกใช้กฎใหม่** และ gap stress 20% ยังทำให้ loss เกิน 1 ล้านบาท ม.ค.–ก.ย. เคยดูแล้วจึงเป็น diagnostic; ตุลาคมดึงเฉพาะ ETF หลังตรึงค่าและต่อบัญชีจากกันยายนครบ 22 sessions ไม่มีการถอนเงินหรือเปลี่ยน live policy

**ลอง Kronos กับกลยุทธ์เดียวและเพิ่มเงินเข้าตลาด:** [คู่มือติดตั้ง/หลักการทำงาน](docs/kronos-integration.md) · [กราฟและผล 18 กรณี](docs/reports/kronos-concentration-2026/index.html) · [สรุปบน GitHub](docs/reports/kronos-concentration-2026/README.md) — นำแกน inference จาก `shiyu-coder/Kronos` มาใช้จริงใน optional Python 3.12 environment พร้อม pinned safetensors/รุ่นโค้ด รัน 245 forecasts บน CPU ทดลอง Momentum, Kronos gate และ Kronos เลือกหนึ่ง ETF ด้วยสัดส่วนทุน 50/75/99% กรณี top-1 ที่ 50% กำไร **972,590.60 บาท / 10 เดือน**, เฉลี่ย **97,259.06 บาท/เดือน**, ถึงเป้า **2/10 เดือน**, adverse DD **776,651.60 บาท**; เมื่อ fee/slippage เท่าตัวเหลือกำไร **235,949.65 บาท** และ DD เกิน 1 ล้านบาท จึง **ยังไม่เลือกใช้เงินจริงและยังไม่ผ่านเป้ารายได้** ปี 2026 ชุดนี้เคยเห็นแล้วทั้งหมด เป็น diagnostic ไม่ใช่ unseen/forward paper ไม่มีการ fine-tune หรือเชื่อม Kronos สั่ง Hummingbot

**ทดลอง Vibe-Trading + Kronos ตามแนวทางทีมวิจัย:** [ติดตั้งและบทบาททั้ง 5](docs/vibe-kronos-integration.md) · [รายงานพร้อมกราฟ](docs/reports/vibe-kronos-2026/index.html) · [สรุปบน GitHub](docs/reports/vibe-kronos-2026/README.md) — รัน SwarmRuntime ของ HKUDS/Vibe-Trading จริงผ่าน Qwen 2.5 7B ในเครื่อง ให้ Quant เสนอกฎหนึ่งชุดแล้วตรึงก่อนทดสอบ ใช้ Kronos forecasts เดิม 245 ชุด กฎ forecast >1% + SMA60 + จำกัดการสลับ 10 sessions ทำกำไร **531,897.57 บาท / 10 เดือน**, เฉลี่ย **53,189.76 บาท/เดือน**, ถึงเป้า **2/10 เดือน**, adverse DD **565,131.92 บาท**; ต้นทุนเท่าตัวเฉลี่ย **27,049.29 บาท/เดือน**, DD **744,942.64 บาท** ลดความเสี่ยงย้อนหลังแต่กำไรปกติต่ำกว่าเดิม ยังไม่ผ่านเป้ารายได้ และ gap stress ยังเกินกรอบ 1 ล้านบาทได้ ข้อมูลปี 2026 เคยเห็นแล้ว ไม่ใช่ unseen/forward paper ห้าบทบาทใช้โมเดลเดียวกัน ไม่ใช่การทดสอบทุกตลาด/Web UI/Shadow Account หรือส่งคำสั่งเงินจริง

**ลอง ETF เพิ่ม 19 กอง / 24 configurations:** [หลักการทำงานและรันซ้ำ](docs/etf-strategies.md) · [รายงานพร้อมกราฟ](docs/reports/etf-strategies-2026/index.html) · [สรุปบน GitHub](docs/reports/etf-strategies-2026/README.md) — เปรียบเทียบ SPY, JEPI, พอร์ตผสม, multi-asset และ 11-sector rotation ที่ cap 50/75/99% ตัวที่คัดจากบัญชีต่อเนื่องปี 2022–2025 (`multi-126-2-50`) ขาดทุน **216,330.12 บาท** ใน ม.ค.–ต.ค. 2026 และ DD **1,018,649.71 บาท** จน hard halt ส่วนตัวเด่นเมื่อเลือกหลังเห็นปี 2026 (`sector-63-3-99`) กำไรรวม **1,204,585.96 บาท**, เฉลี่ย **120,458.60 บาท/เดือน**, ถึงเป้า **3/10 เดือน**; ต้นทุนเท่าตัวเฉลี่ย **94,791.81 บาท/เดือน** แต่ตัวนี้ไม่ผ่านช่วงพัฒนาเดิม จึงยังไม่เปลี่ยน selection หรือใช้เงินจริง **ไม่มีแบบใดผ่านเป้ากำไรทุกเดือน** ผลเป็น total return ไม่ใช่เงินปันผล/เงินถอนจริง และปี 2026 เป็น diagnostic ที่เคยเห็นแล้ว

| เครื่องมือ Day Trader | ทำอะไรในกระบวนการ |
|---|---|
| Scanner | คัดหุ้นที่ราคาทะลุกรอบหรือเข้าเงื่อนไข → watchlist |
| News | อ่านข่าวใหม่และเหตุการณ์ของหุ้นที่เลือก พร้อมจำข่าวที่เห็นแล้ว |
| Entry | รอแท่งราคาที่ปิดแล้วให้สัญญาณเข้า → entry |
| Exit | วาง stop, target และเวลาออกก่อนซื้อ → plan |
| Time Machine | จำลอง 10,000 เส้นทางและ replay ประวัติเพื่อทบทวนแผน |
| Budget | คำนวณจำนวนหุ้นที่ผ่านงบเสี่ยง ขนาดสถานะและเงินสด → orders |
| Risk | ตรวจคำสั่งกับข้อจำกัดและ stop ใน bracket → PASS/BLOCK |
| Broker | เตรียมใบคำสั่ง; Quant ส่งต่อเฉพาะบัญชี Paper หลังตรวจซ้ำ |
| Alerts | ตรวจ stop, target และเวลาออกครั้งละหนึ่งรอบเมื่อสั่ง |
| Analyst | อ่านงบ SEC/XBRL เปรียบเทียบรายได้ กำไร margin และ EPS |
| Pelosi | อ่านรายงานเปิดเผยการซื้อขายสมาชิกสภา เป็นข้อมูลประกอบที่เผยแพร่ภายหลัง |

เส้นทางหลักคือ **Scanner → News → Entry → Exit → Time Machine → Budget → Risk → Broker → Growth Paper** ส่วน Analyst/Pelosi ใช้ประกอบการวิจัย และ Alerts ใช้ติดตามแผน ทั้งหมดใช้กับหุ้นสหรัฐ; Hummingbot ดูแลส่วน Crypto/CEX/DeFi แยกกัน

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
13. [Hummingbot: ติดตั้ง CEX Paper / Gateway DeFi](docs/hummingbot.md)
14. [Repository และกลไกรายได้ พร้อมภาพประกอบ](docs/repositories-and-income-th.md)
15. [Growth Portfolio: ทุน 1–5 ล้านบาท บัญชีรวม และ day-trader-skill](docs/growth-portfolio.md)
16. [Day Trader 11 เครื่องมือใน Quant: วิธีใช้ การทำงานแต่ละตัว และผลทดสอบ](docs/day-trader-skills.md)
17. [Kronos: โมเดลพยากรณ์ การติดตั้ง และผลทดลองใช้ทุน 50/75/99%](docs/kronos-integration.md)
18. [Vibe-Trading + Kronos: ทีมวิจัยในเครื่อง หลักฐาน และผลเทียบกลยุทธ์เดิม](docs/vibe-kronos-integration.md)
19. [ETF 19 กอง: sector rotation, พอร์ตผสม, SPY/JEPI และผล 24 configurations](docs/etf-strategies.md)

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
    API --> HBAPI[Hummingbot API]
    HBAPI --> HBBot[Hummingbot Paper / gated Live]
    HBBot --> Crypto
    HBAPI --> Gateway[Gateway TLS / mTLS]
    HBBot --> Gateway
    Gateway --> DEX[DeFi: quote / gated swap]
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
| Hummingbot | CEX Market Making/Arbitrage และเชื่อม DeFi ผ่าน Gateway | installer เปิด API infrastructure; ผู้ใช้เริ่ม Paper และ Gateway จากแท็บ Hummingbot |
| hummingbot/deploy | upstream installer สำหรับ Condor / Hummingbot API | clone เพื่ออ้างอิง; QDT ใช้ตัวติดตั้ง API ของตนเอง ไม่ได้เปิด Condor |

**systemd มี 3 ตัว:** Dashboard, Freqtrade และ Yield Auto-Guard และเมื่อใช้ `INSTALL_HUMMINGBOT=1` (ค่าเริ่มต้น) จะมี Docker services เพิ่มคือ Hummingbot API, PostgreSQL, EMQX ตัวติดตั้งไม่เริ่ม Hummingbot strategy, Gateway หรือ AI agent ให้เอง

<a id="requirements"></a>
## 2. เตรียมเครื่องและเข้าถึง private repository

### เครื่องสำหรับทดลอง

- Python 3.12 ที่ใช้ทดสอบ dependency locks, Git และ browser รุ่นปัจจุบัน
- Preview ใช้ Python standard library; Dashboard backend ใช้ dependencies ใน [dashboard/requirements.txt](dashboard/requirements.txt)
- กราฟ TradingView ต้องใช้อินเทอร์เน็ตและโหลด script/iframe ภายนอก แม้ข้อมูลพอร์ตในหน้า Preview จะเป็นตัวอย่าง
- Hummingbot ต้องมี Docker Engine/Desktop ที่เปิดอยู่และ Docker Compose; Preview อย่างเดียวไม่ต้องใช้ Docker

### เครื่องสำหรับติดตั้งชุดเต็ม

ใช้ Linux ที่มี `systemd` และ `apt-get` เช่น Ubuntu 24.04 พร้อมบัญชีผู้ใช้ปกติที่ใช้ `sudo` ได้ installer ใช้ `python3` จาก PATH ตลอด จึงตรวจให้เป็น Python 3.12 ตาม dependency lock ก่อน แม้ [Freqtrade upstream ระบุ Python 3.11 ขึ้นไป](https://www.freqtrade.io/en/stable/installation/#requirements)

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

Ubuntu รุ่นที่ `python3` ไม่ใช่ 3.12 ต้องจัดเตรียม Python ให้ตรง requirement ก่อน ไม่ควรถือว่าการมีคำสั่ง `python3` เพียงอย่างเดียวพอแล้ว

macOS ใช้ Preview, backend และ Hummingbot ผ่าน Docker Desktop ได้ โดย Hummingbot มีตัวติดตั้งแยกใน [คู่มือ](docs/hummingbot.md) แต่ installer หลักไม่สร้าง `launchd` service และ hardening script ออกแบบสำหรับ Linux; Windows ให้ใช้ Linux VM/WSL ที่รองรับบริการที่ต้องใช้ การติดตั้ง Freqtrade บน ARM64 มีเงื่อนไขเพิ่มเติมตามคู่มือ upstream จึงไม่ถือว่า full stack ผ่านการทดสอบทุกแพลตฟอร์มแล้ว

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
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/dashboard.lock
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
3. สร้าง `.env` ถ้ายังไม่มี โดยเปิด shell tools/allowed write roots; ไม่เขียนทับ `.env` เดิม
4. Clone OpenSpace; ติดตั้ง Python package เฉพาะเมื่อกำหนด `INSTALL_OPTIONAL_RESEARCH=1` และแจ้งเตือนถ้าติดตั้งไม่สำเร็จ
5. คัดลอก executors และ job worker ไป `~/yield-executor`, shared core ไป `~/.vibe-trading/lib/quant_core`
6. สร้าง `~/freqtrade-alpha/.venv`, ติดตั้ง Freqtrade/Pandas/NumPy/CCXT และคัดลอก strategy
7. หากไม่มี Freqtrade config จะสร้างแบบ `dry_run: true`, wallet จำลอง 1,000 USDT, stake 100 USDT, สูงสุด 3 trades, futures/isolated และ BTC/ETH/SOL
8. Seed Alpha เป็น `neutral`, สร้าง risk policy ถ้ายังไม่มี และปิด force entry ใน Freqtrade config ใหม่
9. คัดลอก policy/security-audit skill และ Dashboard HTML/CSS/JS ไป runtime directory; สร้าง PIN ถ้ายังไม่มี
10. สร้าง systemd unit เฉพาะที่ยังไม่มีแล้ว enable/restart ทั้ง 3 ตัว; clone Hummingbot และ hummingbot/deploy เพื่ออ้างอิง
11. ติดตั้ง Hummingbot API + database + MQTT ผ่าน Docker images ที่ pin และตั้ง Live เป็นปิดในการติดตั้งใหม่; ใช้ `INSTALL_HUMMINGBOT=0 bash install.sh` ถ้าต้องการเฉพาะ core เดิม
11. สร้าง MCP config เฉพาะเมื่อยังไม่มี ที่ `~/.grok/config.toml` และ `~/.vibe-trading/grokbot_mcp_config.json`

Freqtrade กับ Guard เริ่มทำงานหลังติดตั้งใหม่ โดย Freqtrade เริ่มจาก Paper/Dry-run และ Guard ใช้ค่า `dry_run` ใน Yield config หรือ default `true` เมื่อไม่มีไฟล์ **ไม่มี global switch ตัวเดียวที่เปลี่ยนทุก engine เป็น Paper/Live พร้อมกัน**

สำหรับ Hummingbot ตัว installer เปิดเฉพาะ infrastructure ต้องกดสร้าง Paper bot หรือเปิด Gateway เอง และต้องให้ Dashboard backend รันต่อเพื่อส่ง guard lease ดูขั้นตอน [ติดตั้ง Hummingbot](docs/hummingbot.md#2-ติดตั้งเฉพาะ-hummingbot-บนเครื่องที่มี-dashboard-แล้ว)

### 4.3 ตรวจ service หลังติดตั้ง

```bash
systemctl is-active quant-dream-dashboard quant-dream-freqtrade quant-dream-yield-guard
sudo systemctl status quant-dream-dashboard --no-pager
sudo systemctl status quant-dream-freqtrade --no-pager
sudo systemctl status quant-dream-yield-guard --no-pager
sudo journalctl -u quant-dream-freqtrade -n 80 --no-pager
```

ทั้ง 3 ตัวควรเป็น `active` และ log ไม่มีการวน restart จาก config/dependency error dependencies ของ core/Freqtrade pin ไว้ใน `requirements/*.lock`; external research repositories ยังอ้าง upstream และ optional package แยกจาก core จึงต้องตรวจผลจริง ไม่ใช้ข้อความท้าย installer เป็นหลักฐานว่าทุกส่วนพร้อม

Dashboard default bind `127.0.0.1:8800` ตรวจจาก `sudo ss -ltnp | grep ':8800'` ได้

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

เมนู **การเชื่อมต่อ & กฎ** บันทึกคีย์ Yield แยกตาม exchange ใน `~/.vibe-trading/exchange_credentials.json` เช่นเลือก Binance บันทึก แล้วเลือก OKX บันทึกอีกครั้ง จะเก็บไว้ทั้งสองกระดาน Cross-exchange เลือกคีย์ตามชื่อกระดานของแต่ละขา ไม่ใช้คีย์ Alpha แทน ช่อง API passphrase จำเป็นสำหรับ OKX/Bitget/KuCoin

Alpha ใช้บัญชี/คีย์แยกจาก Yield ต้องกรอก key และ secret ครบคู่ เมื่อตั้ง Alpha backend จะ sync ชื่อ exchange, key, secret และ password ไป Freqtrade config ที่มีอยู่ โดยไม่เปลี่ยน `dry_run` การเปลี่ยนคีย์มีผลกับ Freqtrade หลัง restart ในช่วง maintenance; Yield/ETF อ่านคีย์ใหม่เมื่อเริ่มงาน แต่ไม่ override environment ที่ผู้ดูแลตั้งไว้

Alpaca มีตัวเลือก **Paper / Live endpoint** แยกจากปุ่ม Dry-run ในหน้า ETF ต้องตรวจ endpoint และบัญชีให้ตรงกัน คีย์ Alpaca/ntfy และค่าเดิมใน secrets file จะถูกเก็บไว้เมื่อแก้คีย์ของกระดานอื่น ช่องว่างหมายถึงคงค่าเดิม ไฟล์ credentials เขียนแบบ atomic และ permission `0600` การบันทึกไม่ใช่การทดสอบ auth กับ broker

ใช้คีย์ที่ไม่มีสิทธิ์ถอนเงิน และบัญชีย่อยเฉพาะ engine ระบบล็อก execution ตาม exchange + API-key fingerprint; ถ้าใช้หลายคีย์ของบัญชีเดียวกัน หรือมีบอท/คนส่งคำสั่งนอกระบบ ล็อกนี้ไม่ครอบคลุมงานเหล่านั้น ไม่ควรให้ Alpha กับ Yield จัดการ holdings ชุดเดียวกัน

### 5.2 Terminal wizard

```bash
bash setup-keys.sh
```

รับคีย์แบบซ่อน ไม่ส่ง secret ผ่าน command-line arguments, เก็บ credentials ของ exchange อื่นและ Alpaca/ntfy เดิมไว้, sync Alpha config เมื่อกรอกครบ และตั้ง Yield mode จากคำตอบ `1 = Dry-run`, `2 = Live` ไม่มีการส่ง order ใน wizard หากยังมี account hold ต้อง reconcile งานเดิมก่อนเปลี่ยนคีย์

### 5.3 ตัวแปรและค่าตั้ง

| ค่า | ความหมาย |
| --- | --- |
| `exchange_credentials.json` | map ชื่อ exchange → `api_key`, `api_secret`, `password`; ใช้กับ Yield/Cross |
| `BROKER_EXCHANGE`, `YIELD_API_KEY`, `YIELD_API_SECRET` | legacy fallback เฉพาะ exchange ที่ตรงชื่อเท่านั้น; แนะนำให้บันทึกผ่านฟอร์มใหม่ |
| `ALPHA_API_KEY`, `ALPHA_API_SECRET`, `ALPHA_PASSPHRASE` | แยกสำหรับ Freqtrade; ไม่มี fallback ไป Yield |
| `ALPACA_API_KEY`, `ALPACA_API_SECRET` | credentials ของบัญชี Alpaca |
| `ALPACA_BASE_URL` | default `https://paper-api.alpaca.markets`; Live คือ `https://api.alpaca.markets` |
| `NTFY_TOPIC` | ส่งแจ้งเตือนเมื่อมีการเรียกใช้; ว่างคือไม่ส่ง |
| `QUANT_STATE_DIR` | override state directory; ใช้ temp directory ในการทดสอบ ไม่ย้าย Freqtrade installation path |
| `DASHBOARD_HOST`, `DASHBOARD_PORT` | default `127.0.0.1:8800` |
| `DASHBOARD_ACCESS_KEY` | override PIN ของ backend |
| `DASHBOARD_PREVIEW_PORT` | พอร์ตของ static preview |
| `DASHBOARD_ALLOW_UNAUTH_TEST` | สำหรับ isolated tests เท่านั้น; ไม่ตั้งบนบริการใช้งานจริง |

### 5.4 Preview, Dry-run, Paper และ Live

| โหมด | ส่ง order หรือไม่ | ผลที่เห็น |
| --- | --- | --- |
| Dashboard Preview | ไม่เรียก trading API | fixtures ที่ติดป้ายตัวอย่าง + TradingView public widget |
| Yield/Cross Dry-run | ไม่ส่ง order/ไม่อ่าน private holdings | ตรวจ market metadata/quote และแผนเปิด; แผนปิดไม่มี qty สมมติแทน holdings |
| Freqtrade Dry-run | engine จำลอง order/wallet | ใช้ข้อมูลตลาดจริงกับบัญชีจำลอง |
| ETF Dry-run มีคีย์ | อ่านบัญชี/holdings แต่ไม่ส่ง order | target-current plan |
| ETF Dry-run ไม่มีคีย์ | ไม่ส่ง order | hypothetical empty portfolio ที่ระบุชัดใน `plan_source` |
| ETF ส่งไป Paper | เรียก Alpaca order API | ต้องรอ broker Paper ยืนยันสถานะ/fill |
| Live | ส่ง order ตาม config ของ engine | มีผลกับบัญชีจริง; ไม่มี global Paper/Live switch ครอบทุก engine |

ETF `dry_run=false` แต่ไม่มีคีย์จะเป็น `blocked` ไม่เปลี่ยนเป็น Dry-run แบบเงียบ Allowlist crypto คือ Binance, OKX, Bybit, Bitget, Gate และ KuCoin; ต้องเป็น Spot USDT / linear USDT perpetual ที่ adapter ให้ข้อมูลครบ รายชื่อนี้ไม่ได้ยืนยันว่าทดสอบ live ครบทุกกระดาน

<a id="bot-core"></a>
## 6. Core: บอทแต่ละตัวทำงานอย่างไร

### 6.1 Shared execution core และทะเบียนคำสั่ง

ไฟล์ [quant_core/state.py](quant_core/state.py), [quant_core/crypto.py](quant_core/crypto.py) และ [executors/job_worker.py](executors/job_worker.py) ทำให้ execution ทั้ง Yield, Cross และ ETF ใช้แนวทางเดียวกัน:

1. Dashboard รับ `request_id` และสร้าง job พร้อม payload ที่เปลี่ยนไม่ได้ใน `execution.sqlite` ก่อนเปิด worker
2. คีย์เดิม + payload เดิมคืนงานเดิม; คีย์เดิม + payload ต่างกันถูกปฏิเสธ Browser เก็บคีย์ของคำสั่งที่ยังไม่รู้ผลใน sessionStorage เพื่อ retry โดยไม่ซื้อซ้ำ
3. worker ล็อก job และ account resource; บันทึก account hold ลง SQLite จึงยังล็อกอยู่แม้ process ตาย
4. ก่อนส่ง order บันทึก intent และสร้าง `clientOrderId` จาก job/leg แบบ deterministic
5. ติดตาม fill, pending, rejection และ quantity จริง การได้ HTTP success/order ID ยังไม่ใช่ `completed`
6. หากผลไม่แน่นอน ให้ `needs_reconciliation` หรือ `awaiting_fills` และคง hold ไม่ resend โดยเดา
7. เมื่องานและยอดถือกระทบกันได้ จึงปล่อย account hold งานเก่าไม่ถูก replay อัตโนมัติหลัง restart

| สถานะ | ความหมาย |
| --- | --- |
| `queued` / `running` | รับงาน/กำลังทำ ยังไม่ยืนยัน fill |
| `dry_run` | แผนจำลอง ไม่มี order |
| `completed` | งานที่ส่งสำเร็จตามการตรวจ order/positions ของ engine |
| `noop` | ไม่มีจำนวนที่ต้องปรับ |
| `partial` | ทำบางส่วน หรือ reconcile งานเก่าแล้ว; ส่วนที่ยังไม่ส่งไม่ได้ถูก replay |
| `failed` | คำสั่งล้มเหลวโดยทราบผล เช่น rejected |
| `blocked` / `halted` | ติด validation/risk/account hold หรือหยุดก่อนเพิ่มความเสี่ยงถัดไป |
| `awaiting_fills` | Alpaca ยังไม่ยืนยัน terminal status; ไม่ส่งแผนต่อ |
| `needs_reconciliation` | ผล broker/สองขาไม่ชัดเจน ต้องตรวจสอบก่อน |

หน้าทะเบียนคำสั่งแสดงเหตุผลและ order timeline ปุ่มตรวจสอบเรียก broker แบบอ่านสถานะ ไม่มีคำสั่งซื้อขายเพิ่ม ถ้ายอดยังไม่สมดุล/มี pending/เปลี่ยนบัญชี จะไม่ปลด hold การแก้ต้องตรวจ broker และซ่อมสถานะอย่างมีแผน ไม่ลบ SQLite หรือ hold เพื่อข้ามความผิดพลาด

### 6.2 Yield Vault — Spot + Perpetual TWAP

Entry point: [delta_neutral_executor.py](executors/delta_neutral_executor.py), `execute_twap_delta_neutral(...)` ส่งต่อ shared crypto core

**หลักการ:** Long Spot + Short Perpetual ของสินทรัพย์เดียวกันเพื่อหักล้างความไวต่อราคาโดยประมาณ และรับ/จ่าย Funding ของ Perp ผลจริงขึ้นกับ basis, fees, slippage, margin และการจับคู่ ไม่มีการรับประกัน delta เป็นศูนย์ตลอดเวลา

Input สำคัญ: exchange, symbols, `action`, `total_notional_usdt`, slices 1–50, interval 0–300 วินาที, dry-run และ cap default 5,000 USDT ตรวจดังนี้:

- Market ต้อง active, base asset ตรงกัน, perp เป็น linear/USDT; อ่าน `contractSize`, precision และ minimum amount/cost จาก CCXT
- Quote ต้องมี timestamp อายุไม่เกิน 120 วินาที; refresh ก่อนแต่ละ slice
- Live ตรวจ holdings และ pending orders ก่อนส่ง ถ้าพอร์ตมีฝั่งตรงข้าม/hedge ไม่สมดุลจะบล็อก
- การเปิดตรวจ existing derivative exposure ทั้ง account รวม order ใหม่ไม่เกิน cap ของแต่ละกระดาน และต้องตั้ง leverage 1 สำเร็จ; cap นี้ไม่ใช่เพดานรวมทุก engine/ทุกบัญชี
- การปิดใช้ short position ที่เหลือจริง แล้วตรวจว่า Spot มีพอ ไม่ใช้ budget หารราคาปัจจุบัน
- ขาแรกใช้ market order; poll สถานะ ถ้ายังค้างพยายาม cancel และยืนยัน terminal ก่อนถือว่าได้ fill เท่าใด
- Hedge จากจำนวน base ที่ fill จริง รวม fee ที่หักเป็น base ของ Spot; convert base เป็นจำนวน contracts ของขา Perp
- ถ้าขาสอง fill ไม่ครบ ชดเชยเฉพาะ residual ของขาแรกและตรวจ fill ของการชดเชยด้วย ถ้าข้อมูล fee/fill ไม่ครบให้หยุดรอ reconcile
- Timeout หลังส่งจะค้น order ด้วย client ID ก่อน ไม่มี blind retry การหาไม่เจอไม่ได้แปลว่า broker ไม่รับ
- เปรียบเทียบ holdings หลังจบกับก่อนเริ่มและ fills ที่บันทึก แล้วคืนผลพร้อม remaining base

| Action | ขาแรก | ขาที่สอง |
| --- | --- | --- |
| Open | Buy Spot | Sell Perp |
| Close | Sell Spot ตามจำนวนที่ hedge | Buy Perp `reduceOnly` |

HALT ระหว่างสองขาไม่ขัดขวาง hedge/compensation ที่จำเป็น แต่หยุด slice ที่จะเพิ่มความเสี่ยงต่อไป ข้อมูล uncertain คง hold ไว้ การส่งสองขาไม่ใช่ atomic transaction ของ exchange

CLI อ่าน target file ที่มีอยู่จริง จึงต้องตรวจ mode ก่อนใช้:

```bash
"$HOME/Vibe-Trading/.venv/bin/python" "$HOME/yield-executor/delta_neutral_executor.py" --request-id manual-yield-20261029-001
```

ผลหลักอยู่ใน `execution.sqlite`; JSONL ใช้ดูเหตุการณ์เพิ่มเติม Snapshot หลังจบเป็น holdings และ exposure ของคู่ที่งานนั้นตรวจล่าสุด ไม่ใช่ equity หรือยอดรวมบัญชีทั้งหมด

### 6.3 Yield Auto-Guard — เฝ้า Funding และสั่ง unwind

[Yield guard](executors/yield_auto_guard_daemon.py) ตรวจแล้วพัก 900 วินาที อ่าน target และ state เดิม มี cycle lock กันทำซ้อน

- ต้องมี funding rate และ timestamp อายุไม่เกิน 30 นาที ถ้าดึงไม่ได้จะแสดง unavailable, เก็บ streak เดิม และไม่ trade ไม่มี fallback +0.01%
- เพิ่ม streak เฉพาะ `fundingTimestamp` ที่เปลี่ยนจากรอบก่อน; การ refresh quote เดิมไม่เพิ่มตัวนับ นี่เป็นการสังเกตคนละ funding period ไม่ใช่หลักฐานว่าจ่าย funding จริงครบ 3 ครั้ง
- เมื่อ rate ติดลบ 3 period หรืออัตราที่ normalize เป็น 8 ชั่วโมง ≤ -0.025% และเปิด auto-unwind จะสร้าง close job โดยใช้ mode ของ target
- เกณฑ์ -0.025% ใช้ได้ต่อเมื่อมี interval จาก broker; ไม่สมมติทุกตลาดเป็น 8 ชั่วโมง
- บันทึก unwind intent ก่อนเรียก executor และเก็บ job ID เพื่อไม่สั่งปิดซ้ำเมื่อผลยังไม่แน่นอน `position_closed` จะเป็นจริงเมื่อ outcome ยืนยันว่าเหลือศูนย์เท่านั้น
- `/api/yield-guard` อ่าน state อย่างเดียว ส่วนปุ่ม refresh เรียก `POST /api/yield-guard/refresh` แบบ `allow_execution=false`
- ไม่มี DeFi provider ที่ตรวจสอบแล้ว จึงคืน list ว่าง ไม่แสดง pool สมมติเป็น live

อ่านตลาดหนึ่งครั้งโดยไม่ให้ปิดพอร์ต:

```bash
"$HOME/Vibe-Trading/.venv/bin/python" "$HOME/yield-executor/yield_auto_guard_daemon.py" --once --observe-only
```

ตัด `--observe-only` ออกจะอนุญาต unwind ตาม config; `--once` เพียงอย่างเดียวไม่ใช่โหมดอ่านอย่างเดียว State timestamp ไม่ใช่ heartbeat ยืนยัน process ให้ตรวจ `systemctl`/journal ด้วย

### 6.4 Cross-exchange Funding Arbitrage

Scanner ใน Guard ดู BTC/ETH/SOL บน Binance/OKX/Bybit เลือก Long ที่ rate/hour ต่ำ และ Short ที่สูง เฉพาะกระดานที่รายงาน interval:

```text
hourly_rate_pct = rate_pct / funding_interval_hours
annualized_spread_pct = (highest_hourly - lowest_hourly) × 24 × 365
```

เป็นการประมาณจาก quote ปัจจุบันก่อน fees/slippage ไม่ใช่ APY ทบต้นที่ได้รับจริง ไม่มี interval หรือ quote ไม่สดจะไม่ใช้กระดานนั้นในการจัดอันดับ

[Cross executor](executors/cross_exchange_arb_executor.py) ใช้ shared core: เปิด Long swap → Short swap, ปิดจาก positions จริงด้วย reduce-only, match contract units, ตรวจ fills และ holds เหมือน Yield ใช้ credentials ของ exchange แต่ละชื่อ ไม่มีการเปิดทุกโอกาสที่ scanner พบอัตโนมัติ บัญชีแต่ละกระดานต้องมี margin พร้อมก่อนเริ่ม ไม่มีการโอนเงินข้ามบัญชีให้

### 6.5 Alpha Rocket — Freqtrade strategy

[AlphaRocketPyramiding](strategies/AlphaRocketPyramiding.py) ใช้ interface v3, timeframe 15m, Long/Short และ position adjustment; Freqtrade ดูแล market feed, wallet, orders และ persistence รุ่นที่ล็อกและทดสอบ import/model คือ **2026.9**

**สัญญาณ:** อ่าน bias รายคู่จาก JSON ต้องมี `valid_until` ที่ยังไม่หมดอายุ ค่าเก่าไม่มี expiry จะไม่อนุญาต entry ผ่าน signal API ตั้งอายุ default 120 นาที (ปรับ 1–1440 นาทีได้) installer seed `neutral` จึงไม่เริ่มเข้าไม้จาก bias ที่สมมติไว้

```json
{
  "BTC/USDT:USDT": {
    "bias": "neutral",
    "reason": "รอผลวิเคราะห์",
    "updated_at": "2026-10-29T00:00:00+00:00",
    "valid_until": "2026-10-29T02:00:00+00:00"
  }
}
```

**Indicators:** EMA20/50, ค่าเฉลี่ย volume20 และ high/low20 ที่ shift 1 เพื่อไม่รวมแท่งปัจจุบันในขอบ breakout

| เหตุการณ์ | เงื่อนไข |
| --- | --- |
| Long | close > previous high20, EMA20 > EMA50, volume > mean20 × 1.5, bias Long |
| Short | close < previous low20, EMA20 < EMA50, volume > mean20 × 1.5, bias Short |
| Exit Long / Short | close หลุด EMA50 ลง / กลับขึ้นเหนือ EMA50 ตามลำดับ |
| เพิ่มไม้ | กำไร ≥ 3%, 6%, 10% ตาม successful entry count 1/2/3; ไม่เกิน configured levels และไม่มี open orders |
| Time stop | ถือ ≥ 6 ชั่วโมงและกำไรไม่ถึง trigger; request exit โดยไม่รับประกันราคาปิด |

ก่อน initial entry, custom stake และ **ทุกการเพิ่มไม้** ใช้ risk gate เดียวกัน: HALT, policy ใช้ได้, ทุนอ้างอิงใช้ได้, quote ของทุก open trade สด, daily loss/profit lock ไม่ทำงาน หากข้อใดอ่านไม่ได้จะไม่เพิ่มความเสี่ยง Exit/stop ไม่ถูกบล็อกด้วย gate นี้

ขนาดเพิ่มไม้ตั้งต้น `stake_amount / successful_entries × 0.5` แล้วผ่าน multiplier, profit budget และ min/max stake เช่นเดียวกับ initial entry ถ้าจำนวนที่ยอมให้ต่ำกว่า minimum จะไม่ฝืนเพิ่มเป็นขั้นต่ำ

Stoploss เริ่ม -2%, custom stop ใช้โหมด policy และเมื่อผ่าน trigger เรียก `stoploss_from_open(lock_profit, current_profit, is_short, leverage)` ของ Freqtrade เพื่อแปลงจากระดับกำไรเทียบราคาเข้าเป็น stop เทียบราคาปัจจุบัน ค่า default trigger 1.2%, lock 0.25%; support และ fill ของ stop-on-exchange ขึ้นกับตลาด ไม่มีการรับประกันรักษาเงินต้น

### 6.6 US ETF Barbell และ Alpaca rebalance

[ETF engine](executors/etf_barbell_engine.py) ดึง Yahoo daily candles ของ VIX, SPY, QQQ, GLD, SGOV, TQQQ, SOXL, IBIT พร้อม timestamp ต้องมี ≥200 แท่งสำหรับ SMA200 และแท่งล่าสุดไม่เกิน 5 วัน เพื่อรองรับวันหยุดสุดสัปดาห์ ข้อมูลนี้ไม่ใช่ราคา executable แบบ realtime

ถ้าข้อมูลหลักไม่ครบ/เก่า allocation เป็น `null` และบล็อก rebalance ไม่มี VIX=18 หรือ SPY trend บวกแทนข้อมูลที่หาย:

| Regime | เงื่อนไข | SPY / GLD / SGOV / TQQQ |
| --- | --- | --- |
| Growth & Income | SPY ≥ SMA200 และ VIX <22 | 55 / 20 / 15 / 10% |
| Caution | SPY ≥ SMA200 และ VIX <28 | 35 / 25 / 35 / 5% |
| Fortress | เงื่อนไขอื่นเมื่อข้อมูลพร้อม | 0 / 30 / 70 / 0% |

ชื่อ bucket `SPY_QQQ` ใน JSON ใช้ SPY ตอนส่ง order และ `ALPHA_ETF` ใช้ TQQQ เท่านั้น รายการ breakout SOXL/IBIT เป็นข้อมูลประกอบ ไม่ได้ถูกซื้อเพราะแสดง signal และไม่มีการสร้างราคา covered call/yield โดยไม่มี options provider

Rebalance ใช้ **งบเป้าหมายของ managed basket** ไม่ใช่เงินซื้อเพิ่ม: targetUSD − currentMarketValue ของ SPY/QQQ/GLD/SGOV/TQQQ/SOXL/IBIT ขายส่วนเกินก่อนแล้วซื้อส่วนขาด และขาย managed asset ที่ target=0; สินทรัพย์นอกชุดไม่ถูกปรับ

- ต้อง account ACTIVE ไม่มี trading block และไม่มี managed open orders
- เปิดตลาดจึงส่ง market orders; ไม่ฝาก order ใหม่ค้างรอเปิดตลาด
- Sell ใช้ qty ที่ถือจริง; Buy ใช้ notional delta; ส่วนต่างต่ำกว่า $5 ไม่ปรับ ยกเว้นขายออกจาก target=0
- ก่อน Buy ตรวจ cash ที่ broker ยืนยันหลังขายและ HALT; ไม่ใช้ proceeds ที่คาดว่าจะได้
- เก็บ client ID, ตรวจสถานะ broker และจำนวน filled; pending หยุดแผนและล็อกไว้, rejected ทั้งหมดเป็น failed
- กด rebalance อีกครั้งเมื่อ holdings ตรง target จะ noop แทนซื้อทั้งงบซ้ำ
- Snapshot Alpaca เป็น equity/cash/managed holdings จาก account API; equity นี้อาจรวมสินทรัพย์นอก managed basket

### 6.7 รายงานและกราฟ

รายงานประจำวันเลือก **Paper หรือ Live เพียง ledger เดียว** ใช้ closed trades ที่ close_date อยู่ในวัน UTC เดียวกัน รวม `close_profit_abs` ของ Freqtrade ซึ่งมี fee/funding ที่ Freqtradeบันทึกอยู่แล้ว ไม่บวกเปอร์เซ็นต์รายไม้ ไม่เติม Funding แบบคงที่ และไม่รวมรายรับ Yield ที่ยังไม่มี ledger

`net_pnl_pct = realized_today_usd / reference_capital_usd × 100` ทุน Paper มาจาก `dry_run_wallet` ของ mode ที่ active; Live ต้องตั้ง `available_capital` ใน Freqtrade config หากดู mode อื่นที่ไม่มีทุนอ้างอิง จะยังแสดง USD จริงแต่ไม่แสดง % แทนด้วยค่าที่เดา

กราฟ equity/drawdown ใช้ snapshots ที่เริ่มเก็บหลังอัปเดตนี้เท่านั้น: Alpha เป็นทุนอ้างอิง + closed P&L ทั้งหมด + partial realized + marked open P&L (strategy ledger ไม่ใช่ broker account equity), ETF เป็นบัญชี Alpaca, Yield/Cross แสดง last checked positions/exposure โดยไม่สมมติ equity เลือก mode และ scope ให้ตรงกัน ข้อมูลเก่าแสดง stale; ไม่มี ≥2 equity snapshots จะแสดงเหตุผลแทนเส้นสมมติ

<a id="risk-governor"></a>
## 7. Risk Governor และ HALT

Policy เก็บใน `risk_governor.json` ส่วน runtime แยก `alpha_risk_paper.json` / `alpha_risk_live.json` จึงไม่เขียนทับการเปลี่ยน policy จาก dashboard

**Risk budget ของ Alpha:** realized ของ trades ที่ปิดวันนี้ + open P&L เฉพาะฝั่งติดลบ (รวม partial realized ที่ติดลบแบบระมัดระวัง) หารทุนอ้างอิง กำไรที่ยังไม่ปิดไม่ถูกใช้ขยายงบ สูตรนี้นับ open losses ที่ถือข้ามวันด้วย จึงเป็นเกณฑ์หยุดความเสี่ยงแบบระมัดระวัง ไม่ใช่ equity change ตั้งแต่เที่ยงคืน เงินฝาก/ถอนของบัญชีไม่ได้ถูกนำมาคิดเป็นผลตอบแทน

| ค่า | ผล |
| --- | --- |
| `daily_max_loss_pct` | เมื่อแตะ limit จะ latch lock การเปิด/เพิ่มไม้จนขึ้นวัน UTC ใหม่ |
| `daily_profit_target_pct`, `on_target_reached` | `lock_and_rest` latch lock; `house_money_trailing` ลด stake multiplier เหลือ 0.25 เท่าเมื่อผ่านเป้า |
| `stake_multiplier` | ใช้ทั้ง initial entry และ adjustment; ลดอีกครึ่งเมื่อ loss ถึงครึ่ง limit |
| `principal_protection_house_money_only` | จำกัด stake ใหม่ด้วย realized profit budget หัก open losses และ stake ที่ผูกอยู่; ไม่ใช่การแยกเงินในธนาคารหรือรับประกันเงินต้น |
| `max_pyramiding_levels` | สูงสุดตามโค้ด 3 ระดับ และไม่เกินค่าที่ตั้ง |
| `auto_breakeven_trigger_pct`, `auto_breakeven_lock_pct` | trigger ต้องสูงกว่า lock; แปลง stop ด้วย Freqtrade helper |
| `port1_ratio_pct`, `port2_ratio_pct` | ต้องรวม 100%; เป็นสัดส่วน policy ไม่ใช่คำสั่งโอนเงิน |
| `time_stop_hours` | default 6 ใน strategy; ตั้งใน policy file ได้ |

Preset หน้าเว็บ: Conservative 95/5, daily target/loss 0.6%/0.5%; Balanced 85/15, 1.5%/1.5%; Aggressive 75/25, 3.5%/3.0% ต้องกดบันทึกจึงมีผล ค่าเป้าหมายเป็นเงื่อนไขควบคุม ไม่ใช่ผลตอบแทนคาดการณ์

**HALT** เขียน lock เพื่อบล็อกการเปิดและเพิ่มสถานะ, ไม่ `pkill` worker/Freqtrade และไม่เปลี่ยน config Live เป็น Dry-run กลางงาน Yield/Cross จัดการ hedge/compensation ของขาที่เริ่มแล้วก่อนหยุด slice ต่อไป, Alpha ยัง exit/stop ได้, ETF ยังขายลดพอร์ตได้แต่ไม่ซื้อเพิ่ม ปลด HALT ไม่ล้าง daily lock หรือ unresolved account hold

HALT ไม่ได้ cancel ทุก open order หรือปิดทุก position ที่ broker ตรวจสถานะจริงและทะเบียนคำสั่งเสมอเมื่อต้อง maintenance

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

[barbell-master-policy](skills/barbell-master-policy/SKILL.md) เป็นข้อความกำกับ AI ไม่ใช่กฎทุกข้อที่ runtime enforce แล้ว เช่นกำหนดให้คืนค่าธรรมเนียมภายใน 5 วัน, แยกกำไร 80/20 หรือพัฒนาตัวเองตอนเที่ยงคืน ยังไม่มี implementation ครบใน engine Guard นับ fundingTimestamp ที่แตกต่างกัน ไม่รับรองว่ารอบจ่ายของทุกตลาดเท่ากับ 8 ชั่วโมง

OpenSpace ถูกเตรียมเป็น dependency แต่ไม่มีโค้ดใน repo นี้ที่เรียก evolution API ตามเวลา Yield/Cross executors เดิมยังใช้ CCXT โดยตรง ส่วนแท็บ Hummingbot เรียก API, scripts/controllers และ Gateway เป็นอีกเส้นทางหนึ่ง จำนวน tools/strategies, ค่าใช้บริการ AI และความสามารถของ client ต้องตรวจจาก upstream/บัญชีที่ใช้ ไม่รับรองว่าใช้งาน LLM ได้ฟรีหรือมีจำนวน tools คงที่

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
│   ├── hummingbot_routes.py       # authenticated Hummingbot API routes + guard
│   ├── preview.py                 # static preview ที่ไม่ import trading code
│   ├── index.html
│   ├── requirements.txt
│   └── static/                    # CSS, JS, favicon, demo fixtures
├── executors/
│   ├── delta_neutral_executor.py
│   ├── cross_exchange_arb_executor.py
│   ├── yield_auto_guard_daemon.py
│   ├── job_worker.py
│   └── etf_barbell_engine.py
├── quant_core/                    # journal, locks, crypto execution, accounting
├── deploy/hummingbot/             # pinned Docker stack, patches, guarded scripts
├── scripts/setup_hummingbot.py    # ติดตั้ง infrastructure โดยไม่เริ่มบอท
├── requirements/                  # pinned dependency locks
├── .github/workflows/tests.yml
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
| `~/yield-executor/` | executor runtime และ job worker |
| `~/quant-dashboard/` | Dashboard runtime: server, HTML, static assets |
| `~/.vibe-trading/.dashboard_token` | PIN ที่ backend สร้าง/installer เตรียม |
| `~/.vibe-trading/.broker_secrets.env` | Alpha/Alpaca/legacy broker keys และ ntfy |
| `~/.vibe-trading/exchange_credentials.json` | Yield/Cross credentials แยก exchange |
| `~/.vibe-trading/lib/quant_core/` | shared runtime package |
| `~/.vibe-trading/execution.sqlite` | immutable jobs, order intents/fills, holds และ snapshots |
| `~/.vibe-trading/signals/alpha_risk_{paper,live}.json` | runtime risk locks และ P&L; policy แยกไฟล์ |
| `~/.vibe-trading/HALT_ALL_TRADING.lock` | สถานะหยุดฉุกเฉิน |
| `~/.vibe-trading/signals/yield_vault_target.json` | งาน/ค่าตั้งต้นของ Yield |
| `~/.vibe-trading/signals/yield_execution_log.jsonl` | log ของ Yield และ Cross-exchange |
| `~/.vibe-trading/signals/yield_guard_state.json` | ผล Guard รอบล่าสุด |
| `~/.vibe-trading/signals/alpha_rocket_signals.json` | bias ให้ Freqtrade |
| `~/.vibe-trading/signals/risk_governor.json` | policy (runtime แยกไฟล์ตาม mode) |
| `~/.vibe-trading/signals/etf_portfolio_state.json` | ผลวิเคราะห์ ETF ล่าสุด ไม่ใช่ holdings จาก broker |
| `~/.vibe-trading/skills/`, `memory/` | policy/skill และ memory files สำหรับเครื่องมือภายนอก |
| `~/OpenSpace`, `~/hummingbot`, `~/hummingbot-deploy` | dependencies/source สำหรับต่อยอด |
| `~/hummingbot-stack/` | Hummingbot runtime, config, credentials, scripts และ archives |
| `~/.vibe-trading/hummingbot_connection.json` | การเชื่อมต่อ API และ Live gate; มีรหัส ห้าม commit |
| `~/.vibe-trading/hummingbot_operations.json` | คำขอ, ผล unknown/submitted, การสำรองวงเงิน |
| `~/.vibe-trading/hummingbot-guard/lease.json` | สิทธิ์ทำงานแบบหมดอายุที่ bot containers อ่านได้ |

ไฟล์ source กับ runtime เป็นคนละชุด การแก้ strategy ใน repository ไม่ได้แก้ไฟล์ที่ Freqtrade service โหลดอยู่ทันที และ dashboard ที่รันจาก repo ยังอ้าง runtime paths ใต้ home หลายจุด

### 9.3 API contract โดยย่อ

ทุก endpoint ในตารางต้องมี `X-Dashboard-Key` ส่วน `/` และ `/static/*` เป็นหน้า shell/assets ที่ไม่ต้องใส่ PIN

| Method / Endpoint | หน้าที่ / ผลข้างเคียง |
| --- | --- |
| GET `/api/overview` | config, masked keys, install flags; ไม่ใช่ broker health |
| GET `/api/funding-rates` | public funding quotes ที่ผ่าน freshness check |
| POST `/api/keys` | atomic credentials ตาม exchange และ Alpha sync; ไม่ส่ง order |
| POST `/api/yield-config` | บันทึก target; `run_now=true` ต้องมี request_id แล้วส่ง immutable job |
| POST `/api/cross-exchange-arb`, `/api/etf-rebalance` | ต้องมี request_id; คืน queued/job_id หรือผลเดิม |
| GET `/api/jobs` | งานล่าสุดและผล execution |
| POST `/api/jobs/{job_id}/reconcile` | อ่าน broker ตรวจงานเก่า ไม่ส่ง order; queued ถูกยกเลิก |
| GET `/api/portfolio?mode=paper&scope=alpha` | recorded snapshots; scope alpha/etf/yield, mode paper/live |
| POST `/api/alpha-signals` | bias พร้อม expiry; valid_for_minutes default 120 |
| POST `/api/risk-governor` | validate และ atomic policy update |
| POST `/api/halt?enable=true` | graceful HALT; false ปลดเฉพาะ HALT |
| GET `/api/yield-guard` | อ่าน cached state อย่างเดียว |
| POST `/api/yield-guard/refresh` | observe-only scan ไม่มี unwind |
| GET `/api/etf-barbell` | public analysis; ไม่ส่ง order |
| GET `/api/daily-report?mode=paper` | realized Alpha ledger ของ mode เดียว; demo=true เป็นตัวอย่าง |
| POST `/api/daily-report/notify` | ส่งรายงานไป ntfy เมื่อผู้ใช้สั่ง |
| POST `/api/skill` | บันทึก policy text ไม่ execute ข้อความนั้น |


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

การหยุด service ไม่เท่ากับปิดสถานะที่ exchange HALT ใหม่ไม่ฆ่า process; หาก maintenance ต้องหยุด service ให้ใช้ `systemctl` หลังตรวจงานค้าง

### อัปเดตโค้ด

1. ตรวจ `git status` และสำรอง config, policy, keys และฐานข้อมูลก่อน
2. ดึง revision ที่ต้องการด้วย `git pull --ff-only` บน checkout ที่ไม่มีงานค้างขัดกัน; จด commit ที่ใช้งานด้วย `git rev-parse HEAD`
3. ทดสอบใน environment แยกก่อนคัดลอก runtime และบันทึก dependency versions ที่ผ่านทดสอบ
4. คัดลอกเฉพาะส่วนที่ต้องอัปเดต แล้ว restart service ที่เกี่ยวข้องหลังตรวจ mode/config

ตัวอย่างอัปเดต **core และ dashboard รุ่นนี้** จาก root ของ repo ใน maintenance window:

```bash
mkdir -p "$HOME/.vibe-trading/lib"
cp -R quant_core "$HOME/.vibe-trading/lib/"
cp executors/*.py "$HOME/yield-executor/"
cp strategies/AlphaRocketPyramiding.py "$HOME/freqtrade-alpha/user_data/strategies/"
"$HOME/Vibe-Trading/.venv/bin/pip" install -r requirements/dashboard.lock
cp dashboard/server.py dashboard/index.html "$HOME/quant-dashboard/"
cp -R dashboard/static "$HOME/quant-dashboard/"
sudo systemctl restart quant-dream-dashboard quant-dream-yield-guard quant-dream-freqtrade
```

ไม่ควรรัน installer ซ้ำเป็นค่าเริ่มต้นสำหรับทุก update เพราะยัง pull research dependencies และคัดลอก skill files; รุ่นนี้คง .env/MCP/service ที่มีอยู่แล้ว แต่ควรตรวจ unit/drop-in, config และ mode ก่อน restart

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
| Freqtrade ไม่เข้า order | ตรวจ bias, breakout/volume, HALT, loss gate, wallet และ order status; ต้องมีสัญญาณไม่หมดอายุ, policy/ทุนอ้างอิงครบ และ quotes สด; ค่า seed เป็น neutral |
| OKX/กระดานอื่น auth ไม่ผ่าน | ตรวจ auth fields ที่ exchange ต้องการ; กรอก passphrase แยกตาม exchange; รายชื่อ allowlist ไม่ใช่ผลทดสอบ live |
| เปลี่ยนคีย์แล้ว process ยังใช้ค่าเก่า | ตรวจ environment override; Yield/ETF อ่านใหม่รายงาน ส่วน Alpha ต้อง restart Freqtrade หลังตรวจงานค้าง/โหมด |
| Funding/ETF fetch error | ดูข้อความ error และอายุข้อมูล; ระบบแสดง unavailable/stale และหยุด execution ที่ต้องใช้ข้อมูลนั้น |
| ntfy ไม่ส่ง | ตรวจ topic และ network; API แจ้งว่าไม่ได้ตั้ง topic ไม่ได้แปลว่าส่งถึงมือถือแล้ว |
| ไม่มี AI ทำงานทุก 4/8 ชั่วโมง | repo ไม่มี scheduler ของ AI เหล่านั้น ต้องตั้ง runtime/client ภายนอกเอง |

<a id="testing"></a>
## 11. การทดสอบ

Unit/API tests ใช้ temporary state และ broker fakes; runner บล็อก external network ไม่อ่าน credentials ของผู้ใช้:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements/test.lock
.venv/bin/python tests/test_system.py
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/test_dashboard_browser.py
```

- `test_execution.py`: partial fills, compensation rejection, accepted-then-timeout, deduplication, persistent holds, reconciliation, contract size, actual-position close, HALT ระหว่างขา และ multi-exchange credentials
- `test_engines.py`: ETF holdings-based delta/repeated noop/pending/reject, market failure, funding streak, shared Alpha risk gate, cash-weighted P&L และ state corruption
- `test_dashboard.py`: authentication, mode separation, atomic settings, immutable payloads, passphrase, no-trade GET และ ledger history
- `test_dashboard_browser.py`: local fixtures; TradingView ถูก stub, ตรวจ responsive layouts, request IDs, order timeline, snapshots/empty state, error/confirmation; `--screenshots` บันทึกภาพ, `--axe /absolute/path/axe.min.js` เพิ่ม accessibility checks

ตรวจ compatibility กับ Freqtrade จริงใน venv แยก โดยใช้ SQLite in-memory และราคา mock:

```bash
python3.12 -m venv .venv-freqtrade
.venv-freqtrade/bin/pip install -r requirements/freqtrade.lock
.venv-freqtrade/bin/python tests/smoke_freqtrade.py
```

ไม่มีการรัน `freqtrade trade` หรือส่งคำสั่ง broker ใน smoke test ส่วน `tests/test_system.py` ถูกแทนที่จากชุดเก่าที่เคยแตะ home/process จริงแล้ว CI รัน unit/browser และ Freqtrade compatibility แยก jobs

```bash
bash -n install.sh harden-security.sh setup-keys.sh
python3 -m py_compile dashboard/server.py dashboard/preview.py quant_core/*.py executors/*.py strategies/*.py
git diff --check
```

<a id="known-limitations"></a>
## 12. สถานะการแก้และข้อจำกัดที่เหลือ

ปัญหา P1/P2 ที่พบใน [รายงานตรวจเดิม](docs/project-review-2026-10-29.md) ถูกปรับตาม [บันทึกการแก้ไข](docs/execution-safety.md): actual fills/holdings, graceful HALT, shared risk gate, USD accounting, fail-closed market data, ETF rebalance delta, durable jobs/locks, exchange-specific credentials และ pinned test environments

ข้อจำกัดที่ยังต้องทดสอบกับสภาพแวดล้อมใช้งาน:

1. ทดสอบ live adapter แต่ละ exchange/account mode, fee currency, precision, min notional, order lookup retention และ reduce-only semantics; mocks กับการโหลด Freqtrade จริงไม่ทดแทน broker Paper/UAT
2. หาก order อยู่เกินช่วง lookup 100 รายการ, fee หาย, account เปลี่ยน, มี manual trade หรือสถานะสองขาไม่สมดุล ระบบคง hold; ไม่มีคำสั่ง repair/ปลดล็อกแบบเดาสุ่ม
3. Account lock ผูก API key ไม่สามารถกันการใช้คีย์อีกตัวของบัญชีเดียวกันหรือ bot นอกระบบ; cap เป็นรายกระดานของ crypto job ไม่ใช่รวมทั้งองค์กร
4. ไม่ดึงธุรกรรมรับ Funding ของ Yield; ไม่แสดง fixed interest เป็นกำไรจริง รายงาน % ใช้ทุนอ้างอิง ไม่ใช่ account return ที่ปรับเงินฝาก/ถอน
5. ETF daily feed มี freshness ceiling 5 วัน และ tolerance rebalance $5; ต้องทดสอบ fractionability, settled cash, holidays และ order fills ใน Alpaca Paper ก่อน
6. Equity history เริ่มจาก snapshots ที่บันทึกหลังอัปเดต ไม่มีการ backfill เส้นสมมติ; Yield snapshot ครอบคู่ล่าสุดที่ตรวจ ไม่ใช่รวมทุกคู่ทุกบัญชี
7. ยังไม่ได้ทดสอบติดตั้ง full stack บน VPS หรือ end-to-end ของ external AI/MCP/OpenSpace; installer ไม่ได้สร้าง AI scheduler ส่วน Hummingbot ผ่าน API/MQTT/CEX Paper/Gateway quote smoke tests บน macOS แต่ยังไม่ผ่าน Live/wallet/LP UAT
8. Backtest callbacks ที่ต้องใช้ fresh ticker/runtime policy ต้องจัด data provider ให้เหมาะกับช่วง historical; ยังไม่อ้างผลกำไรหรือ validation จาก backtest
9. Hummingbot ยังไม่มี daily loss ที่คงข้าม restart, risk cap รวมทุก engine, market-data freshness policy ทุก connector และบัญชีผลตอบแทนรวมที่รวม Funding/gas/เงินฝากถอน; ดู [สิ่งที่ต้องทำก่อนใช้เงินจริง](docs/capital-preservation.md)

เอกสารปรับตาม source เมื่อ **30 ตุลาคม 2026** การเปลี่ยนเป็น private ควบคุมการเข้าถึง repository แต่ไม่ได้ปิด public dashboard หรือเพิกถอนสำเนาที่ผู้อื่นเคย clone
