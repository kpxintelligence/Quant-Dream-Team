#!/usr/bin/env python3
"""Present the recorded Kronos/concentration diagnostic without choosing new rules."""
import argparse
from datetime import datetime
from html import escape
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LABELS={'momentum':'Momentum เดิม','kronos_gate':'Momentum + Kronos กรองจังหวะ','kronos_top1':'Kronos เลือก ETF หนึ่งตัว'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=ROOT/'docs/reports/kronos-concentration-2026')
    out=p.parse_args().directory;r=json.loads((out/'report.json').read_text())
    f=lambda x:f'{x:,.2f}'
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    import numpy as np
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    colors={50:'#17646c',75:'#6b659b',99:'#b05b4b'}
    fig,ax=plt.subplots(2,1,figsize=(12,8.5),layout='constrained')
    for fraction in (50,75,99):
        c=r['cases'][f'kronos_top1-{fraction}-base'];daily=c['daily']
        ax[0].plot([datetime.fromisoformat(x['date']) for x in daily],[x['equity'] for x in daily],
                   label=f'Kronos top-1, {fraction}% exposure cap',color=colors[fraction],lw=1.8)
    control=r['cases']['momentum-50-base']['daily']
    ax[0].plot([datetime.fromisoformat(x['date']) for x in control],[x['equity'] for x in control],color='#939a97',label='Momentum, same 50% cap',lw=1.3)
    months=r['cases']['kronos_top1-50-base']['monthly']
    ax[0].plot([datetime(2026,1,1)]+[datetime(2026,int(x['month'][5:]),28) for x in months],
               [10_000_000]+[10_000_000+i*250_000 for i in range(1,11)],ls='--',color='#354641',lw=1,label='Cumulative 250k/month target')
    ax[0].set_title('Kronos + one ETF | THB 10m | Jan–Oct 2026 diagnostic',loc='left',fontweight='bold')
    ax[0].set_ylabel('Equity (THB)');ax[0].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1e6:.1f}m'))
    ax[0].legend(loc='upper left',fontsize=8)
    for j,fraction in enumerate((50,75,99)):
        ms=r['cases'][f'kronos_top1-{fraction}-base']['monthly']
        ax[1].bar(np.arange(10)+(j-1)*.26,[x['pnl'] for x in ms],width=.25,color=colors[fraction],label=f'{fraction}%')
    ax[1].axhline(250_000,ls='--',color='#354641',lw=1);ax[1].axhline(0,color='#7b8681',lw=.7)
    ax[1].set_xticks(np.arange(10),[x['month'][5:] for x in months])
    ax[1].set_title('Realized net monthly profit | none reaches 250k every month',loc='left')
    ax[1].set_xlabel('2026 month');ax[1].set_ylabel('Net profit (THB)')
    ax[1].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1000:,.0f}k'));ax[1].legend(fontsize=8)
    for a in ax:a.spines[['top','right']].set_visible(False);a.grid(axis='y',alpha=.15)
    fig.savefig(out/'comparison.png',dpi=160);plt.close(fig)
    stats=r['forecast_metrics'];symbols=list(stats);x=np.arange(len(symbols))
    fig,ax=plt.subplots(1,2,figsize=(12,4.4),layout='constrained')
    ax[0].bar(x-.18,[stats[s]['mae_return_pct'] for s in symbols],width=.35,color='#17646c',label='Kronos')
    ax[0].bar(x+.18,[stats[s]['naive_flat_mae_return_pct'] for s in symbols],width=.35,color='#979e98',label='Last close unchanged')
    ax[0].set_title('5-session return error: lower is better',loc='left');ax[0].set_ylabel('Mean absolute error (percentage points)')
    ax[0].set_ylim(0,1.35*max(stats[s]['mae_return_pct'] for s in symbols))
    ax[1].bar(x-.18,[stats[s]['direction_accuracy_pct'] for s in symbols],width=.35,color='#17646c',label='Kronos up/down')
    ax[1].bar(x+.18,[stats[s]['always_up_accuracy_pct'] for s in symbols],width=.35,color='#979e98',label='Always predict up')
    ax[1].set_title('Direction accuracy: 49 forecasts per ETF',loc='left');ax[1].set_ylabel('Correct direction (%)');ax[1].set_ylim(0,100)
    for a in ax:a.set_xticks(x,symbols);a.spines[['top','right']].set_visible(False);a.grid(axis='y',alpha=.15);a.legend(fontsize=8)
    fig.savefig(out/'forecast-quality.png',dpi=160);plt.close(fig)

    def row(cells):return '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in cells)+'</tr>'
    def table(id_,heads,rows):return f'<div class="scroll" tabindex="0" aria-label="{id_} เลื่อนแนวนอนได้"><table id="{id_}"><thead><tr>'+''.join('<th scope="col">'+escape(h)+'</th>' for h in heads)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    case_rows=[];stress_rows=[];md_cases=[];md_stress=[]
    for name,c in r['cases'].items():
        m=c['metrics'];cfg=c['config'];fraction=int(cfg['fraction']*100)
        cells=[LABELS[cfg['mode']],f'{fraction}%',f(m['pnl']),f(m['average_monthly']),f"{m['hits']}/10",f(m['adverse_dd']),'ผ่านย้อนหลัง' if m['risk_pass'] else 'เกินกรอบ']
        if name.endswith('-base'):case_rows.append(row(cells));md_cases.append('| '+' | '.join(cells)+' |')
        else:stress_rows.append(row(cells));md_stress.append('| '+' | '.join(cells)+' |')
    heads=['วิธี','เป้าสัดส่วน ETF','กำไรรวม ฿','เฉลี่ย/เดือน ฿','ถึงเป้า','Adverse DD ฿','กรอบ 1 ล้าน/10%']
    cases_table=table('base',heads,case_rows);stress_table=table('cost-stress',heads,stress_rows)
    monthly_rows=[]
    for i,m in enumerate(months):
        monthly_rows.append(row([m['month']]+[f(r['cases'][f'kronos_top1-{fraction}-base']['monthly'][i]['pnl']) for fraction in (50,75,99)]+[f(r['cases']['kronos_top1-50-double_cost']['monthly'][i]['pnl'])]))
    monthly_table=table('monthly',['เดือน','Kronos 50% ฿','Kronos 75% ฿','Kronos 99% ฿','50% ต้นทุนเท่าตัว ฿'],monthly_rows)
    forecast_rows=[row([s,stats[s]['samples'],f(stats[s]['direction_accuracy_pct'])+'%',f(stats[s]['always_up_accuracy_pct'])+'%',f(stats[s]['mae_return_pct']),f(stats[s]['naive_flat_mae_return_pct'])]) for s in symbols]
    quality_table=table('forecast',['ETF','จำนวน forecast','ทิศทางถูก','ทายขึ้นเสมอ','MAE Kronos (pp)','MAE ราคาคงเดิม (pp)'],forecast_rows)
    invalid=sum(v['invalid_ohlc_rows'] for v in stats.values())
    m50=r['cases']['kronos_top1-50-base']['metrics'];m75=r['cases']['kronos_top1-75-base']['metrics'];m99=r['cases']['kronos_top1-99-base']['metrics'];cost=r['cases']['kronos_top1-50-double_cost']['metrics']
    note=f'ต้นทุนเท่าตัวทำให้กรณี 50% เหลือกำไร {f(cost["pnl"])} บาท และ adverse DD {f(cost["adverse_dd"])} บาท เกินกรอบเล็กน้อย จึงยังไม่เลือกผลนี้เป็นกลยุทธ์พร้อมใช้เงินจริง'
    body=f'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ทดลอง Kronos กับ Quant Dream Team</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6f4ef;color:#233533;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1160px;margin:auto;padding:40px 28px 64px}}h1{{font-size:clamp(28px,4vw,42px);line-height:1.35}}h2{{font-size:23px;margin:36px 0 14px}}.kicker{{font-size:12px;letter-spacing:.08em;color:#65776f}}.finding{{background:#fff;border-left:5px solid #b05b4b;padding:20px 24px}}.finding strong{{font-size:22px}}.flow{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:24px 0}}.flow div{{border-top:2px solid #17646c;padding:14px 0}}.flow b{{display:block}}.scroll{{overflow:auto;border:1px solid #d4ddd6;background:#fff}}table{{border-collapse:collapse;width:100%;min-width:860px;font-size:14px}}th,td{{padding:12px 14px;text-align:right;vertical-align:top;border-bottom:1px solid #e1e6df}}th{{background:#e8eee8}}th:first-child,td:first-child{{text-align:left;min-width:180px}}img{{display:block;width:100%;height:auto;background:#fff}}a{{color:#17646c}}code{{overflow-wrap:anywhere;font-size:14px}}small{{color:#65776f}}.scroll:focus-visible,a:focus-visible{{outline:3px solid #b05b4b;outline-offset:3px}}@media(max-width:700px){{main{{padding:24px 15px 48px}}.flow{{grid-template-columns:1fr}}.finding{{padding:16px}}}}</style></head><body><main>
<div class="kicker">QUANT DREAM TEAM · KRONOS RESEARCH · 03 NOV 2026</div><h1>Kronos รันได้จริงในโปรเจกต์<br>ทดลองเลือกหนึ่ง ETF และใช้ทุนมากขึ้น</h1>
<div class="finding"><strong>ได้โมดูลพยากรณ์ที่ใช้งานได้ — เป้ากำไรยังไม่ผ่าน</strong><p>Kronos-small สร้าง forecast 245 ชุดบน CPU ใน {r['runtime']['seconds']['total']:.1f} วินาที กรณีเลือก ETF หนึ่งตัวและใช้ทุน 50% ทำกำไร {f(m50['pnl'])} บาทใน 10 เดือน ถึง 250,000 บาทเพียง 2 เดือน {note}</p></div>
<div class="flow"><div><b>1 · อ่านตลาด</b>OHLCV ย้อนหลัง 128 sessions ที่ปิดแล้ว Tokenizer แปลงราคาและ volume เป็น tokens</div><div><b>2 · พยากรณ์และคัด</b>Kronos-small คาดการณ์ 5 sessions ถัดไป ใช้เป็นตัวกรอง Momentum หรือจัดอันดับ ETF เพื่อเลือกเพียงตัวเดียว</div><div><b>3 · คุมเงินและวัดผล</b>Quant กำหนดสัดส่วน 50/75/99% หักต้นทุน คุม halt และบันทึกกำไรรายเดือน ไม่มีคำสั่งเงินจริง</div></div>
<p>กำไรมาจากผลตอบแทนของ ETF ที่ถือ โมเดลให้สัญญาณเลือกสินทรัพย์และจังหวะ ไม่ได้สร้างรายได้จากการพยากรณ์เอง ทุนเริ่ม 10 ล้านบาทต่อกรณี ไม่มีการบวกกำไรข้ามแถวหรือถอนเงินต้นมาเป็นรายได้</p>
<a href="comparison.png"><img src="comparison.png" alt="มูลค่าพอร์ตและกำไรรายเดือนจาก Kronos เลือก ETF หนึ่งตัว ใช้ทุน 50 75 และ 99 เปอร์เซ็นต์ เทียบ Momentum และเป้ากำไร"></a>
<h2>ผล 9 กรณี: กลยุทธ์และเงินที่เข้าตลาดจริง</h2>{cases_table}
<p>Momentum เดิม normalize ตะกร้า ETF/SGOV ให้รวม 100% ของส่วนลงทุน จึงอาจถือสอง ETF ภายในกลยุทธ์เดียว ส่วน Kronos top-1 ถือ ETF เสี่ยงครั้งละหนึ่งตัวหรือเงินสด คูณ fraction ก่อนคำนวณต้นทุน ไม่ใช้ leverage และ 99% อาจลดลงเพื่อกันค่าเดินระบบ/เงินเผื่อ ผลนี้เป็นการจำลองใหม่ ไม่ได้คูณกำไรเดิมตามสัดส่วนเงิน</p>
<h2>กำไรที่รับรู้แต่ละเดือน</h2>{monthly_table}
<p>ใช้ช่วง ม.ค.–ต.ค. 2026 ที่เราเคยเห็นมาก่อนทั้งหมด จึงเป็น diagnostic ไม่ใช่ unseen test แต่ตรึงโมเดล/สัญญาณ/สัดส่วนก่อนรันรอบนี้ และไม่เลือก seed ให้เข้ากับกำไรย้อนหลัง ตัวเลือก 50% เป็นตัวอย่างที่ผ่านกรอบย้อนหลังในต้นทุน base ของรอบนี้ ไม่ใช่ผู้ชนะที่ผ่านการยืนยันจากข้อมูลใหม่</p>
<h2>ต้นทุนสูงขึ้นแล้วผลยังอยู่หรือไม่</h2>{stress_table}
<p>{note} ต้นทุนที่เปลี่ยนทำให้เวลา daily stop/hard halt และเส้นทางการกลับเข้าเทรดเปลี่ยน จึงมีบางกรณีที่กำไรกลับสูงขึ้นแม้ต้นทุนสูงขึ้น ไม่ใช่หลักฐานว่าการจ่ายค่าธรรมเนียมมากทำให้กลยุทธ์ดีขึ้น ทุกแถวที่เกิน risk budget ยังคงไม่ผ่าน</p>
<h2>การพยากรณ์แม่นกว่าวิธีง่าย ๆ หรือยัง</h2><a href="forecast-quality.png"><img src="forecast-quality.png" alt="เปรียบเทียบความคลาดเคลื่อนของ Kronos กับราคาคงเดิม และความถูกต้องของทิศทางกับทายขึ้นเสมอ"></a>{quality_table}
<p>ความคลาดเคลื่อนของผลตอบแทน 5 sessions (MAE) ยังสูงกว่าสมมติฐานราคาคงเดิมทั้ง 5 ETF จึงไม่อ้างว่าโมเดลชนะ benchmark ด้านความแม่นของราคา ใน forecast {49*5*5:,} แท่ง มี {invalid} แท่งที่ OHLC ไม่เรียงตามนิยามตามที่โมเดลสร้าง รายงานเก็บค่าเดิม ไม่แก้รูปแท่งให้ดูสมจริง กฎนี้ใช้ predicted close เท่านั้น ไม่ใช้ predicted high/low เป็น stop และ 3 paths ที่เฉลี่ยไม่ใช่ probability ที่ calibrate แล้ว</p>
<h2>สิ่งที่นำมาใช้จาก repository</h2><p>เก็บ inference model สามไฟล์ใน <code>vendor/kronos/model</code> พร้อม MIT license และ revision <code>67b630e67f6a18c9e9be918d9b4337c960db1e9a</code> ปรับเฉพาะ relative import และ whitespace ไม่ได้ติดตั้ง Web UI, Qlib training หรือ example downloaders โมเดล/tokenizer ใช้ safetensors ที่ตรึง revision และ hash ใน cache แยก รันบน CPU ด้วย Python 3.12 ไม่เรียก paid inference API หรือส่งราคาบัญชีส่วนตัวออกไป</p>
<p>ตรวจพบ <a href="https://github.com/shiyu-coder/Kronos/blob/67b630e67f6a18c9e9be918d9b4337c960db1e9a/examples/get_date_new.py#L354">ตัวอย่าง downloader ที่สร้าง sample data เมื่อทุกแหล่งข้อมูลล้มเหลว</a> เราใช้ cache ราคาจริงที่ตรวจ hash/calendar ของโครงการ และหยุดเมื่อ input ไม่ครบ ส่วนการ fine-tune, volatility forecasting, synthetic scenario generation และเชื่อม signal เข้ากับ Hummingbot เป็นงานที่ต่อยอดได้ แต่ไม่ได้ทดสอบครบในรอบนี้</p>
<h2>ต้นทุนและขอบเขตผล</h2><p>Fee/slippage base อย่างละ 0.05% ต่อขา, stress อย่างละ 0.10%, opex 5,000 บาท/เดือน, FX 35 บาท/USD ข้อมูลเป็น adjusted total-return units ไม่ใช่หุ้น/ปันผลเงินจริงของ broker ไม่รวมภาษี, FX จริง, liquidity/market impact ที่วัดจาก order book, default, downtime และ settlement ไม่มีการถอนใช้ 250,000 บาท/เดือนหรือ forward paper trade</p>
<p><a href="README.md">สรุปและคำสั่งรันซ้ำ</a> · <a href="../../kronos-integration.md">ติดตั้งและหลักการทำงาน</a> · <a href="../../kronos-research-protocol.md">กฎที่ตรึง</a> · <a href="report.json">ผลทั้งหมด</a> · <a href="validation.json">ตรวจบัญชี</a> · <a href="runtime-validation.json">ตรวจโมเดลจริง</a> · <a href="EVIDENCE.md">หลักฐาน</a></p></main></body></html>'''
    (out/'index.html').write_text(body)
    md=f'''# ทดลอง Kronos และการใช้ทุนในกลยุทธ์เดียว

รัน Kronos-small จริงในเครื่องแล้ว: 49 วันตัดสินใจ × 5 ETF = 245 forecasts ใช้ CPU รวม {r['runtime']['seconds']['total']:.2f} วินาที (ไม่รวมโหลดโมเดล) ทุก input มีเพียง 128 sessions ที่ปิดแล้ว โมเดลสร้าง 5 sessions ข้างหน้า เฉลี่ย 3 paths ด้วย seed ที่ตรึง

**ยังไม่ผ่านกำไร 250,000 บาททุกเดือน** กรณี Kronos top-1 ใช้ทุน 50% ได้กำไรรวม {f(m50['pnl'])} บาท เฉลี่ย {f(m50['average_monthly'])} บาท/เดือน ถึงเป้า 2/10 เดือน adverse DD {f(m50['adverse_dd'])} บาท {note}

![Equity และกำไรรายเดือน](comparison.png)

| วิธี | เป้าสัดส่วน ETF | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | กรอบ 1 ล้าน/10% |
|---|---:|---:|---:|---:|---:|---|
{chr(10).join(md_cases)}

แต่ละแถวมีทุนเริ่ม 10 ล้านบาทแยกกัน ห้ามบวกกำไรระหว่างแถว Momentum มี ETF/SGOV ภายในตะกร้า ส่วน top-1 ถือหนึ่ง ETF หรือ cash ค่าสัดส่วนคำนวณใหม่ทุกครั้งพร้อมต้นทุน เก็บ HWM ตลอดบัญชี ไม่ reset เมื่อพักหรือเปลี่ยนเดือน และไม่ใช้ leverage

## เพิ่มต้นทุนเท่าตัว โดยใช้ forecast และ signal plan เดิม

| วิธี | เป้าสัดส่วน ETF | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | กรอบ 1 ล้าน/10% |
|---|---:|---:|---:|---:|---:|---|
{chr(10).join(md_stress)}

ต้นทุนเปลี่ยนเวลาหยุด/กลับเทรด จึงมีบางแถวกำไรมากขึ้นแม้ต้นทุนสูงขึ้น ผลนั้นยังเกินงบขาดทุน และไม่ได้พิสูจน์ว่าค่าธรรมเนียมเพิ่มช่วยกลยุทธ์ ไม่มีการเลือกค่าใหม่เพื่อให้ stress ดูดี

## คุณภาพ forecast

![ความแม่นของราคาและทิศทาง](forecast-quality.png)

MAE ของผลตอบแทน 5 sessions แพ้การคาดว่าราคาคงเดิมทั้ง 5 ETF มี OHLC ที่ไม่เรียงตามนิยาม {invalid}/1,225 แท่งใน output โดยไม่แก้ให้ดูดี ใช้เฉพาะ predicted close ในกฎเข้า ไม่ใช้ high/low ที่พยากรณ์เป็น stop ตัวอย่าง forecast มีช่วงเป้าหมายทับซ้อนกัน จึงไม่ใช่ 245 observations ที่อิสระทางสถิติ

ปี 2026 เป็นช่วงที่เคยดูผลมาแล้วทั้งหมด ผลนี้เป็น **diagnostic** ใช้รุ่นโมเดล/tokenizerที่เผยแพร่ก่อนปี 2026 ตาม metadata แต่ไม่ได้ตรวจ corpus การฝึกทั้งหมดเอง ไม่ได้ fine-tune ไม่ใช่ unseen หรือ forward paper และยังไม่เลือกใช้เงินจริง

## ทำซ้ำ

ดู [การติดตั้งและแกนการทำงาน](../../kronos-integration.md) สำหรับ optional Python 3.12 environment, pinned models และขอบเขต repo ที่นำมาใช้

```sh
# ตรวจผลที่บันทึกไว้ด้วย cache เดิม ไม่เรียกโมเดลใหม่
.venv/bin/python scripts/validate_kronos_research.py
.venv/bin/python scripts/render_kronos_report.py

# ทดลองซ้ำใน output แยก ผลที่เห็นแล้วไม่กลับเป็น unseen
.venv/bin/python scripts/run_kronos_research.py --phase prepare --directory /tmp/quant-kronos-reproduction
.venv-kronos/bin/python scripts/predict_kronos_research.py --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/run_kronos_research.py --phase evaluate --directory /tmp/quant-kronos-reproduction
.venv/bin/python scripts/validate_kronos_research.py --directory /tmp/quant-kronos-reproduction
```

Code/data/model/input hashes และเวลาอยู่ใน `frozen.json`; forecasts ไม่ได้รับ future prices, actual returns ถูกคำนวณภายหลังใน evaluate โดยใช้ cache แยก ไม่แอบเรียกข้อมูลปัจจุบันจาก provider ระหว่าง simulation

Fee/slippage base อย่างละ 0.05% ต่อขา (stress 0.10%), opex 5,000 บาท/เดือน, FX 35 สมมติ ไม่มีถอนเงิน/ภาษี/FX จริง/default/downtime/settlement/order-book impact; ใช้ ETF total-return units ที่หักค่าเข้าปิดรวมแล้ว

[รายงานรายเดือน](index.html) · [กติกา](../../kronos-research-protocol.md) · [frozen inputs/config](frozen.json) · [forecasts](forecasts.json) · [บัญชี](ledgers.json.gz) · [ตรวจบัญชี](validation.json) · [ตรวจโมเดลจริง](runtime-validation.json)
'''
    (out/'README.md').write_text(md)
    print(out/'index.html')


if __name__=='__main__':main()
