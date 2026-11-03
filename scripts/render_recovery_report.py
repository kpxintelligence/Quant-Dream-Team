#!/usr/bin/env python3
"""Render frozen recovery research with no strategy selection or data downloads."""
import argparse
from datetime import datetime,timezone
from html import escape
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LABELS={'selected_recovery':'กลับเข้าเทรด / งบที่เหลือ ×6 / พัก 5 sessions',
        'matched_permanent':'ขนาดลงทุนเดียวกัน / หยุดถาวรหลังพักครั้งแรก',
        'selected_cost_stress':'กลับเข้าเทรด / fee และ slippage เท่าตัว',
        'old_etf_baseline':'ETF เดิม / trigger 800,000 บาท'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=ROOT/'docs/reports/recovery-risk-2026')
    out=p.parse_args().directory
    r=json.loads((out/'report.json').read_text());s=json.loads((out/'selection.json').read_text())
    v=json.loads((out/'validation.json').read_text())
    chosen=r['cases']['selected_recovery'];m=chosen['metrics'];months=chosen['monthly']
    matched=r['cases']['matched_permanent']['metrics'];increment=m['pnl']-matched['pnl']
    f=lambda x:f'{x:,.2f}'
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10})
    fig,axes=plt.subplots(2,1,figsize=(12,8.6),layout='constrained')
    for key,label,color in [('selected_recovery','Resume with remaining risk budget','#17646c'),
                            ('matched_permanent','Same sizing, permanent stop','#92734c'),
                            ('old_etf_baseline','Previous ETF baseline','#68717d')]:
        daily=r['cases'][key]['daily']
        dates=[datetime(2026,1,1)]+[datetime.fromisoformat(p['date']) for p in daily]
        axes[0].plot(dates,[10_000_000]+[p['equity'] for p in daily],color=color,label=label,lw=1.9)
    # A total-profit target is not evidence that each individual month succeeds.
    axes[0].plot([datetime(2026,1,1)]+[datetime(2026,int(p['month'][5:]),28) for p in months],
                 [10_000_000]+[10_000_000+250_000*i for i in range(1,len(months)+1)],
                 color='#b05b4b',ls='--',lw=1.2,label='250k/month cumulative target (no withdrawals)')
    axes[0].set_title('THB 10m | Jan–Oct 2026 | recovery underperforms matched permanent stop',loc='left',fontweight='bold',fontsize=12)
    axes[0].set_ylabel('Account equity (THB)')
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1e6:.1f}m'))
    axes[0].legend(loc='upper left',fontsize=8)
    axes[0].axvspan(datetime(2026,10,1),datetime(2026,10,31),color='#e7ece9',alpha=.8,zorder=-1)
    axes[1].bar([p['month'][5:] for p in months],[p['pnl'] for p in months],
                 color=['#17646c' if p['pnl']>=0 else '#b05b4b' for p in months])
    axes[1].axhline(250_000,ls='--',color='#b05b4b',label='250k required every month')
    axes[1].axhline(0,color='#67716d',lw=.7)
    axes[1].set_title('Realized monthly net P&L | 1 of 10 months reaches the goal',loc='left',fontsize=12)
    axes[1].set_ylabel('Monthly profit (THB)');axes[1].set_xlabel('2026 month')
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda x,_:f'{x/1000:,.0f}k'))
    axes[1].legend(loc='upper right',fontsize=9)
    for ax in axes:ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',alpha=.15)
    fig.savefig(out/'comparison.png',dpi=160);plt.close(fig)

    def row(values):return '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in values)+'</tr>'
    case_rows=[];md_cases=[]
    for name,c in r['cases'].items():
        z=c['metrics'];cells=[LABELS[name],f(z['pnl']),f(z['average_monthly']),f"{z['hits']}/{z['months']}",f(z['adverse_dd']),f"{z['adverse_dd_pct']:.2f}%"]
        case_rows.append(row(cells));md_cases.append('| '+' | '.join(cells)+' |')
    month_rows=''.join(row([p['month'],f(p['pnl']),f(p['realized']),'ถึงเป้า' if p['pnl']>=250_000 and p['realized']>=250_000 else 'ไม่ถึง']) for p in months)
    dev_rows=[];md_dev=[]
    for trial in s['trials']:
        z=trial['metrics'];cells=[trial['id'],f(z['pnl']),f(z['average_monthly']),f"{z['hits']}/48",f(z['adverse_dd']),z['resumes']]
        dev_rows.append(row(cells));md_dev.append('| '+' | '.join(map(str,cells))+' |')
    stress_rows=[];md_stress=[]
    for drop,x in chosen['gap_stress'].items():
        day=datetime.fromtimestamp(x['date'],timezone.utc).date().isoformat() if x['date'] else '—'
        cells=[f'{drop}%',f(x['loss_thb']),day,'เกิน 1 ล้านบาท' if x['loss_thb']>1_000_000 else 'ไม่เกินใน snapshot นี้']
        stress_rows.append(row(cells));md_stress.append('| '+' | '.join(cells)+' |')
    def table(id_,head,rows):
        return f'<div class="scroll" tabindex="0" aria-label="{escape(id_)} เลื่อนแนวนอนได้"><table id="{id_}"><thead><tr>'+''.join('<th scope="col">'+escape(h)+'</th>' for h in head)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    cases_table=table('comparison',['กรณีแยกบัญชี','กำไรรวม ฿','เฉลี่ย/เดือน ฿','ถึงเป้า','Adverse DD ฿','DD %'],case_rows)
    months_table=table('monthly',['เดือน','กำไรตาม equity ฿','รับรู้สุทธิ ฿','250,000 บาท/เดือน'],[month_rows])
    dev_table=table('development',['กฎควบคุม','กำไรรวม ฿','เฉลี่ย/เดือน ฿','ถึงเป้า','Adverse DD ฿','กลับเทรด'],dev_rows)
    stress_table=table('stress',['ETF ทุกตัวลงทันที','ลดจาก HWM ฿','วันที่ snapshot','กรอบความเสี่ยง'],stress_rows)
    checks=v['checks'];marks=sum(c['marks'] for c in checks.values());events=sum(c['events'] for c in checks.values())
    html=f'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>กลับเข้าเทรดช่วยหรือไม่ · Quant Dream Team</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f6f4ef;color:#233533;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:40px 28px 70px}}.kicker{{font-size:12px;letter-spacing:.08em;color:#68756e}}h1{{font-size:clamp(28px,4vw,44px);line-height:1.35;margin:16px 0 24px}}h2{{font-size:23px;margin:36px 0 14px}}.finding{{padding:22px 25px;background:#fff;border-left:5px solid #b05b4b}}.finding strong{{font-size:23px}}.numbers{{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;margin:28px 0}}.numbers>div{{border-top:2px solid #17646c;padding-top:14px}}.value{{display:block;font-size:27px;font-weight:650}}small,.muted{{color:#65766f}}img{{display:block;width:100%;height:auto;background:#fff}}.scroll{{overflow:auto;border:1px solid #d7ded8;background:#fff}}table{{border-collapse:collapse;width:100%;min-width:750px;font-size:14px}}th,td{{text-align:right;padding:12px 14px;border-bottom:1px solid #e0e5df;vertical-align:top}}th:first-child,td:first-child{{text-align:left;min-width:200px}}th{{background:#e8ede7}}a{{color:#17646c}}a:focus-visible,.scroll:focus-visible{{outline:3px solid #b05b4b;outline-offset:3px}}code{{overflow-wrap:anywhere;font-size:14px}}.method{{padding:16px 20px;background:#e8ede7}}.note{{border-top:1px solid #cbd5ce;padding-top:18px}}@media(max-width:700px){{main{{padding:24px 15px 50px}}.numbers{{grid-template-columns:1fr;gap:16px}}.finding{{padding:16px}}}}</style></head><body><main>
<div class="kicker">QUANT DREAM TEAM · RECOVERY RESEARCH · 03 NOV 2026</div><h1>กลับเข้าเทรดได้<br>แต่กำไรยังไม่รองรับ 250,000 บาททุกเดือน</h1>
<div class="finding"><strong>ผลรอบนี้: ยังไม่เลือกใช้กฎใหม่</strong><p>กลับเข้าเทรดแล้วกำไรสุทธิ {f(m['pnl'])} บาทใน 10 เดือน ต่ำกว่าแบบขนาดลงทุนเดียวกันแต่หยุดถาวร {f(-increment)} บาท ถึงเป้าเพียง 1/10 เดือน กำไรเฉลี่ยจึงใช้แทนเงินถอนรายเดือนไม่ได้</p></div>
<div class="numbers"><div>กำไรรวมหลังต้นทุน<span class="value">฿ {f(m['pnl'])}</span><small>ทุน 10 ล้านบาท · ยังไม่ถอนเงิน</small></div><div>เดือนที่มีกำไร ≥250,000<span class="value">1 / 10</span><small>มกราคมเท่านั้น</small></div><div>Adverse drawdown ย้อนหลัง<span class="value">฿ {f(m['adverse_dd'])}</span><small>{m['adverse_dd_pct']:.2f}% จาก HWM · gap ใหญ่ยังฝ่าเพดานได้</small></div></div>
<p><b>ม.ค.–ก.ย. 2026 เคยเห็นแล้ว:</b> ใช้วิเคราะห์กฎ ไม่เรียกว่า unseen test ส่วนตุลาคมเป็นเดือนย้อนหลังเพิ่มเติม ดึงข้อมูลหลังตรึงค่าจากปี 2022–2025 และต่อบัญชีเดิมจากกันยายน ไม่เริ่มทุนหรือ HWM ใหม่ บัญชีประเมินปี 2026 เริ่ม 10 ล้านบาทในเดือนมกราคมแยกจากบัญชีพัฒนา 2022–2025</p>
<a href="comparison.png"><img src="comparison.png" alt="กราฟ equity ของสามกรณี เป้ากำไรสะสม และกำไรรายเดือนของแบบกลับเข้าเทรด มกราคมถึงตุลาคม 2026"></a>
<h2>สิ่งที่เปลี่ยนและแหล่งกำไร</h2><p>ใช้ ETF rotation เดิม <code>etf-252-1</code>: เลือกแนวโน้มจาก SPY, QQQ, GLD, TLT, DBC และ SGOV ด้วย momentum 252 sessions และ SMA200 เงินกำไรมาจากการเปลี่ยนแปลงราคาและผลตอบแทนที่รวมอยู่ในข้อมูล total-return การกลับเข้าเทรดเป็นตัวควบคุมการรับความเสี่ยง ไม่ได้สร้างแหล่งกำไรใหม่เอง</p>
<div class="method"><b>เงินที่ยังเสี่ยงได้</b> = มูลค่าบัญชี − (HWM − 1 ล้านบาท) − ค่าเดินระบบที่เหลือ − buffer 50,000 บาท<br><b>วงเงิน ETF</b> = ค่าที่น้อยกว่าระหว่าง 90% ของ equity กับ 6 × เงินที่ยังเสี่ยงได้ หลังหักต้นทุนคำสั่งที่จะเกิดขึ้น</div>
<p>×6 เป็นตัวคูณงบขาดทุนที่เหลือ ไม่มี leverage และไม่ใช่ลงทุน 6 เท่าของเงินทุน เงินสดไม่ได้ดอกเบี้ย พักเมื่อ current drawdown ถึง 800,000 บาทหรือ daily loss ถึงเกณฑ์ แล้วรอ 5 sessions ก่อนกลับเข้าเทรดด้วยงบที่เหลือ HWM ไม่ reset ข้ามเดือน/ปี หากถึง hard floor 1 ล้านบาทให้หยุดถาวร แต่ราคาที่กระโดดข้าม floor อาจทำให้ขาดทุนจริงเกินกรอบ</p>
<h2>เปรียบเทียบบนช่วงเดียวกัน · มกราคม–ตุลาคม 2026</h2>{cases_table}
<p>แต่ละแถวเริ่มด้วยทุน 10 ล้านบาทแยกกัน ห้ามบวกกำไรข้ามแถว แบบ matched permanent ใช้กฎ sizing และคำสั่งเหมือน recovery ก่อนพักครั้งแรก จึงแยกผลของการกลับเทรดได้: กำไรสุทธิลดลง {f(-increment)} บาท ส่วน baseline เดิมใช้การกำหนดขนาดอีกแบบ จึงใช้เทียบภาพรวมเท่านั้น</p>
<h2>กำไรที่รับรู้สุทธิแต่ละเดือน</h2>{months_table}
<p>ปิดสถานะสิ้นเดือนและหักค่าเดินระบบแล้ว กำไรตาม equity ตรงกับ realized net P&amp;L ในแบบจำลอง ตุลาคมได้ {f(months[-1]['pnl'])} บาท ยังไม่ถึงเป้า และช่วงกุมภาพันธ์–ตุลาคมรวม {f(sum(p['pnl'] for p in months[1:]))} บาท ไม่มีการถอนใช้เดือนละ 250,000 บาท ภาษีและ settlement ของ broker ยังไม่รวม</p>
<h2>12 แบบที่ใช้คัดเลือก · บัญชีต่อเนื่อง 2022–2025</h2>{dev_table}
<p>เริ่ม 10 ล้านบาทครั้งเดียวตลอด 48 เดือน ไม่มี annual reset และกันค่าเดินระบบครบช่วงพัฒนา เลือก <code>{escape(s['selected'])}</code> จากจำนวนเดือนถึงเป้า แล้วกำไรรวม ภายใต้กรอบ drawdown ย้อนหลัง ผลปีเหล่านี้ใช้เลือกค่าแล้ว จึงไม่ใช่หลักฐานใหม่ กฎที่เลือกถึงเป้าเพียง 4/48 เดือน</p>
<h2>ราคากระโดดผ่าน stop ได้: ทดสอบ gap ที่ทุกจุดปรับสถานะ</h2>{stress_table}
<p>ตัวเลขนี้เป็นสถานการณ์สมมติ: ETF ทุกตัวลงพร้อมกันตามเปอร์เซ็นต์ที่ระบุ แล้วปิดพร้อมต้นทุน วัด loss จาก HWM ใน snapshot ที่แย่ที่สุด ไม่ใช่ผลขาดทุนที่เกิดในข้อมูลย้อนหลังหรือการพยากรณ์ เมื่อ gap 20% ขอบเขต loss เกิน 1 ล้านบาทแล้ว จึงไม่เรียกกฎนี้ว่า “ขาดทุนไม่เกิน 10% แน่นอน”</p>
<h2>ตรวจซ้ำและข้อจำกัด</h2><p>สร้างบัญชีใหม่จาก ledger และราคาต้นทาง ตรวจ {marks:,} marks / {events:,} events รวมกำไรรายเดือน ค่าใช้จ่าย drawdown และ sizing หลังต้นทุน ตรวจแล้วว่าการต่อข้อมูลตุลาคมไม่เปลี่ยนทุกคำสั่งมกราคม–กันยายน ข้อมูล ETF เดือนตุลาคมครบ 22 sessions ทั้ง 6 ตัว ส่วน crypto ที่ขาดข้อมูลไม่ได้ถูกเติมหรือรวมผลเข้ามา</p>
<p>Fee/slippage สมมติอย่างละ 0.05% ต่อขา; stress อย่างละ 0.10% ค่าเดินระบบ 5,000 บาท/เดือน FX คงที่ 35 บาท/USD เป็น total-return units ไม่ใช่จำนวนหุ้นและปันผลจริงของ broker ไม่รวม FX/default/downtime/ภาษี และไม่มี live orders ผลย้อนหลัง 10 เดือนกับหนึ่งเดือนเพิ่มเติมยังไม่ใช่ forward paper trade หรือหลักฐานรายได้ครบปี</p>
<p class="note"><b>ข้อสรุปสำหรับงานรอบถัดไป:</b> รอบนี้ไม่สนับสนุนการแก้รายได้ด้วย re-entry เพียงอย่างเดียว เก็บกฎเดิมของบัญชีใช้งานไว้ การวิจัยต่อควรมุ่งหากลไกกำไรที่มีข้อมูลต้นทุนและความเสี่ยงครบ เช่น options แบบกำหนดขาดทุนสูงสุดล่วงหน้า หรือ spread ระหว่างตลาด โดยต้องมีประวัติราคา bid/ask และสภาพคล่องก่อนนำมาคิดกำไร ไม่ใส่รายได้สมมติให้ตัวเลขครบเป้า</p>
<p><a href="README.md">วิธีทำซ้ำและตาราง</a> · <a href="report.json">ผลทั้งหมด</a> · <a href="selection.json">ค่าที่ตรึง</a> · <a href="validation.json">ตรวจบัญชี</a> · <a href="../../recovery-risk-protocol.md">กติกา</a> · <a href="EVIDENCE.md">หลักฐานการทดสอบ</a></p>
</main></body></html>'''
    (out/'index.html').write_text(html)
    md=f'''# กลับเข้าเทรดด้วยงบขาดทุนที่เหลือ

**ยังไม่ผ่านเป้ากำไร 250,000 บาททุกเดือน และยังไม่เลือกใช้กฎใหม่** ทุน 10 ล้านบาท ผล ม.ค.–ต.ค. 2026 แบบ recovery กำไร {f(m['pnl'])} บาท เฉลี่ย {f(m['average_monthly'])} บาท ถึงเป้า 1/10 เดือน ต่ำกว่า matched permanent {f(-increment)} บาท; adverse drawdown ย้อนหลัง {f(m['adverse_dd'])} บาท แต่ gap stress 20% ฝ่าเพดาน 1 ล้านบาท

![ผลเปรียบเทียบและกำไรรายเดือน](comparison.png)

| กรณีแยกบัญชี | กำไรรวม ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | DD % |
|---|---:|---:|---:|---:|---:|
{chr(10).join(md_cases)}

ทุกกรณีเริ่ม 10 ล้านบาทแยกกัน ห้ามบวกผลข้ามแถว หัก fee/slippage อย่างละ 0.05% ต่อขาและค่าเดินระบบ 5,000 บาท/เดือนแล้ว แต่ไม่มีการถอนเงิน ไม่รวมภาษี, FX จริง, default และ downtime ใช้ total-return units/FX 35 ไม่ใช่หุ้น/ปันผลเงินสดของ broker

## แหล่งกำไรและกฎ

ใช้ ETF rotation `etf-252-1` เดิม สัญญาณจาก closes ที่ผ่านมา เลือก SPY/QQQ/GLD/TLT/DBC/SGOV ด้วย momentum 252 และ SMA200 พร้อม vol target 15% กำไรมาจากผลตอบแทนของสินทรัพย์ ไม่ใช่จากการเปิดบอทหรือการ re-entry เอง

คัด 12 policies: multiple 1/2/4/6 × cooldown 0/5/20 sessions บน **บัญชีต่อเนื่อง 2022–2025** ไม่มี annual reset เลือก `{s['selected']}` จากเดือนถึงเป้าและกำไรรวมเมื่อผ่านกรอบ DD ตาม [protocol](../../recovery-risk-protocol.md) ตรึง source/data/selection hash ก่อนคำนวณปี 2026 และก่อนดาวน์โหลดตุลาคม

Sizing = min(90% equity, multiple × max(0, equity − (HWM − 1m) − ค่าเดินระบบที่เหลือ − 50k)) โดยหัก projected fees/slippage ก่อนตรวจ cap; ×6 ไม่ใช่ leverage เงินสดไม่ได้ดอกเบี้ย ปีพัฒนากัน opex 48 เดือน ปี 2026 กันครบ 12 เดือนแม้ประเมินเพียง 10 เดือน

พักเมื่อ current DD 800k หรือ daily loss เทียบ previous close ถึง min(2%,200k) ขายที่ open ถัดไป หรือ open ปัจจุบันหากเพิ่งตรวจพบ gap รอ 5 sessions แล้ว RECOVERY ด้วย HWM เดิม ไม่ trigger ซ้ำเพราะขาดทุนเดิมเท่านั้น Daily stop ยังทำงานใน RECOVERY กลับ ACTIVE เมื่อ current DD ≤400k และ hard floor 1m ทำให้ DEAD ถาวร ไม่มี reset/เติมทุน ปิดสิ้นเดือนเพื่อรับรู้กำไร แต่ไม่ถอนเงิน

## ช่วงพัฒนาที่ใช้เลือกค่าแล้ว

| กฎ | กำไรรวม 48 เดือน ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | Adverse DD ฿ | กลับเทรด |
|---|---:|---:|---:|---:|---:|
{chr(10).join(md_dev)}

## ความหมายของปี 2026

ม.ค.–ก.ย. เคยตรวจมาแล้วและเป็นเหตุให้ทดลอง recovery จึงเป็น **diagnostic ไม่ใช่ unseen validation** บัญชีประเมินปี 2026 เริ่ม 10 ล้านบาทในเดือนมกราคมแยกจากบัญชีพัฒนา 2022–2025 ตุลาคมเป็นข้อมูลย้อนหลังเพิ่มเติมเพียงหนึ่งเดือน ดึงหลังตรึง policy ต่อบัญชี/HWM/ค่าใช้จ่ายจากกันยายน ไม่เริ่มใหม่ ผลตุลาคม {f(months[-1]['pnl'])} บาท ยังไม่ถึงเป้า ไม่มี forward paper หรืองานครบปี

ETF ตุลาคมครบ 22 sessions ทั้ง 6 symbols ใช้ XNYS calendar ตรวจ raw closes และ adjustment ratio 21 overlap sessions ก่อน bridge ที่ 30 ก.ย. แล้วต่อข้อมูลใหม่ เก็บประวัติเดิมทุกแถวไว้ตรงกัน Crypto ตุลาคมยังขาดข้อมูล จึงไม่รวมไว้หรือสร้างแท่งทดแทน

## Gap stress — สมมติทุก ETF ลงทันทีหลังเปิด/ปรับสถานะ

| ลดทันที | Loss จาก HWM ฿ | Snapshot | กรอบ |
|---|---:|---|---|
{chr(10).join(md_stress)}

คิด liquidating costs แล้ว ตัวเลขเป็นสถานการณ์ ไม่ใช่ขาดทุนที่เกิดจริงในประวัติหรือ forecast; sizing และ stop ไม่รับประกันขาดทุนสูงสุดในโลกจริง

## ทำซ้ำ

ติดตั้ง dependencies ของงาน backtest จาก `requirements/backtest.txt` และเตรียม cache งานก่อนตาม `scripts/fetch_profit_history.py` และ `scripts/fetch_diversified_history.py` ใช้ snapshot เดิมเพื่อให้ hashes ตรง ข้อมูล raw ไม่ commit ใน Git แต่ manifest, URL/query, hashes และ bridged data provenance อยู่ใน `report.json` และ cache

```sh
.venv/bin/python scripts/validate_recovery_research.py
.venv/bin/python scripts/render_recovery_report.py
.venv/bin/python -m unittest discover -s tests -p 'test_recovery*.py' -v

# รันวิจัยใหม่ลง directory แยก ไม่เขียนทับผลที่ตรึงไว้
.venv/bin/python scripts/run_recovery_research.py --phase develop --output /tmp/quant-recovery-reproduction
.venv/bin/python scripts/fetch_recovery_history.py --selection-dir /tmp/quant-recovery-reproduction --cache /tmp/quant-recovery-data
.venv/bin/python scripts/run_recovery_research.py --phase evaluate --output /tmp/quant-recovery-reproduction --extended-cache /tmp/quant-recovery-data
.venv/bin/python scripts/validate_recovery_research.py --output /tmp/quant-recovery-reproduction --cache /tmp/quant-recovery-data
```

ถ้าแหล่งข้อมูลแก้ประวัติ/factors จน hash เปลี่ยน ให้ทำชุดวิจัยใหม่ ไม่แก้ hash เพื่อให้ผ่าน และอย่าอ้างว่าการ rerun ที่เห็นผลแล้วเป็น unseen test

[ผลรายเดือน](index.html) · [ผล/manifest](report.json) · [selection](selection.json) · [development ledger](development-ledger.json.gz) · [evaluation ledgers](evaluation-ledgers.json.gz) · [ตรวจบัญชี](validation.json) · [หลักฐาน](EVIDENCE.md)
'''
    (out/'README.md').write_text(md)
    print(out/'index.html')


if __name__=='__main__':main()
