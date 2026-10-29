# Image prompts and provenance

Created with the built-in imagegen tool, then reviewed for Thai readability and financial/architecture accuracy. These are explanatory illustrations, not performance evidence. Images were copied into this repository; generated originals were preserved.

Final assets: [repository roles](images/repository-roles-th.png), [income mechanisms](images/income-mechanisms-th.png).

## roles

Use case: infographic-diagram. Create one polished, accurate Thai educational infographic for the existing Quant Dream Team software project. Landscape 3:2, high resolution, generous whitespace, warm ivory paper, dark forest-green text, restrained sage and amber accents. Professional editorial diagram with simple line icons, crisp large Thai sans-serif type, no robots, neon, fake financial charts, glossy 3D, stock photography or decorative money piles. All Thai must be spelled exactly as provided and legible. Use only the supplied visible wording. This is an explanatory map, not a product advertisement.

Top title, exact: "Git ที่นำมาใช้: ใครทำอะไร"
Subtitle: "Quant Dream Team • อ้างอิงโค้ด 29 ต.ค. 2026"

Upper two-thirds: clear architectural map. On the left, one research box with a magnifying-glass icon:
"Vibe-Trading"
"วิจัยตลาด • Backtest • MCP"
Small amber status label: "ต้องเชื่อม AI client"
A dashed arrow labeled "ข้อมูล / สัญญาณ" goes from this box to a central controller box:
"Quant Dream Team"
"Dashboard • คุมความเสี่ยง • บันทึกผล"
The central box branches into three distinct horizontal execution routes, each with simple directed arrows and generous gaps:
1. "Yield / Cross Funding" → "CCXT" → "Crypto exchange"
2. "Alpha Rocket" → "Freqtrade" → "Crypto exchange"
3. "ETF Barbell" → "Alpaca" → "หุ้น / ETF"
Under CCXT and Freqtrade, use a small identical label "ติดตั้งผ่าน pip".
Under Alpaca: "Broker API".
A small legend under the routes: "ลูกศรทึบ = เส้นทางคำสั่งในโค้ด" and "ลูกศรประ = ต้องตั้งค่าเชื่อมต่อ"

Lower third: a separate lightly amber shaded band, with NO execution arrows connecting these items to any exchange. Heading:
"Clone เตรียมไว้ • ยังไม่ต่อเข้าทางซื้อขายหลัก"
Three evenly spaced cards:
"OpenSpace"
"ค้นหาและพัฒนา Skill"
"ไม่มี evolution loop ในโปรเจกต์นี้"

"Hummingbot"
"Market making / Arbitrage"
"ยังไม่เปิด service"

"hummingbot/deploy"
"ติดตั้ง Condor / Hummingbot API"
"ยังไม่รันชุดติดตั้ง"

Bottom footnote, readable dark text:
"Clone 4 repositories • Freqtrade และ CCXT เป็น packages"
"แผนภาพอธิบายโค้ด ไม่ใช่การยืนยันว่าบอทกำลังรันหรือมีกำไร"

Maintain very clear visual hierarchy. Avoid implying that OpenSpace or Hummingbot is active, or that Vibe-Trading automatically issues live orders. All three solid execution routes represent implemented code paths, not proof of live deployment.

## income

Use case: infographic-diagram. Create a clear, accurate Thai financial-mechanism explainer for Quant Dream Team. Portrait 2:3, high resolution. Six equally sized illustrated panels in two columns and three rows. Editorial ivory background, dark forest-green typography, sage and restrained amber details, large beautifully legible Thai sans-serif type, simple functional line illustrations. Match an understated software engineering guide. No robots, neon, glossy 3D, trophy icons, promise of wealth, fictional performance charts, guaranteed returns, or marketing badges. Every arrow must explain who pays or which trade creates the possible return. Use exactly the supplied visible labels.

Title: "ระบบหาเงินจากอะไร?"
Subtitle: "เข้าใจแหล่งรายได้ ก่อนดูตัวเลขกำไร"

Panel 1: "1  Yield Vault"
"ซื้อ Spot + Short Perp"
Draw the two hedge legs, then a separate funding payment arrow labeled "Funding บวก: Long จ่ายให้ Short".
Example line: "สัญญา 1,000 USDT × 0.01% = 0.10 USDT / รอบ"
Small note: "มูลค่าสัญญา ไม่ใช่ทุนรวม"

Panel 2: "2  Cross Funding"
"รับส่วนต่าง Funding สองกระดาน"
Two exchange boxes labeled "Long: 0.005%" and "Short: 0.020%".
Example line: "ส่วนต่าง 0.015% × 1,000 = 0.15 USDT"
Small note: "สมมติรอบเดียวกัน 8 ชั่วโมง"

Panel 3: "3  Alpha / Freqtrade"
"กำไรจากทิศทางราคา"
A simple labeled transaction sequence "ซื้อ 100" → "ขาย 103" → "ส่วนต่าง 3".
Small note: "ทิศทางผิดก็ขาดทุน"

Panel 4: "4  ETF Barbell"
"ราคาเพิ่ม + เงินจ่ายจากกองทุน"
Use a fund-unit icon splitting into two clear arrows: "ขายได้สูงกว่าทุน" and "เงินจ่ายตามนโยบายกองทุน".
Small note: "ไม่ได้มีเงินจ่ายทุกกองทุน"

Panel 5: "5  Hummingbot"
"Market making / Arbitrage"
Illustrate two completed transactions "ซื้อ 99.90" → "ขาย 100.10" → "ส่วนต่าง 0.20".
Small note: "ต้องสำเร็จทั้งสองขา"
Second note: "ยังเสี่ยงถือสินทรัพย์ค้าง"

Panel 6: "6  DeFi / LP"
"ผู้ Swap จ่ายค่าธรรมเนียม"
Draw a trader making a Swap → liquidity pool → liquidity provider receiving part of the fee.
Caption: "LP ได้ส่วนแบ่งค่าธรรมเนียม"
Small note: "มีค่า gas และ impermanent loss"
Status: "Gateway เชื่อมแล้ว • LP ยังไม่เปิดเงินจริง"

Bottom full-width band in calm readable amber:
"ตัวเลขเป็นตัวอย่างสมมติก่อนต้นทุน ไม่ใช่ผลเทรดจริง"
"ต้องคิดค่าธรรมเนียม Slippage และค่าเดินระบบ"
"ผลจริงอาจขาดทุน • Live ยังปิดอยู่"

No invented percentages, no extra text, no implication that all six mechanisms are currently running or profitable. Funding examples are on equal 1,000 USDT derivative notionals. The financial transfers are conceptual; the 0.01% and other rates are hypothetical and not predictions.

## income_edit

Edit this Thai infographic. Preserve its beautiful cream, forest green and amber style, all six panels, and the numerical examples. Correct two critical financial inaccuracies. In panel 1, remove the arrow and line implying the Spot long pays funding to the Perp short. The Spot leg does NOT pay funding. Instead write clearly under the two assets: "Spot: ไม่จ่าย Funding" and "Short Perp: รับเมื่อ Funding บวก". If showing a payment arrow, it must come from a separate small label "ผู้ถือ Long Perp ในตลาด" to "Short Perp" only, never from Spot. In panel 2, DELETE the yellow label "Funding: A จ่ายให้ B" and the arrow between the two exchanges; these are independent payments. Under Exchange A, write "Long จ่าย 0.005%" and under Exchange B write "Short รับ 0.020%". Label the difference "รับสุทธิ 0.015% ก่อนต้นทุน", retaining 0.15 USDT on notional 1,000 and hypothetical same eight-hour period. No exchange A pays exchange B. All other panels unchanged, including that LP is not activated with real money. Keep professional typography crisp Thai, no cut-off text.

## roles_edit

Update this Thai architecture infographic to reflect implemented Hummingbot integration. Maintain the premium cream and forest-green editorial diagram style, accurate readable Thai and generous spacing. May redesign the entire layout into a landscape 3:2 canvas to fit. Title "Git ที่นำมาใช้: ใครทำอะไร". Subtitle "Quant Dream Team • สถานะ 30 ต.ค. 2026". Left Vibe-Trading research/backtest/MCP box, label "ต้องเชื่อม AI client", dashed arrow data/signals to central Quant Dream Team Dashboard / risk controls / journal. Four solid outgoing branches from central box: (1) Yield / Cross Funding → CCXT (pip) → Crypto exchange. (2) Alpha Rocket → Freqtrade (pip) → Crypto exchange. (3) ETF Barbell → Alpaca API → หุ้น / ETF. (4) Hummingbot API → Hummingbot bot → CEX; plus Hummingbot API → Gateway → DeFi. The fourth branch is newly implemented, add restrained badge "Paper ทดสอบแล้ว • Live ล็อกอยู่". Distinguish Hummingbot runtime official Docker images pinned by digest from installer-cloned sources. At bottom a smaller two-box pale-amber area titled "Source ที่เตรียมไว้ แต่ยังไม่รันใน workflow": OpenSpace "ค้นหาและพัฒนา Skill • ไม่มี evolution loop"; hummingbot/deploy "ชุดติดตั้ง Condor / Hummingbot API • โปรเจกต์นี้ติดตั้ง API โดยตรง". Do NOT say Hummingbot is unconnected or only cloned anymore. Footer: "installer clone 4 repositories • Freqtrade / CCXT ติดตั้งผ่าน pip • Hummingbot runtime ใช้ Docker". One-line legend solid arrows=implemented code path, dashed=needs external client configuration; do not imply all engines are trading live or making money. Footnote "มีเส้นทางในโค้ด ไม่ได้ยืนยันว่ากำลังซื้อขายหรือมีกำไร".

## roles_final_edit

Edit only the Hummingbot branch of this Thai architecture infographic. It currently incorrectly omits Gateway between the bot and DeFi. Preserve all other text, panels, exact spelling, layout, and colors. Within the light sage Hummingbot band, keep the upper arrow from Hummingbot bot to CEX. For the lower route, insert a clearly readable box labeled "Gateway" between Hummingbot bot and DeFi: Hummingbot bot → Gateway → DeFi. You may compact the bot Docker sub-label or increase this band's height to make space; do not remove API, the Live locked badge, or other branches. The word Gateway must visibly appear, because it is the blockchain bridge, not a direct bot-to-DeFi connection. Keep Thai typography crisp.
