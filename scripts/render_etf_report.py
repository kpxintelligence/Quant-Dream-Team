#!/usr/bin/env python3
"""Render recorded ETF results without selecting or changing trading rules."""
from datetime import datetime
import gzip
from html import escape
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from render_vibe_report import table,markdown_table,money

OUT=ROOT/'docs/reports/etf-strategies-2026'
NAMES={'spy':'SPY','jepi':'JEPI','balanced':'พอร์ตผสม + trend','multi-126-2':'Multi-asset 126 / top-2',
       'sector-63-1':'Sector 63 / top-1','sector-63-3':'Sector 63 / top-3',
       'sector-126-1':'Sector 126 / top-1','sector-126-3':'Sector 126 / top-3'}


def label(key):
    name,fraction=key.rsplit('-',1)
    return f'{NAMES[name]} · cap {fraction}%'


def main():
    read=lambda name:json.loads((OUT/name).read_text())
    report=read('report.json');selection=read('selection.json');dev=read('development.json')
    cases=report['cases'];candidate=report['candidate'];retro=report['retrospective_best_risk_pass']
    assert not report['any_case_goal_pass'] and retro is not None
    chosen=cases[candidate+'-base']['metrics'];best=cases[retro+'-base']['metrics'];stress=cases[retro+'-double_cost']['metrics']
    focus=list(dict.fromkeys([candidate,retro,'spy-99','jepi-99']))
    months=cases[candidate+'-base']['monthly']
    retrospective=json.loads(gzip.decompress((OUT/'retrospective-ledgers.json.gz').read_bytes()))

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    import numpy as np
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    styles={candidate:('#a65f4a','Selected using 2022–2025'),retro:('#17646c','Sector top-3 / 99% (retrospective)'),
            'spy-99':('#8b9398','SPY / 99% (risk-controlled)'),'jepi-99':('#8c79a0','JEPI / 99% (risk-controlled)')}
    fig,axes=plt.subplots(2,1,figsize=(12,8.5),layout='constrained')
    for key in focus:
        daily=cases[key+'-base']['daily'];color,name=styles[key]
        axes[0].plot([datetime.fromisoformat(p['date']) for p in daily],[p['equity'] for p in daily],color=color,lw=1.8,label=name)
    axes[0].plot([datetime(2026,1,1)]+[datetime(2026,i,28) for i in range(1,11)],
                 [10_000_000+i*250_000 for i in range(11)],ls=':',color='#354641',label='Cumulative 250k/month target')
    axes[0].set_title('ETF strategies | THB 10m | Jan–Oct 2026 diagnostic',loc='left',fontweight='bold')
    axes[0].set_ylabel('Equity (THB; no withdrawals)')
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1e6:.1f}m'))
    axes[0].legend(fontsize=8,loc='upper left',ncol=2)
    for shift,cost,color,name in ((-.18,'base','#17646c','Base costs'),(.18,'double_cost','#a8c1bc','Double costs')):
        axes[1].bar(np.arange(10)+shift,[m['pnl'] for m in cases[retro+'-'+cost]['monthly']],width=.35,color=color,label=name)
    axes[1].axhline(250_000,color='#354641',ls=':',label='250k target');axes[1].axhline(0,color='#65776f',lw=.8)
    axes[1].set_xticks(np.arange(10),[m['month'][5:] for m in months]);axes[1].set_xlabel('2026 month')
    axes[1].set_title('Sector top-3 / 99%: selected AFTER seeing 2026, only 3/10 target months',loc='left')
    axes[1].set_ylabel('Realized net profit (THB)');axes[1].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1000:,.0f}k'))
    axes[1].legend(fontsize=8)
    for ax in axes:ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    fig.savefig(OUT/'comparison.png',dpi=160);plt.close(fig)

    fig,ax=plt.subplots(figsize=(12,5.2),layout='constrained')
    palette=plt.get_cmap('tab10')
    for i,method in enumerate(NAMES):
        points=[cases[f'{method}-{cap}-base']['metrics'] for cap in (50,75,99)]
        ax.scatter([m['adverse_dd'] for m in points],[m['average_monthly'] for m in points],
                   s=[45,80,125],color=palette(i),label=method,alpha=.85)
    ax.axvline(1_000_000,color='#a65f4a',ls='--',label='THB1m drawdown limit')
    ax.axhline(250_000,color='#354641',ls=':',label='250k monthly target')
    ax.set_title('All 24 configurations | base costs | average is not monthly income',loc='left',fontweight='bold')
    ax.set_xlabel('Adverse drawdown (THB)');ax.set_ylabel('Average net profit / month (THB)')
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1e6:.1f}m'))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1000:,.0f}k'))
    ax.spines[['top','right']].set_visible(False);ax.grid(alpha=.15);ax.set_axisbelow(True)
    ax.legend(fontsize=8,loc='upper left',ncol=3)
    fig.savefig(OUT/'risk-return.png',dpi=160);plt.close(fig)

    heading=['วิธี / สถานะ','กำไรรวม ฿','เฉลี่ย/เดือน ฿','ต้นทุนเท่าตัว เฉลี่ย ฿','ถึงเป้า base/stress','DD base/stress ฿']
    def result_row(key,status=''):
        a=cases[key+'-base']['metrics'];b=cases[key+'-double_cost']['metrics']
        return [label(key)+(f' — {status}' if status else ''),money(a['pnl']),money(a['average_monthly']),money(b['average_monthly']),
                f"{a['hits']}/10 · {b['hits']}/10",money(a['adverse_dd'])+' / '+money(b['adverse_dd'])]
    statuses={candidate:'คัดก่อนดู 2026',retro:'เลือกหลังเห็น 2026','spy-99':'benchmark','jepi-99':'benchmark'}
    focus_rows=[result_row(k,statuses[k]) for k in focus]
    all_rows=[result_row(k)+['ผ่านทั้งสอง' if all(cases[k+'-'+c]['metrics']['risk_pass'] for c in ('base','double_cost')) else 'ไม่ผ่าน'] for k in dev['cases']]
    monthly_heads=['เดือน']+[label(k) for k in focus]+['Sector เด่น / ต้นทุนเท่าตัว']
    monthly_rows=[[m['month']]+[money(cases[k+'-base']['monthly'][i]['pnl']) for k in focus]+[money(cases[retro+'-double_cost']['monthly'][i]['pnl'])] for i,m in enumerate(months)]
    development_heads=['แบบ','กำไร 48 เดือน base ฿','กำไร stress ฿','DD base/stress ฿','ผ่านทั้งสองต้นทุน']
    development_rows=[]
    for k,pair in dev['cases'].items():
        a,b=pair['base']['metrics'],pair['double_cost']['metrics']
        development_rows.append([label(k),money(a['pnl']),money(b['pnl']),money(a['adverse_dd'])+' / '+money(b['adverse_dd']),
                                 'ผ่านและกำไรบวก' if k in selection['eligible'] else 'ไม่ผ่านการคัด'])
    first={}
    for plan in retrospective[retro+'-base']['plans']:first.setdefault(plan['date'][:7],plan)
    holdings=[[m,p['asof'],', '.join(f'{s} {100*w*.99:.1f}%' for s,w in p['weights'].items())] for m,p in first.items()]
    gap_heads=['ETF ทุกตัวลดทันที','DD ตัวคัดเดิม ฿','DD Sector เด่น ฿','Sector เด่น / stress ฿']
    gaps=[[drop+'%']+[money(cases[k]['gap_stress'][drop]['loss_thb']) for k in (candidate+'-base',retro+'-base',retro+'-double_cost')] for drop in ('10','20','50','100')]
    counts={name:sum(x[name] for group in (dev['checks'],report['checks']) for x in group.values()) for name in ('events','marks','decisions','signal_days_independently_rebuilt')}
    sources='''<a href="https://www.ssga.com/us/en/individual/capabilities/equities/sector-investing/select-sector-etfs">State Street: 11 sectors</a> · <a href="https://am.jpmorgan.com/us/en/asset-management/adv/investment-strategies/etf-investing/investment-ideas/why-invest-in-equity-premium-income-etf-jepi/">JPMorgan: JEPI</a> · <a href="https://www.ishares.com/us/products/314116/ishares-0-3-month-treasury-bond-etf">iShares: SGOV</a>'''
    links='''<a href="README.md">สรุปบน GitHub</a> · <a href="../../etf-strategies.md">ติดตั้งและหลักการทำงาน</a> · <a href="../../etf-research-protocol.md">กติกาที่ตรึง</a> · <a href="selection.json">ตัวเลือกก่อนดู 2026</a> · <a href="development.json">ผล 2022–2025</a> · <a href="report.json">ผล 2026 ทั้งหมด</a> · <a href="input-manifest.json">ข้อมูลและ SHA256</a> · <a href="selected-ledgers.json.gz">บัญชีตัวคัด/benchmarks</a> · <a href="retrospective-ledgers.json.gz">บัญชีตัวเด่นย้อนหลัง</a> · <a href="retrospective-export.json">ตรวจการส่งออกตรงกับรอบเดิม</a> · <a href="preflight-attempt-1/failure.json">บันทึก preflight ที่แก้ไข</a> · <a href="EVIDENCE.md">หลักฐานการทดสอบ</a>'''
    html=f'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ทดลองกลยุทธ์ ETF — Quant Dream Team</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6f4ef;color:#233533;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1160px;margin:auto;padding:40px 28px 64px}}h1{{font-size:clamp(28px,4vw,42px);line-height:1.35;margin:16px 0 24px}}h2{{font-size:23px;margin:36px 0 14px}}.kicker{{font-size:12px;letter-spacing:.07em;color:#65776f}}.finding{{background:white;border-left:5px solid #a65f4a;padding:20px 24px}}.finding strong{{font-size:22px}}.scroll{{overflow:auto;background:white;border:1px solid #d4ddd6}}table{{border-collapse:collapse;min-width:1000px;width:100%;font-size:14px}}th,td{{padding:12px 14px;text-align:right;border-bottom:1px solid #e1e6df;vertical-align:top}}th{{background:#e8eee8}}th:first-child,td:first-child{{text-align:left;min-width:220px}}#holdings td:last-child{{text-align:left;min-width:450px}}a{{color:#17646c}}img{{width:100%;height:auto;display:block;background:#fff}}code{{font-size:14px;overflow-wrap:anywhere}}summary{{cursor:pointer;color:#17646c;margin:24px 0}}.scroll:focus-visible,a:focus-visible,summary:focus-visible{{outline:3px solid #a65f4a;outline-offset:3px}}@media(max-width:700px){{main{{padding:24px 15px 48px}}.finding{{padding:16px}}}}
</style></head><body><main><div class="kicker">QUANT DREAM TEAM · ETF STRATEGY RESEARCH · 03 NOV 2026</div>
<h1>ลอง ETF เพิ่มเป็น 19 กอง<br>เทียบ 8 วิธีและสัดส่วนทุน 3 ระดับ</h1>
<div class="finding"><strong>ยังไม่มีแบบผ่านเป้ากำไรทุกเดือน</strong><p>แบบเด่นเมื่อมองย้อนหลังปี 2026 คือ Sector 63 sessions / top-3 / cap 99% กำไรรวม {money(best['pnl'])} บาท เฉลี่ย {money(best['average_monthly'])} บาท/เดือน ถึงเป้า 3/10 เดือน แต่ตัวนี้ไม่ผ่านการคัดจากปี 2022–2025</p><p>ตัวที่คัดก่อนเปิดผลปี 2026 คือ {escape(label(candidate))} กลับขาดทุน {money(-chosen['pnl'])} บาท และ DD {money(chosen['adverse_dd'])} บาท เกินกรอบ จึงยังเปลี่ยนงานวิจัยนี้เป็นระบบรายได้ไม่ได้</p></div>
<p>ทุนเริ่ม 10 ล้านบาทแยกต่อบัญชี ช่วงเปรียบเทียบ ม.ค.–ต.ค. 2026 เป็น 10 เดือนที่เคยเห็นแล้ว ไม่ใช่ unseen test ทดสอบ 24 configurations ที่ต้นทุนปกติและเท่าตัว ไม่มี leverage ไม่มีการบวกกำไรข้ามบัญชี และยังไม่มีการถอนใช้</p>
<a href="comparison.png"><img src="comparison.png" alt="มูลค่าพอร์ตตัวที่เลือกจากอดีต เทียบ sector ที่เด่นหลังเห็นผล SPY และ JEPI พร้อมกำไร sector รายเดือน"></a><p><a href="comparison.png">เปิดกราฟขนาดเต็ม</a> · เส้นเป้าสะสมใช้เทียบกำไร 250,000 บาทต่อเดือน ไม่ใช่บัญชีที่ถอนเงิน</p>
<h2>แยกตัวที่เลือกก่อนทดสอบจากตัวเด่นย้อนหลัง</h2>{table('focus',heading,focus_rows)}
<p>SPY/JEPI ใช้ risk controller และปิดรับรู้กำไรทุกสิ้นเดือนเช่นเดียวกัน จึงไม่ใช่การซื้อถือโดยไม่จำกัด drawdown ตัวเลข JEPI เป็น total return จากราคาปรับเงินจ่ายแล้ว ไม่ใช่จำนวนเงินปันผลที่ถอนจริง และไม่บวก yield ซ้ำกับกำไรนี้</p>
<h2>ทำไมกำไรจาก Sector ยังไม่ถือว่าพิสูจน์แล้ว</h2><p>Sector top-3 / cap 99% ถูกชี้ว่าเด่นหลังเห็นผลปี 2026 เท่านั้น การทดสอบต่อเนื่องปี 2022–2025 ไม่ผ่านเกณฑ์ที่ตรึง จึงยังไม่แทนที่ตัวเลือกเดิม กำไรเฉลี่ยปี 2026 ลดเหลือ {money(stress['average_monthly'])} บาท/เดือนเมื่อต้นทุนเท่าตัว และยังมีเดือนขาดทุน</p>
<p>กำไรมาจาก ETF ที่ถือมีผลตอบแทนมากพอหลังต้นทุน กฎเลือกสามกลุ่มที่ momentum 63 sessions สูงสุด ต้องเหนือ SGOV/0 และ SMA200 คุม volatility จาก 20 sessions ที่ปิดแล้ว เลือกเดือนละครั้งและออกเมื่อหลุด trend กลุ่มอุตสาหกรรมเหล่านี้ยังมีความเสี่ยงตลาดหุ้นร่วมกัน</p>
<h2>กำไรสุทธิที่รับรู้รายเดือน</h2>{table('monthly',monthly_heads,monthly_rows)}
<p>DD วัดจากยอดสูงสุดของพอร์ต จึงอาจสูงกว่าขาดทุนเทียบเงินต้น ในกรณีตัวเลือกเดิม ระบบ hard halt แล้วถือเงินสด แต่ยังหักค่าเดินระบบเดือนละ 5,000 บาท HWM ไม่ถูก reset เพื่อให้กลับมาเทรดได้</p>
<h2>ตัวเด่นย้อนหลังวางแผนถืออะไร</h2>{table('holdings',['เดือน','ข้อมูลล่าสุดที่ใช้','เป้าหมายต้นเดือน (% equity ก่อนต้นทุน)'],holdings)}
<p>ตารางเป็นเป้าหมายจากสัญญาณต้นเดือน ไม่ใช่สถานะคงที่ตลอดเดือน สัดส่วนจริงอาจต่ำลงจากต้นทุน เงินสำรอง การพักความเสี่ยง หรือ exit รายวัน cap 99% ไม่ได้แปลว่าถือหุ้นเสี่ยง 99% ตลอดเวลา เพราะส่วนหนึ่งอาจเป็น SGOV</p>
<h2>กำไรเทียบกับความเสี่ยงของทั้ง 24 แบบ</h2><a href="risk-return.png"><img src="risk-return.png" alt="จุดเปรียบเทียบกำไรเฉลี่ยและ drawdown ของทั้ง24แบบ เทียบเป้ากำไรและเพดานหนึ่งล้านบาท"></a><p><a href="risk-return.png">เปิดกราฟขนาดเต็ม</a> · จุดใหญ่ขึ้นตาม cap 50/75/99% กำไรเฉลี่ยยังไม่ใช่กำไรถึงเป้าทุกเดือน</p>
{table('all-cases',heading+['กรอบ DD ปี 2026'],all_rows)}
<details><summary>เปิดผลพัฒนา 2022–2025 ทั้ง 24 แบบ</summary>{table('development',development_heads,development_rows)}<p>บัญชีต่อเนื่อง 48 เดือน เริ่มทุน 10 ล้านบาทครั้งเดียว ไม่ใช่เริ่มทุนใหม่ทุกปี คัดได้เพียง {len(selection['eligible'])} แบบที่กำไรรวมบวกและผ่าน risk ทั้งสองต้นทุนก่อนดู 2026</p></details>
<h2>ราคากระโดดลงก่อนขายได้</h2>{table('gaps',gap_heads,gaps)}
<p>เป็น snapshot shock ของ ETF ทุกตัวที่ถือ ณแต่ละจุดปรับขนาด รวม SGOV แล้วสมมติขายพร้อมต้นทุน ตารางวัดการลดลงจาก peak มากที่สุด ไม่ใช่ความน่าจะเป็นหรือผล crisis path และห้ามนำไปบวกเป็น P&L อีกครั้ง เพดานหยุดขาดทุนจึงไม่ใช่คำรับประกันว่าจะเสียไม่เกิน 1 ล้านบาท</p>
<h2>ข้อมูลและหลักฐาน</h2><p>ใช้ 19 ETF × 1,464 sessions ในปี 2021–ต.ค. 2026 ตรวจ calendar XNYS ครบ เก็บ 6 ETF เดิมไว้เหมือนเดิมและเพิ่ม 13 กอง ทุกไฟล์มี hash/provenance ก่อนประเมิน ตรึงตัวเลือกปี 2022–2025 แล้วจึงคำนวณปี 2026 ใช้ 96 บัญชีรวมสองช่วง ตรวจบัญชีอิสระ {counts['events']:,} events / {counts['marks']:,} จุดประเมิน / {counts['decisions']:,} การปรับขนาด และสร้างสัญญาณซ้ำจากสูตรแยก {counts['signal_days_independently_rebuilt']:,} วัน-กรณี</p>
<p>Preflight แรกหยุดเพราะข้อมูล warmup เดิมสองแท่งคลาดขอบ OHLC ระดับ 1e-16 relative แก้เฉพาะตัวตรวจให้ยอม roundoff 1e-12 แล้วตรึงใหม่ก่อนคำนวณผล ไม่แก้ราคา ไม่เติมแท่ง และไม่เปลี่ยนพารามิเตอร์ลงทุน เก็บหลักฐานการหยุดไว้ครบ</p>
<p>Fee/slippage base อย่างละ 0.05% ต่อขา; stress อย่างละ 0.10%; opex 5,000 บาท/เดือน; FX 35 คงที่ ราคาปรับ total return สะท้อนค่าใช้จ่ายกองแล้วจึงไม่หัก expense ratio ซ้ำ ไม่รวมภาษี, FX จริง, order-book impact, default, downtime, settlement หรือการถอนใช้ Universe เป็นชุดกองที่กำหนดวันนี้ ไม่ใช่การศึกษากองที่เลิกกิจการทั้งหมดในอดีต ไม่มีการส่งคำสั่งเงินจริง</p>
<p>แหล่งอธิบายประเภทกอง: {sources}</p><p>{links}</p></main></body></html>'''
    (OUT/'index.html').write_text(html)
    md=f'''# ทดลอง ETF 19 กอง / 24 configurations

**ไม่มีแบบผ่านกำไร 250,000 บาททุกเดือนและ DD ทั้งสองต้นทุนในปี 2026** ตัวที่คัดจาก 2022–2025 (`{candidate}`) ขาดทุน {money(-chosen['pnl'])} บาทใน ม.ค.–ต.ค. 2026 และ DD {money(chosen['adverse_dd'])} บาท จนหยุดบัญชี

ตัวเด่นหลังเห็นผล 2026 (`{retro}`) กำไรรวม {money(best['pnl'])} บาท เฉลี่ย {money(best['average_monthly'])} บาท/เดือน ถึงเป้า 3/10 เดือน แต่ไม่ผ่านช่วงพัฒนาเดิม จึงเป็น retrospective diagnostic ไม่ใช่ตัวเลือกที่ยืนยันแล้ว

![Equity และกำไรรายเดือน](comparison.png)

{markdown_table(heading,focus_rows)}

ทุน 10 ล้านบาทต่อแถวแยกบัญชี ไม่มีการถอน/เติมทุน ไม่ annualize 10 เดือน และไม่บวกกำไรข้ามแถว

## รายเดือน

{markdown_table(monthly_heads,monthly_rows)}

## เป้าหมายต้นเดือนของตัวเด่นย้อนหลัง

{markdown_table(['เดือน','asof','เป้าหมายก่อนต้นทุน'],holdings)}

ไม่ใช่สถานะคงที่ทุกวัน น้ำหนักจริงเปลี่ยนตาม risk/ต้นทุน/trend exit ส่วน SGOV/vol scaling ทำให้ cap 99% ไม่เท่ากับหุ้นเสี่ยง 99% ตลอดเวลา

## ทั้ง 24 แบบ

![กำไรและ drawdown](risk-return.png)

{markdown_table(heading+['กรอบ DD ปี 2026'],all_rows)}

## ราคากระโดด

{markdown_table(gap_heads,gaps)}

Snapshot stress ไม่ใช่โอกาสเกิดหรือ full-path simulation และห้ามบวกกับ P&L ประวัติ ผลปี 2026 ทั้งหมดเคยเห็นแล้ว ไม่ใช่ unseen/forward paper ไม่มีคำสั่งเงินจริง JEPI ใช้ total return ไม่ใช่เงินปันผลที่ถอนจริง

## หลักฐานและรันซ้ำ

ตรวจ 96 บัญชีรวมสองช่วง: {counts['events']:,} events / {counts['marks']:,} marks / {counts['decisions']:,} sizing decisions / {counts['signal_days_independently_rebuilt']:,} signal days reconstructed. Full ledgers ของตัวคัดและ SPY99/JEPI99 อยู่ใน `selected-ledgers.json.gz`; ตัวเด่นย้อนหลังส่งออกเพิ่มโดยตรวจ hash ตรงกับ original evaluation ทุกค่า ไม่แก้ selection

```sh
.venv/bin/python scripts/validate_etf_research.py
.venv/bin/python scripts/export_etf_diagnostic.py
.venv/bin/python scripts/render_etf_report.py
.venv/bin/python tests/test_etf_report_browser.py
```

ตรวจ ledger ต้องมี market cache เดิมที่ hash ตรง; Git ไม่เก็บ cache เต็มชุด ส่วนการเปิด HTML/PNG ไม่ต้องใช้ cache/LLM ดู [คู่มือ](../../etf-strategies.md), [กติกาที่ตรึง](../../etf-research-protocol.md), [selection](selection.json), [ผลพัฒนา](development.json), [ผล 2026](report.json), [หลักฐาน](EVIDENCE.md)
'''
    (OUT/'README.md').write_text(md)
    (OUT/'audit-summary.json').write_text(json.dumps(dict(accounts=96,counts=counts,all_account_and_signal_checks_passed=True),indent=2)+'\n')
    print(json.dumps(dict(report=str(OUT/'index.html'),selected=candidate,retrospective=retro,counts=counts)))


if __name__=='__main__':main()
