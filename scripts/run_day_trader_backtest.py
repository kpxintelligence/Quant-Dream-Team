#!/usr/bin/env python3
"""Run the frozen 2024 experiment and emit an inspectable report, ledgers and plot."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.day_backtest import Assumptions, experiment, helpers, load_data, signals_for

LABELS = {'walk_forward':'Walk-forward', 'default':'Default ORB',
          'best_hindsight':'Best hindsight', 'cash':'Cash'}
COLORS = {'walk_forward':'#1269a0', 'default':'#a44543', 'best_hindsight':'#a36b16', 'cash':'#78848d'}


def write_csv(path,rows):
    if not rows:
        path.write_text('no_trades\n')
        return
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader(); w.writerows(rows)


def monthly(result):
    previous=result['metrics']['initial_thb']
    ends={}
    for d in result['daily']:
        ends[d['date'][:7]]=d['equity_thb']
    rows=[]
    for month,value in sorted(ends.items()):
        rows.append({'month':month,'start_thb':round(previous,2),'end_thb':round(value,2),
                     'pnl_thb':round(value-previous,2),'return_pct':round(100*(value/previous-1),4)})
        previous=value
    return rows


def monthly_summary(result):
    rows=monthly(result)
    if not rows:
        raise ValueError('Monthly summary requires daily equity')
    return {'months':len(rows),
            'average_monthly_pnl_thb':round(sum(r['pnl_thb'] for r in rows)/len(rows),2),
            'positive_months':sum(r['pnl_thb']>0 for r in rows),
            'negative_months':sum(r['pnl_thb']<0 for r in rows),
            'zero_pnl_months':sum(r['pnl_thb']==0 for r in rows),
            'best_month':max(rows,key=lambda r:r['pnl_thb']),
            'worst_month':min(rows,key=lambda r:r['pnl_thb'])}


def capital_argument(value):
    try:
        return Assumptions(capital_thb=float(value)).capital_thb
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def parse_args(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/day-trader-2024')
    p.add_argument('--capital-thb',type=capital_argument,default=1_000_000,
                   help='Initial research capital in THB; does not change Growth account limits')
    p.add_argument('--output',type=Path,help='Report directory; defaults to a separate directory for each capital')
    a=p.parse_args(argv)
    if a.output is None:
        suffix='' if a.capital_thb==1_000_000 else f'-{a.capital_thb:.2f}'.rstrip('0').rstrip('.')+'thb'
        a.output=ROOT/('docs/reports/day-trader-2024'+suffix)
    return a


def chart(report,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.ticker import FuncFormatter
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'axes.edgecolor':'#c9d1d5','text.color':'#203039',
                         'axes.labelcolor':'#43545e','xtick.color':'#566772','ytick.color':'#566772'})
    fig,axes=plt.subplots(3,1,figsize=(12,9),gridspec_kw={'height_ratios':[2.2,1,1]},layout='constrained')
    fig.suptitle('DAY TRADER  /  2024 HISTORICAL REPLAY',x=.075,y=.98,ha='left',fontsize=19,fontweight='bold')
    capital=report['assumptions']['capital_thb']
    fig.text(.075,.935,f'THB {capital:,.2f} initial capital  |  Fees + slippage included  |  Constant FX assumption',fontsize=10)
    for name,r in report['results'].items():
        dates=[datetime.fromisoformat('2024-01-01')]+[datetime.fromisoformat(d['date']) for d in r['daily']]
        vals=[r['metrics']['initial_thb']]+[d['equity_thb'] for d in r['daily']]
        style='--' if name in ('best_hindsight','cash') else '-'
        axes[0].plot(dates,vals,label=LABELS[name],color=COLORS[name],ls=style,lw=2 if name=='walk_forward' else 1.4)
        axes[1].plot(dates,[0]+[-d['drawdown_pct'] for d in r['daily']],color=COLORS[name],ls=style,lw=1.3)
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e6:.2f}m'))
    axes[0].set_ylabel('Portfolio equity (THB)')
    axes[0].legend(loc='best',frameon=False,ncol=2)
    axes[1].set_ylabel('EOD drawdown (%)')
    axes[1].axhline(-10,color='#a44543',ls=':',lw=1)
    for ax in axes[:2]:
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2)); ax.xaxis.set_major_formatter(mdates.DateFormatter('%b'))
        ax.grid(axis='y',alpha=.2)
        ax.set_xlim(datetime(2024,1,1),datetime(2024,12,31))
    rows=monthly(report['results']['walk_forward'])
    axes[2].bar([r['month'][5:] for r in rows],[r['pnl_thb'] for r in rows],
                color=['#1269a0' if r['pnl_thb']>=0 else '#a44543' for r in rows],width=.65)
    axes[2].set_ylabel('Walk-forward\nmonthly net P&L (THB)')
    axes[2].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e3:,.0f}k'))
    axes[2].set_xlabel('Month in 2024'); axes[2].axhline(0,color='#aab5bc',lw=.8)
    axes[2].grid(axis='y',alpha=.2)
    fig.get_layout_engine().set(rect=(0,.035,1,.90))
    fig.text(.075,.015,'Community minute data; not independently audited. Hindsight selection is not a forecast. No live orders.',fontsize=9,color='#566772')
    fig.savefig(out/'equity.png',dpi=160,facecolor='white')
    plt.close(fig)


def render_html(report,out):
    rows=''
    for name in ('walk_forward','default','best_hindsight','cash'):
        m=report['results'][name]['metrics']
        rows+=f'<tr><th scope="row">{LABELS[name]}</th><td>{m["final_thb"]:,.2f}</td><td>{m["net_pnl_thb"]:+,.2f}</td><td>{m["return_pct"]:+.2f}%</td><td>{m["max_drawdown_pct"]:.2f}%</td><td>{m["trades"]}</td></tr>'
    months=''.join(f'<tr><th scope="row">{r["month"]}</th><td>{html.escape(r["selected"])}</td><td>{r["training_start"]} – {r["training_end"]}</td><td>{r["best_training_return_pct"]:+.2f}%</td></tr>' for r in report['selection'])
    quality=report['data_quality']
    walk=report['results']['walk_forward']['metrics']
    best=report['results']['best_hindsight']['metrics']
    assumptions=report['assumptions']
    capital=assumptions['capital_thb']
    summary=monthly_summary(report['results']['walk_forward'])
    selections={r['month']:r['selected'] for r in report['selection']}
    income_rows=''.join(f'<tr><th scope="row">{r["month"]}</th><td>{r["pnl_thb"]:+,.2f}</td><td>{r["return_pct"]:+.2f}%</td><td>{r["end_thb"]:,.2f}</td><td>{html.escape(selections[r["month"]])}</td></tr>' for r in monthly(report['results']['walk_forward']))
    body=f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Day Trader — ผลจำลองย้อนหลัง {capital:,.0f} บาท / 2024</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f5;color:#203039;font:16px/1.75 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:48px 28px}}header{{border-top:5px solid #1269a0;padding:24px 0}}.eyebrow{{font-size:12px;letter-spacing:.15em;color:#647781}}h1{{font-size:clamp(28px,5vw,42px);line-height:1.35;margin:12px 0}}h2{{font-size:23px;margin-top:36px}}.intro{{max-width:850px;color:#425963}}.callout{{border-left:4px solid #1269a0;padding:16px 22px;background:#e9f1f5}}.figure{{background:white;padding:12px;margin:28px 0}}img{{display:block;width:100%;height:auto}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px;background:white}}th,td{{text-align:right;padding:13px 14px;border-bottom:1px solid #dbe2e5;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}thead{{background:#e8edef}}.notes{{font-size:14px;color:#576b76}}a{{color:#1269a0}}code{{font-size:13px;overflow-wrap:anywhere}}footer{{margin-top:40px;border-top:1px solid #ccd6db;padding-top:20px;font-size:13px;color:#647781}}@media(max-width:600px){{main{{padding:24px 16px}}.figure{{padding:0}}}}
</style><main><header><div class="eyebrow">QUANT DREAM TEAM · RESEARCH REPORT · PAPER ONLY</div><h1>{capital/1e6:g} ล้านบาท ใน 1 ปี<br>Day Trader ทำได้แค่ไหน</h1><p class="intro">ข้อมูลย้อนหลัง 2 ม.ค.–31 ธ.ค. 2024 รวม 252 วันซื้อขาย ทดสอบ 126 แบบจาก AAPL, MSFT, NVDA, QQQ, SPY และ TSLA ด้วยแท่ง 5 นาที ไม่ใช่การรอเทรดอีกหนึ่งปี และไม่มีคำสั่งเงินจริง</p></header>
<div class="callout"><strong>ผลที่ควรใช้ดูการเลือกกลยุทธ์จากอดีต: Walk-forward</strong><br>ปลายปี {walk['final_thb']:,.2f} บาท · กำไร/ขาดทุนสุทธิ {walk['net_pnl_thb']:+,.2f} บาท ({walk['return_pct']:+.2f}%) · drawdown สูงสุดที่วัด {walk['max_drawdown_pct']:.2f}%<br>เลือกกลยุทธ์ก่อนเริ่มแต่ละเดือนจาก 3 เดือนก่อนหน้า ไม่รวมกำไรช่วงฝึก</div>
<figure class="figure"><img src="equity.png" alt="กราฟ equity เปรียบเทียบสี่กรณี, drawdown สิ้นวัน และกำไรขาดทุนรายเดือนเป็นบาทของ walk-forward"><figcaption class="notes">สัญญาณ 5 นาที / จำลอง fill และวัด drawdown ที่ open/close ทุก 1 นาที; กราฟ drawdown แสดงสิ้นวัน จึงอาจน้อยกว่าค่าสูงสุดในตาราง</figcaption></figure>
<h2>ผลหลังต้นทุน</h2><div class="scroll"><table><thead><tr><th>วิธี</th><th>เงินปลายปี (บาท)</th><th>กำไร/ขาดทุน (บาท)</th><th>ผลตอบแทน</th><th>Max DD</th><th>รายการ</th></tr></thead><tbody>{rows}</tbody></table></div>
<p><strong>Best hindsight:</strong> <code>{html.escape(report['best_hindsight_strategy'])}</code> ได้ {best['return_pct']:+.2f}% เป็นผู้ชนะเมื่อเห็นผลครบปีแล้ว จึงมี selection bias และไม่ควรใช้ตัวเลขนี้เป็นรายได้ที่คาดหวังล่วงหน้า ผู้ชนะเมื่อรวมตัวเลือกเงินสด: <code>{html.escape(report['best_including_cash'])}</code></p>
<h2>ถ้าดูเป็นรายเดือน ได้หรือเสียเท่าไร</h2><p>Walk-forward มีเดือนกำไร {summary['positive_months']} เดือน ขาดทุน {summary['negative_months']} เดือน และผลสุทธิเป็นศูนย์ {summary['zero_pnl_months']} เดือน เฉลี่ย <strong>{summary['average_monthly_pnl_thb']:+,.2f} บาท/เดือน</strong> เดือนดีที่สุด {summary['best_month']['month']} ({summary['best_month']['pnl_thb']:+,.2f} บาท) เดือนแย่ที่สุด {summary['worst_month']['month']} ({summary['worst_month']['pnl_thb']:+,.2f} บาท)</p><p>ตัวเลขนี้คือกำไรขาดทุนจำลองหลังค่าธรรมเนียมและ slippage ไม่ใช่เงินเดือนหรือรายได้ที่ถอนออกจริง ไม่มีการถอนระหว่างปี ขนาดคำสั่งปรับตาม equity ที่เหลือ รายได้จริงล่วงหน้ายังประเมินจากการทดลองปีเดียวไม่ได้</p>
<div class="scroll"><table><thead><tr><th>เดือน</th><th>กำไร/ขาดทุนสุทธิ (บาท)</th><th>ผลตอบแทน</th><th>เงินปลายเดือน (บาท)</th><th>กลยุทธ์ที่เลือกก่อนเดือน</th></tr></thead><tbody>{income_rows}</tbody></table></div>
<h2>สมมติฐานและมาตรการความเสี่ยง</h2><p>ทุน {capital:,.2f} บาท คิด FX คงที่ <strong>{assumptions['thb_per_usd']:g} บาท/USD</strong> เป็นสมมติฐาน ไม่รวมกำไรขาดทุนค่าเงิน ภาษี ดอกเบี้ยเงินสด และค่าใช้จ่ายระบบ/ข้อมูล ค่าธรรมเนียม {assumptions['fee']*100:.2f}% และ slippage {assumptions['slippage']*100:.2f}% ต่อขา ซื้อที่ open หลังแท่งสัญญาณปิด หุ้นเต็มจำนวน ไม่ใช้ leverage จำกัดรายการละ 25% ของ equity และ 3 รายการต่อวัน จำกัดจำนวนหุ้นด้วย 1% ของ volume แท่ง 5 นาทีที่ปิดก่อนหน้า ยังไม่ได้จำลอง order book หรือ market impact ตามขนาดคำสั่ง จึงไม่ควรตีความว่าทุนเพิ่มแล้วกำไรเพิ่มตรงสัดส่วน</p><p>Walk-forward มีค่าธรรมเนียม {walk['fees_thb']:,.2f} บาท และ slippage รวมการปัดราคาเสียเปรียบ {walk['slippage_thb']:,.2f} บาท ซึ่งรวมในผลสุทธิแล้ว ไม่ต้องหักซ้ำ</p><p>เสี่ยงตาม stop รวมต้นทุน 0.5% ต่อรายการ; open risk 2%; ขาดทุนรายวัน 2% หยุดเปิดเพิ่ม; drawdown 5% ลดขนาด และ 10% ล็อกเปิดเพิ่มต่อเนื่อง ไม่รีเซ็ตเดือนใหม่ Stop ไม่รับรองราคาขาย: gap อาจทำให้ขาดทุนเกินแผน แท่งที่แตะ stop และ target พร้อมกันให้นับ stop ก่อน</p><p class="notes">เป็นทุนเฉพาะการวิจัยย้อนหลัง บัญชี Growth ยังมีเพดาน {report['policy']['max_capital_thb']:,.0f} บาท และไม่มีการปรับบัญชีหรือเปิดเงินจริงจากรายงานนี้</p>
<h2>การเลือกก่อนเริ่มแต่ละเดือน</h2><div class="scroll"><table><thead><tr><th>เดือนทดสอบ</th><th>แบบที่เลือก</th><th>ข้อมูลฝึกก่อนเดือนนั้น</th><th>ผลฝึกดีที่สุด</th></tr></thead><tbody>{months}</tbody></table></div><p class="notes">CASH หมายถึงไม่มีแบบที่ทำกำไรสุทธิในช่วงฝึก ผลฝึกไม่ใช่กำไรเดือนทดสอบ และ hard halt ของบัญชีทดสอบยังคงอยู่แม้เดือนใหม่เลือกแบบใหม่</p>
<h2>ข้อมูลและสิ่งที่การทดลองนี้ยังตอบไม่ได้</h2><p>ใช้ชุดข้อมูล community <a href="https://huggingface.co/datasets/ggaddam/OHLCV-1m">OHLCV-1m</a> ที่ผู้เผยแพร่ระบุว่ามาจาก Finnhub ตรึง snapshot <code>{report['dataset']['revision']}</code> ยังไม่ได้ตรวจราคาทุกแท่งเทียบ exchange จึงเป็นผลวิจัยเบื้องต้น</p><p>ช่วงทดสอบ {quality['test_sessions']} วันซื้อขาย × 6 ตัว มีข้อมูลขาด {quality['missing_1m']:,} symbol-minutes รวม AAPL วันที่ 13 พ.ย. ที่ขาดทั้งวัน กักกัน {quality['quarantined_conflict_minutes']} timestamps ที่ราคาซ้ำขัดแย้ง มี {quality['missing_5m']} ช่อง 5 นาทีหาย และ {quality['incomplete_5m']} แท่งไม่ครบ 5 นาที ไม่มีการสร้างราคาเติม หากมีสถานะแล้วข้อมูลขาดจะออกที่ราคาแรกที่กลับมาเห็น ช่วงที่ราคาไม่ทราบอาจมี stop เกิดขึ้นก่อนเวลาที่แบบจำลองเห็น หากไม่มีราคาจนจบวันจะคงสถานะจนออกด้วยราคาจริงถัดไปและนับคืนใน <code>outage_position_nights</code> ผล walk-forward ครั้งนี้ค้างจาก outage {walk['outage_position_nights']} คืน</p><p>Universe คงที่มี survivorship bias, ไม่มีหุ้นทั้งตลาด ณ เวลานั้น, ไม่มี historical news/SEC/PTR snapshots จึงทดสอบเฉพาะ <strong>ORB Entry/Exit และการจำลองบัญชีความเสี่ยง</strong> ไม่ใช่ทั้ง 11 skills พร้อมกัน ข้อมูล OHLC บอกลำดับราคาภายในแท่งและคิวคำสั่งจริงไม่ได้ ผลที่ดีที่สุดจำกัดเฉพาะ 126 แบบและต้นทุนที่กำหนด ไม่รับรองผลในอนาคต</p>
<h2>ตรวจรายละเอียดและรันซ้ำ</h2><p><a href="report.json">ผลและ metadata (JSON)</a> · <a href="equity.csv">Equity รายวัน</a> · <a href="monthly.csv">ผลรายเดือน</a> · <a href="trades-walk_forward.csv">รายการ Walk-forward</a> · <a href="ranking.csv">อันดับ 126 แบบ</a> · <a href="../../day-trader-backtest-protocol.md">วิธีทดลองและข้อจำกัด</a></p>
<footer>Generated {html.escape(report['generated_at'])} · Source/code fingerprints in report.json · Live orders submitted: 0</footer></main></html>'''
    (out/'index.html').write_text(body,encoding='utf-8')


def render_markdown(report,out):
    capital=report['assumptions']['capital_thb']
    summary=monthly_summary(report['results']['walk_forward'])
    selections={r['month']:r['selected'] for r in report['selection']}
    lines=[f'# Day Trader: ผลย้อนหลัง {capital/1e6:g} ล้านบาท / ปี 2024','',
           ('**ผลเบื้องต้น: ไม่มีแบบที่กำไรสุทธิใน 126 แบบ ภายใต้ต้นทุนและความเสี่ยงชุดนี้**'
            if report['best_including_cash']=='CASH' else '**มีแบบที่ชนะเงินสดในช่วงย้อนหลังนี้ แต่ไม่รับรองผลในอนาคต**'),'',
           'ช่วง 2024-01-01 ถึง 2024-12-31 รวม 252 วันซื้อขาย สัญญาณ ORB 5 นาที / จำลอง fill 1 นาที ใช้ Oct–Dec 2023 เริ่มต้นการฝึก ไม่มีคำสั่งเงินจริง','',
           '| วิธี | เงินปลายปี (บาท) | กำไร/ขาดทุน | ผลตอบแทน | Max DD | รายการ |',
           '|---|---:|---:|---:|---:|---:|']
    for name in ('walk_forward','default','best_hindsight','cash'):
        m=report['results'][name]['metrics']
        lines.append(f'| {LABELS[name]} | {m["final_thb"]:,.2f} | {m["net_pnl_thb"]:+,.2f} | {m["return_pct"]:+.2f}% | {m["max_drawdown_pct"]:.2f}% | {m["trades"]} |')
    lines += ['', '![Equity, drawdown and monthly net P&L](equity.png)','',
              'Walk-forward เลือกแบบจาก 3 เดือนก่อนหน้าแล้วตรึงในเดือนใหม่ บัญชีและ risk halt ต่อเนื่อง; Best hindsight เลือกแบบคงที่หลังเห็นครบปีแล้ว จึงมี selection bias สองกรณีนี้ใช้วิธีเลือกต่างกัน ไม่ใช่คู่แข่งที่มีโอกาสรู้อดีตเท่ากัน','',
              f'แบบคงที่ดีที่สุด: `{report["best_hindsight_strategy"]}`; รวมตัวเลือกเงินสดแล้วผู้ชนะคือ `{report["best_including_cash"]}`','',
              '## กำไรขาดทุนรายเดือนของ Walk-forward','',
              f"เฉลี่ย **{summary['average_monthly_pnl_thb']:+,.2f} บาท/เดือน**; เดือนกำไร {summary['positive_months']} เดือน, ขาดทุน {summary['negative_months']} เดือน, ผลเป็นศูนย์ {summary['zero_pnl_months']} เดือน เป็นผลบัญชีจำลอง ไม่ใช่รายได้ประจำ และไม่มีการถอนเงินระหว่างปี",'',
              '| เดือน | กำไร/ขาดทุนสุทธิ (บาท) | ผลตอบแทน | เงินปลายเดือน (บาท) | แบบที่เลือกก่อนเดือน |',
              '|---|---:|---:|---:|---|']
    for r in monthly(report['results']['walk_forward']):
        lines.append(f'| {r["month"]} | {r["pnl_thb"]:+,.2f} | {r["return_pct"]:+.2f}% | {r["end_thb"]:,.2f} | {selections[r["month"]]} |')
    lines += ['', '## ต้นทุนและขอบเขต','',
              '| ต้นทุนในบัญชีจำลอง | ค่าธรรมเนียม (บาท) | Slippage + adverse rounding (บาท) |',
              '|---|---:|---:|']
    for name in ('walk_forward','default','best_hindsight'):
        m=report['results'][name]['metrics']; lines.append(f'| {LABELS[name]} | {m["fees_thb"]:,.2f} | {m["slippage_thb"]:,.2f} |')
    lines += ['', 'ต้นทุนในตารางรวมอยู่ในผลสุทธิแล้ว ไม่ต้องหักซ้ำ ค่าธรรมเนียม 0.10% + slippage 0.10% ต่อขา เป็นสมมติฐานการทดลอง ไม่ใช่ราคา broker ที่ยืนยันแล้ว คิด FX คงที่ 35 บาท/USD ไม่รวม FX จริง ภาษี ดอกเบี้ยเงินสด หรือค่าใช้จ่ายระบบ/ข้อมูล การเปลี่ยนต้นทุนต้องรันเลือกกลยุทธ์ใหม่ ไม่สามารถใช้ตัวเลข gross เป็นกำไรที่คาดหวัง','',
              f"ทุนวิจัย {capital:,.2f} บาท รัน sizing/selection ใหม่ทั้งหมด หุ้นเต็มจำนวน จำกัด 1% ของ volume แท่งก่อนหน้า ไม่ได้จำลอง order book หรือ market impact ตามขนาดคำสั่ง บัญชี Growth ยังมีเพดาน {report['policy']['max_capital_thb']:,.0f} บาท ไม่มีการปรับบัญชีหรือเปิดเงินจริงจากการทดลองนี้",'',
              'สถานะ `completed-research-with-data-gaps`: ข้อมูล community มี 52 timestamps ขัดแย้งที่กักกันออก; ปีทดสอบขาด 4,883 symbol-minutes รวม AAPL 2024-11-13 ทั้งวัน และมี 6 symbol-sessions ที่ไม่มีราคา flat-by เก็บ coverage ใน JSON ไม่ใช่ข้อมูลผ่าน independent exchange audit ราคาภายในช่องว่างยังไม่ทราบ','',
              'ทดสอบเฉพาะ ORB Entry/Exit และ simulator ของ Quant ไม่ใช่ทั้ง 11 skills พร้อมกัน ไม่มี historical news/SEC/PTR snapshots และ universe ไม่ใช่ทั้งตลาดแบบ point-in-time ผลนี้ยังไม่แสดงหลักฐานเพียงพอว่าชุดนี้สร้างกำไรสุทธิภายใต้สมมติฐานที่ทดสอบ','',
              '[เปิด HTML พร้อมกราฟ](index.html) · [วิธีทดลองและรันซ้ำ](../../day-trader-backtest-protocol.md) · [JSON](report.json) · [Equity CSV](equity.csv) · [Monthly CSV](monthly.csv) · [Walk-forward trades](trades-walk_forward.csv) · [126-model ranking](ranking.csv)','',
              'แหล่งราคา: [ggaddam/OHLCV-1m](https://huggingface.co/datasets/ggaddam/OHLCV-1m), revision `'+report['dataset']['revision']+'`; hashes และที่มารายเดือนอยู่ใน report.json','']
    (out/'README.md').write_text('\n'.join(lines),encoding='utf-8')


def export(report,out):
    out.mkdir(parents=True,exist_ok=True)
    report['rendered_at']=datetime.now(timezone.utc).isoformat()
    report['monthly_summary']={name:monthly_summary(result) for name,result in report['results'].items()}
    # Rendering can be repeated without recomputing the unchanged trading model.
    report.setdefault('code_sha256',{})['scripts/run_day_trader_backtest.py']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    write_csv(out/'ranking.csv',report['ranking_hindsight'])
    equities=[]; months=[]
    for name,result in report['results'].items():
        write_csv(out/f'trades-{name}.csv',result['trades'])
        equities.extend({'method':name,**r} for r in result['daily'])
        months.extend({'method':name,**r} for r in monthly(result))
    write_csv(out/'equity.csv',equities); write_csv(out/'monthly.csv',months)
    chart(report,out); render_html(report,out); render_markdown(report,out)


def main():
    a=parse_args()
    assumptions=Assumptions(capital_thb=a.capital_thb)
    signal_days,sessions,meta=load_data(a.cache)
    days,_,_=load_data(a.cache,interval=1)
    # Independently check the explicit session list, not just the manifest's flag.
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2023-10-01',end='2024-12-31')
    expected={str(d.date()):{'open':int(r['open'].timestamp()),'close':int(r['close'].timestamp())}
              for d,r in cal.schedule.loc['2023-10-01':'2024-12-31'].iterrows()}
    if expected!=sessions:
        raise ValueError('Historical calendar mismatch')
    entry,exit_=helpers(sessions)
    print('Preparing causal ORB signals...',flush=True)
    signals=signals_for(signal_days,sessions,entry)
    report=experiment(days,sessions,signals,exit_,assumptions,progress=lambda s:print(s,flush=True))
    coverage=[r for r in meta['coverage'] if r['date'].startswith('2024-')]
    report['dataset']={k:meta[k] for k in ('dataset','revision','source_claim','bars_sha256','minute_bars_sha256','sources','calendar_version')}
    report['data_quality']={'test_sessions':sum(d.startswith('2024-') for d in sessions),
                            'missing_5m':sum(r['expected_5m']-r['observed_5m'] for r in coverage),
                            'incomplete_5m':sum(r['incomplete_5m'] for r in coverage),
                            'missing_1m':sum(r['missing_1m'] for r in coverage),
                            'quarantined_conflict_minutes':meta['quarantined_conflict_minutes'],'coverage':coverage}
    report['data_quality']['missing_symbol_sessions']=[{'date':r['date'],'symbol':r['symbol']} for r in coverage if r['missing_session']]
    report['data_quality']['no_flat_by_quote']=[{'date':r['date'],'symbol':r['symbol']} for r in coverage if r['no_flat_by_quote']]
    report['status']='completed-research-with-data-gaps' if report['data_quality']['missing_1m'] else report['status']
    report['generated_at']=datetime.now(timezone.utc).isoformat()
    report['code_sha256']={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in (
        ROOT/'quant_core/day_backtest.py',Path(__file__).resolve(),ROOT/'scripts/fetch_day_trader_history.py',
        ROOT/'vendor/day-trader.lock.json',ROOT/'docs/day-trader-backtest-protocol.md')}
    export(report,a.output)
    print(json.dumps({k:r['metrics'] for k,r in report['results'].items()},indent=2))
    print('REPORT',a.output/'index.html',flush=True)


if __name__=='__main__':
    main()
