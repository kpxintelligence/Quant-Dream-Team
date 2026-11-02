#!/usr/bin/env python3
"""Render already frozen results; this script does not select or run strategies."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LABELS={'selected_portfolio':'พอร์ตที่เลือก: ETF rotation / trigger รวม 800,000',
        'selected_cost_stress':'พอร์ตเดิม: เพิ่ม fee/slippage เท่าตัว',
        'carry':'Funding carry: ไม่มีสัญญาณเข้า จึงถือเงินสด',
        'pair':'BTC–ETH: ไม่ผ่านช่วงพัฒนา จึงเลือก CASH',
        'etf':'ETF เดี่ยว: trigger 1 ล้านบาท (diagnostic)',
        'previous_breakout':'Breakout เดิม: ช่วง 2026 เดียวกัน'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=ROOT/'docs/reports/diversified-profit-2026')
    a=p.parse_args();out=a.directory;r=json.loads((out/'report.json').read_text());s=json.loads((out/'selection.json').read_text())
    selected=r['cases']['selected_portfolio'];m=selected['metrics'];n=m['months']
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    plt.rcParams.update({'font.size':10,'font.family':'DejaVu Sans'})
    fig,ax=plt.subplots(2,1,figsize=(12,9),layout='constrained')
    for key,label,color in [('selected_portfolio','Selected ETF rotation','#175d78'),('selected_cost_stress','Same strategy, double costs','#a07a54'),('previous_breakout','Previous breakout, same period','#8b9395')]:
        daily=r['cases'][key]['daily'];ax[0].plot([datetime.fromisoformat(d['date']) for d in daily],[d['equity'] for d in daily],label=label,color=color,lw=1.8)
    ax[0].axhline(10_000_000+250000*n,color='#b75c4f',ls='--',label='9-month total-profit target (not monthly proof)')
    ax[0].set_title('Jan–Sep 2026 | THB 10m | separately frozen selection',loc='left',fontweight='bold')
    ax[0].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e6:.1f}m'))
    ax[0].legend(fontsize=8,loc='lower left');ax[0].set_ylabel('Equity (THB)')
    months=selected['monthly'];ax[1].bar([v['month'][5:] for v in months],[v['pnl'] for v in months],color=['#175d78' if v['pnl']>0 else '#b75c4f' for v in months])
    ax[1].axhline(250000,color='#b75c4f',ls='--');ax[1].axhline(0,color='#9fa8ad',lw=.7)
    ax[1].text(.98,.88,'THB 250,000 required EVERY month',transform=ax[1].transAxes,ha='right',color='#8c493e')
    ax[1].set_title('Realized net P&L: January profit, then risk halt and cash',loc='left')
    ax[1].set_xlabel('Month (UTC)');ax[1].set_ylabel('Monthly P&L (THB)');ax[1].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1000:,.0f}k'))
    for axis in ax:axis.spines[['top','right']].set_visible(False);axis.grid(axis='y',alpha=.15)
    fig.savefig(out/'comparison.png',dpi=160);plt.close(fig)
    esc=html.escape;fmt=lambda v:f'{v:,.2f}'
    table=[];markdown=[]
    for k,c in r['cases'].items():
        z=c['metrics'];cells=[LABELS[k],fmt(z['pnl']),fmt(z['average_monthly']),f"{z['hits']}/{z['months']}",fmt(z['adverse_dd']),f"{z['close_dd_pct']:.2f}%",'หยุดแล้ว' if z['hard_halt'] else 'ไม่หยุด','ผ่าน' if z['risk_pass'] else 'ไม่ผ่าน']
        table.append('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in cells)+'</tr>');markdown.append('| '+' | '.join(cells)+' |')
    monthrows=''.join('<tr>'+''.join('<td>'+v+'</td>' for v in [v['month'],fmt(v['pnl']),fmt(v['realized']),'ถึงเป้า' if min(v['pnl'],v['realized'])>=250000 else 'ไม่ถึง'])+'</tr>' for v in months)
    pchoice=next(v for v in s['portfolio_trials'] if v['id']==s['portfolio_id'])
    devrows=''.join('<tr>'+''.join('<td>'+v+'</td>' for v in [y,fmt(z['pnl']),fmt(z['average_monthly']),f"{z['hits']}/12",fmt(z['adverse_dd']),'หยุดแล้ว' if z['hard_halt'] else 'ไม่หยุด'])+'</tr>' for y,z in pchoice['years'].items())
    body=f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ค้นหากลยุทธ์หลายแหล่งกำไร · Quant Dream Team</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f3ef;color:#1c3038;font:16px/1.75 system-ui,sans-serif}}main{{max-width:1160px;margin:auto;padding:40px 24px 64px}}h1{{font-size:clamp(26px,4.3vw,42px);line-height:1.3}}h2{{font-size:24px;margin-top:36px}}.eyebrow{{font-size:12px;letter-spacing:.1em;color:#647880}}.notice{{background:#fff;border-left:5px solid #b75c4f;padding:18px 22px}}.notice strong{{font-size:22px}}.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin:24px 0}}article{{background:#fff;padding:20px;border-top:3px solid #175d78}}article h3{{font-size:19px;margin:0 0 12px}}small{{color:#60747c}}img{{display:block;width:100%;height:auto;background:white}}.scroll{{overflow:auto;background:white;border:1px solid #d4dcdd}}table{{border-collapse:collapse;min-width:900px;width:100%;font-size:14px}}td,th{{padding:12px 14px;border-bottom:1px solid #dae1e1;text-align:right;vertical-align:top}}td:first-child,th:first-child{{text-align:left;min-width:235px}}th{{background:#e8edeb}}a{{color:#155f7a}}code{{overflow-wrap:anywhere;font-size:14px}}@media(max-width:760px){{.cards{{grid-template-columns:1fr}}main{{padding:24px 14px}}.notice{{padding:14px}}}}</style>
<main><div class="eyebrow">QUANT DREAM TEAM · DIVERSIFIED STRATEGY RESEARCH</div><h1>หากำไรจากหลายกลไก<br>เป้าหมายยังเป็น 250,000 บาททุกเดือน</h1>
<div class="notice"><strong>ยังไม่ผ่านเป้ารายได้รายเดือน</strong><p>พอร์ตที่เลือกทำกำไรสุทธิ {fmt(m['pnl'])} บาทใน 9 เดือน แต่กำไรเกิดเดือนมกราคม จากนั้นหยุดตามงบขาดทุน เดือนที่ถึงเป้ามีเพียง {m['hits']}/{n} เดือน ค่าเฉลี่ย {fmt(m['average_monthly'])} บาทจึงไม่ใช่รายได้ที่ได้รับทุกเดือน</p></div>
<div class="cards"><article><h3>1 · รับ funding</h3><p>ซื้อ spot และ short perpetual จำนวนเท่ากัน รับเงินจากผู้จ่าย funding โดยหักต้นทุนสองขาและความเปลี่ยนแปลง basis</p><small>เลือกจากอัตราที่ชำระแล้ว ไม่ใช้ APR โฆษณา ผลช่วงใหม่ไม่มีสัญญาณผ่านเกณฑ์เข้า</small></article><article><h3>2 · เทรดส่วนต่าง BTC–ETH</h3><p>ซื้อฝั่งที่อ่อนกว่าและ short อีกฝั่ง เมื่อความสัมพันธ์ห่างจากกรอบ โดยมีเงื่อนไขออกเมื่อความสัมพันธ์ไม่กลับตามคาด</p><small>ผลช่วงพัฒนาขาดทุนรวม จึงเลือก CASH ไม่เปิดเสี่ยงเพื่อให้มีบอทครบชุด</small></article><article><h3>3 · สลับตลาดด้วย ETF</h3><p>เลือกแนวโน้มระหว่าง SPY, QQQ, GLD, TLT, DBC และ SGOV ใช้ volatility กำหนดขนาด แล้วปิดสถานะสิ้นเดือนเพื่อรับรู้ผลจริง</p><small>ได้ตัวเลือก etf-252-1 ใช้ momentum 252 sessions และ SMA200; จัดสรรทุนให้ engine นี้ แต่ภายในยังมีเงินสดและส่วนป้องกันความเสี่ยง</small></article></div>
<h2>ทุนกับงบขาดทุนเป็นคนละตัวแปร</h2><p>ทดสอบ 18 แบบและ 35 สัดส่วนทุนก้อนเดียว 10 ล้านบาท เลือกจากปี 2022–2025 ก่อนตรวจมกราคม–กันยายน 2026 กันงบ trigger รวม 800,000 บาท และให้ผลที่เกิดขึ้นจริงรวม gap/ต้นทุนยังไม่เกิน 1 ล้านบาท การ halt ของส่วนหนึ่งเป็นมาตรการควบคุม ไม่ได้ทำให้ตัวเลขขาดทุนหายไป</p>
<p><b>พอร์ตที่เลือก:</b> {esc(s['portfolio_id'])} · ทุนเข้า ETF rotation 100% (engine ลงทุนไม่เกิน 90% และปรับส่วนเสี่ยงตาม volatility) · ขอบเขต drawdown {fmt(m['adverse_dd'])} บาท · drawdown จากมูลค่าที่สังเกต {m['close_dd_pct']:.2f}% · หยุดเปิดรายการใหม่ตลอดช่วงหลังชน trigger</p>
<a href="comparison.png"><img src="comparison.png" alt="เปรียบเทียบพอร์ตที่เลือกกับ breakout เดิมในช่วงเดียวกัน และกำไรที่รับรู้แต่ละเดือน"></a>
<h2>เปรียบเทียบช่วงใหม่เดียวกัน: มกราคม–กันยายน 2026</h2><div class="scroll" tabindex="0" aria-label="ตารางเปรียบเทียบ เลื่อนแนวนอนได้"><table><thead><tr><th>กรณีทดลองแยกกัน</th><th>กำไรรวม ฿</th><th>เฉลี่ย/เดือน ฿</th><th>เดือนถึงเป้า</th><th>ขอบเขต DD ฿</th><th>Observed DD</th><th>Halt</th><th>กรอบ 1 ล้าน/10%</th></tr></thead><tbody>{''.join(table)}</tbody></table></div>
<p>แต่ละแถวเริ่มด้วย 10 ล้านบาทแยกกัน ห้ามบวกกำไรระหว่างแถว Carry ถือเงินสดเพราะไม่มีเงื่อนไขเข้า ส่วน Pair เป็น CASH เพราะไม่ผ่านการคัดช่วงพัฒนา ไม่ใช่การรายงานว่าบอท Pair เทรดจริงแล้วขาดทุนเพียงค่าเดินระบบ</p>
<h2>เงินกำไรที่เกิดขึ้นในแต่ละเดือน</h2><div class="scroll" tabindex="0"><table><thead><tr><th>เดือน</th><th>กำไรตาม equity ฿</th><th>Realized สุทธิ ฿</th><th>250,000 บาท/เดือน</th></tr></thead><tbody>{monthrows}</tbody></table></div>
<h2>ปีที่ใช้เลือกกลยุทธ์ — ไม่ใช่ผลตรวจใหม่</h2><div class="scroll" tabindex="0"><table><thead><tr><th>ปีพัฒนา</th><th>กำไรรวม ฿</th><th>เฉลี่ย/เดือน ฿</th><th>เดือนถึงเป้า</th><th>ขอบเขต DD ฿</th><th>Halt</th></tr></thead><tbody>{devrows}</tbody></table></div>
<p>ผลปี 2024–2025 บางกรณีเกิน 250,000 บาทเมื่อคิดเฉลี่ย แต่จำนวนเดือนที่ถึงเป้าและปีขาดทุนยังชัดเจน จึงไม่ใช้ปีที่ดีที่สุดเป็นคำรับรองรายได้ ประวัติแต่ละปีเป็นบัญชีแยกปี ไม่ใช่พอร์ตต่อเนื่อง 4 ปี</p>
<h2>ขอบเขตของข้อสรุป</h2><p>หัก fee/slippage สมมติอย่างละ 0.05% ต่อขา, funding ที่เกิดจริง และค่าเดินระบบรวม 5,000 บาท/เดือนแล้ว Stress เพิ่ม fee/slippage เป็นอย่างละ 0.10% ไม่มีการถอนเงินหรือเติมทุน ภาษี FX/depeg, settlement, exchange failure และ downtime จริงยังไม่รวม ETF เป็นหน่วย total-return ซึ่ง reinvest เงินจ่ายในข้อมูล ไม่ใช่ ledger หุ้นของ broker</p>
<p>เดือนตุลาคม 2026 ยังทดสอบไม่ได้เพราะข้อมูล trade/mark ขาดวันและแหล่งรายวัน/รายชั่วโมงก็ไม่ครบ รายงานนี้จึงมี 9 เดือนเท่านั้น ไม่ annualize เพื่ออ้างครบหนึ่งปี รอบแรกและเหตุผลปรับวิธีแบ่ง risk budget ถูกเก็บไว้ใน <a href="round1/selection.json">หลักฐานรอบแรก</a> พร้อม source snapshot e31ad9a; การปรับวิธีใช้เฉพาะผลช่วงพัฒนา ก่อนเปิดดูผล holdout ของรอบแรก</p>
<p>Options แบบจำกัดขาดทุน, market making และ DeFi เป็นกลไกอื่นที่ควรศึกษาด้วยข้อมูลเฉพาะทาง แต่ยังไม่ใส่กำไรสมมติจาก option premium, order-book queue หรือ pool APR ลงในพอร์ตนี้</p>
<p><a href="README.md">ผลทุกกลยุทธ์และวิธีรันซ้ำ</a> · <a href="report.json">ผลจำลอง</a> · <a href="selection.json">ค่าที่ตรึงก่อนตรวจ</a> · <a href="validation.json">ผลตรวจบัญชี</a> · <a href="../../diversified-profit-protocol.md">กติกาและแหล่งอ้างอิง</a></p></main></html>'''
    (out/'index.html').write_text(body)
    trialrows=[]
    for trial in s['component_trials']:
        trialrows.append('| '+' | '.join([trial['id'],*[fmt(trial['years'][str(y)]['pnl']) for y in (2022,2023,2024,2025)],str(sum(z['hits'] for z in trial['years'].values()))+'/48'])+' |')
    (out/'README.md').write_text(f'''# ค้นหากลยุทธ์หลายกลไกสำหรับกำไร 250,000 บาททุกเดือน

**ยังไม่ผ่านเป้ารายเดือน**: พอร์ตที่เลือกได้ {fmt(m['pnl'])} บาทรวม 9 เดือน เฉลี่ย {fmt(m['average_monthly'])} บาท แต่กำไรเกิดในเดือนมกราคม และหยุดหลังชน risk trigger จึงมีเพียง {m['hits']}/{n} เดือนที่ได้ครบ 250,000 บาท ห้ามตีความค่าเฉลี่ยเป็นเงินเดือน

![ผลช่วงใหม่และกำไรรายเดือน](comparison.png)

| กรณีทดลองแยกกัน | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | เดือนถึงเป้า | ขอบเขต DD ฿ | Observed DD | Halt | กรอบ 1 ล้าน/10% |
|---|---:|---:|---:|---:|---:|---|---|
{chr(10).join(markdown)}

แต่ละกรณีใช้ 10 ล้านบาทของตนเอง ไม่บวกผลข้ามแถว Carry ไม่มีสัญญาณเข้าและ Pair ถูกคัดเป็น CASH จึงมีเพียงค่าเดินระบบ ไม่ใช่กำไรที่พิสูจน์แล้วของทั้งสามบอท

## วิธีหาเงินจริงของสามกลไก

- Carry: long spot + short perpetual เท่ากัน รับ funding เมื่อเป็นบวกและเกินต้นทุน พร้อมเฝ้า basis/margin; ไม่ได้กำไรจากเงินรับตอน short
- Relative value: long/short BTC–ETH มูลค่าใกล้กันเมื่อ log ratio ห่างกรอบ มี stop และจำกัดเวลาถือ ความสัมพันธ์อาจไม่กลับจึงไม่ใช่กำไรแน่นอน
- ETF rotation: momentum 252 sessions และ SMA200 เลือกจาก SPY, QQQ, GLD, TLT, DBC, SGOV ปรับขนาดตาม volatility; ภายใน engine ลงทุนไม่เกิน 90% และส่วนที่ไม่ผ่านเกณฑ์อยู่ SGOV/เงินสด

คัด 18 variants แล้ว 35 สัดส่วนจากปี 2022–2025 เลือก `{s['portfolio_id']}` โดยแยกเงินทุนจาก risk budget: trigger รวม 800,000 บาท ส่วนเผื่อก่อนขีดจำกัด 1 ล้านบาทถูกตรวจด้วยขอบเขต adverse drawdown จริง ไม่ปรับผลให้หยุดพอดีเพดาน ทุกส่วนปิดสถานะสิ้นเดือนและรวมค่าปิดแล้ว การถอนใช้และ settlement ยังไม่ถูกจำลอง

## ผลช่วงพัฒนาทุกแบบ (ยังไม่ผ่านการจัดทุนร่วมกันในขั้นนี้)

| Candidate | 2022 ฿ | 2023 ฿ | 2024 ฿ | 2025 ฿ | เดือนถึงเป้า |
|---|---:|---:|---:|---:|---:|
{chr(10).join(trialrows)}

ผลปีพัฒนาใช้เลือกค่าแล้ว ไม่ใช่หลักฐานใหม่ ปี 2026 ใช้เฉพาะ ม.ค.–ก.ย. เนื่องจากตุลาคมมีข้อมูล trade/mark ขาด ไม่ annualize และไม่อ้างว่าได้ครบปี ค่า fee/slippage อย่างละ 0.05% ต่อขา (stress 0.10%), ค่าเดินระบบพอร์ตรวม 5,000 บาท/เดือน, FX สมมติ 35 บาท/USD, USDT=USD ไม่รวมภาษี/FX จริง, depeg, exchange default และ downtime ไม่มีคำสั่งเงินจริง

รอบแรกเก็บที่ `round1/` และ source snapshot commit `e31ad9a` ก่อนปรับวิธีจากคัด risk รายกลไกเต็มก้อน มาเป็นตรวจ risk ของพอร์ตและรับรู้กำไรรายเดือน การปรับใช้ผลช่วงพัฒนาก่อนเปิดดูผล holdout รอบแรก ข้อจำกัด/เหตุผลอยู่ใน [protocol](../../diversified-profit-protocol.md)

## ทำซ้ำ

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements/backtest.txt
.venv/bin/python scripts/fetch_diversified_history.py
.venv/bin/python scripts/run_diversified_research.py --phase holdout
.venv/bin/python scripts/validate_diversified_research.py
.venv/bin/python scripts/render_diversified_report.py
.venv/bin/python -m unittest tests.test_diversified_research -v
```

Fetcher ใช้ cache crypto รอบก่อน `~/.vibe-trading/research/profit-target-2025/` ถ้ายังไม่มีให้รัน `scripts/fetch_profit_history.py` ก่อน ทดสอบขั้นพัฒนาซ้ำด้วย `--phase develop --output /tmp/quant-diversified-reproduction` เพื่อไม่เขียนทับหลักฐาน selection ที่เก็บไว้

[รายงานรายเดือน](index.html) · [ผล/manifest](report.json) · [selection](selection.json) · [ledger ที่บีบอัด](ledgers.json.gz) · [ผลตรวจบัญชี](validation.json)
''')
    print(out/'index.html')


if __name__=='__main__':main()
