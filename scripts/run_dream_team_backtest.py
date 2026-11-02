#!/usr/bin/env python3
"""Run two explicitly separate Dream Team component scenarios for calendar 2024."""
import argparse
from datetime import datetime,timezone
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.dream_backtest import Assumptions,etf_barbell,load_data,metrics,yield_core
from scripts.run_day_trader_backtest import monthly,monthly_summary,write_csv

LABELS={'yield_core':'Yield 85% + Cash 15%','etf_barbell':'ETF Barbell','cash':'Cash (zero interest)',
        'day_trader':'Day Trader walk-forward','spy_buy_hold':'SPY buy-and-hold'}
COLORS={'yield_core':'#168278','etf_barbell':'#1765a0','cash':'#839099','day_trader':'#b16a34','spy_buy_hold':'#79659a'}


def curves(report):
    return {**report['results'],**report.get('comparisons',{})}


def chart(report,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.ticker import FuncFormatter
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'axes.edgecolor':'#ccd5d9','text.color':'#22343e'})
    fig,axes=plt.subplots(3,1,figsize=(12,9),gridspec_kw={'height_ratios':[2.1,1,1.1]},layout='constrained')
    fig.suptitle('DREAM TEAM  /  2024 COMPONENT RESEARCH',x=.075,y=.98,ha='left',fontsize=18,fontweight='bold')
    fig.text(.075,.936,f"Separate THB {report['assumptions']['capital_thb']:,.0f} accounts  |  Modeled costs included  |  Constant FX",fontsize=10)
    for name,r in curves(report).items():
        dates=[datetime(2024,1,1)]+[datetime.fromisoformat(d['date']) for d in r['daily']]
        style='--' if name in ('cash','day_trader','spy_buy_hold') else '-'
        axes[0].plot(dates,[r['metrics']['initial_thb']]+[d['equity_thb'] for d in r['daily']],
                     color=COLORS[name],ls=style,label=LABELS[name],lw=1.8)
        axes[1].plot(dates,[0]+[-d['drawdown_pct'] for d in r['daily']],color=COLORS[name],ls=style,lw=1.3)
    axes[0].set_ylabel('Portfolio equity (THB)');axes[0].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e6:.2f}m'))
    axes[0].legend(frameon=False,ncol=2,loc='best')
    axes[1].set_ylabel('EOD drawdown (%)')
    for ax in axes[:2]:
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2));ax.xaxis.set_major_formatter(mdates.DateFormatter('%b'))
        ax.set_xlim(datetime(2024,1,1),datetime(2024,12,31));ax.grid(axis='y',alpha=.2)
    for name,offset in (('yield_core',-.19),('etf_barbell',.19)):
        rows=monthly(report['results'][name])
        axes[2].bar([i+offset for i in range(1,13)],[r['pnl_thb'] for r in rows],width=.36,color=COLORS[name],label=LABELS[name])
    axes[2].set_xticks(range(1,13));axes[2].set_xlabel('Month in 2024')
    axes[2].set_ylabel('Monthly net P&L (THB)');axes[2].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1000:,.0f}k'))
    axes[2].axhline(0,color='#9baab1',lw=.8);axes[2].grid(axis='y',alpha=.2)
    fig.get_layout_engine().set(rect=(0,.035,1,.90))
    fig.text(.075,.015,'Not a full-stack replay. Alpha / cross-exchange / Hummingbot / DeFi returns not simulated. No withdrawals or live orders.',fontsize=9)
    fig.savefig(out/'equity.png',dpi=160,facecolor='white');plt.close(fig)


def render(report,out):
    rows=[];markdown=[]
    for name,r in curves(report).items():
        m=r['metrics'];s=monthly_summary(r)
        values=[LABELS[name],f'{m["final_thb"]:,.2f}',f'{m["net_pnl_thb"]:+,.2f}',f'{m["return_pct"]:+.2f}%',
                f'{s["average_monthly_pnl_thb"]:+,.2f}',f'{m["max_drawdown_pct"]:.2f}%']
        rows.append('<tr>'+''.join(f'<td>{html.escape(v)}</td>' for v in values)+'</tr>')
        markdown.append('| '+' | '.join(values)+' |')
    monthly_rows=[];monthly_md=[]
    y=monthly(report['results']['yield_core']);e=monthly(report['results']['etf_barbell'])
    for left,right in zip(y,e):
        assert left['month']==right['month']
        values=[left['month'],f'{left["pnl_thb"]:+,.2f}',f'{right["pnl_thb"]:+,.2f}']
        monthly_rows.append('<tr>'+''.join(f'<td>{v}</td>' for v in values)+'</tr>')
        monthly_md.append('| '+' | '.join(values)+' |')
    a=report['assumptions'];ym=report['results']['yield_core']['metrics'];em=report['results']['etf_barbell']['metrics']
    tables='<table><thead><tr><th>กรณี</th><th>เงินปลายปี (บาท)</th><th>กำไร/ขาดทุน (บาท)</th><th>ผลตอบแทน</th><th>เฉลี่ย/เดือน (บาท)</th><th>Max DD</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table>'
    month_table='<table><thead><tr><th>เดือน</th><th>Yield + เงินสด (บาท)</th><th>ETF Barbell (บาท)</th></tr></thead><tbody>'+''.join(monthly_rows)+'</tbody></table>'
    scope=''.join(f'<tr><td>{html.escape(r["engine"])}</td><td>{html.escape(r["coverage"])}</td></tr>' for r in report['component_scope'])
    intro=f"สองกรณีใช้ทุนก้อนละ {a['capital_thb']/1e6:g} ล้านบาทแยกกัน ไม่ได้นำกำไรมาบวกรวม และยังไม่ใช่ backtest ทั้ง Dream Team: ไม่มีสัญญาณ AI และ order book/DeFi snapshots ครบปี"
    yield_text=f"ใช้ทุน 85% เป็น core ซื้อ BTC spot ด้วยหนึ่งในสามของ core และ short จำนวน BTC เท่ากัน ที่เหลือเป็นหลักประกันเงินสด อีก 15% ถือเงินสดแทน Alpha เปิดครั้งเดียวต้นปี ปิดด้วยเหตุ {ym['exit_reason']} วันที่ {ym['exit_time']} แล้วไม่เปิดใหม่อัตโนมัติ รับ/จ่าย funding {ym['funding_thb']:+,.2f} บาท รวม {ym['funding_payments']} รอบ; basis P&L {ym['basis_pnl_thb']:+,.2f} บาท; ค่าธรรมเนียม {ym['fees_thb']:,.2f} บาท และ slippage {ym['slippage_thb']:,.2f} บาท รวมต้นทุนในผลสุทธิแล้ว"
    etf_text=f"ใช้กฎจริงจาก ETF engine: SPY, GLD, SGOV และ TQQQ ปรับตาม SMA200 ของ SPY กับ VIX เพิ่มสมมติฐานเรียก rebalance เดือนละครั้ง วางแผนด้วยข้อมูลถึงวันก่อนหน้าแล้วจำลอง fill วันถัดไป กันเงินสด 1% ใช้ adjusted close รวมเงินจ่ายที่ reinvest แล้ว TQQQ มี leverage ภายใน ค่าธรรมเนียม {em['fees_thb']:,.2f} บาท และ slippage {em['slippage_thb']:,.2f} บาท ไม่มี global drawdown stop ใน legacy ETF engine"
    growth_months=sum(r['regime']=='Growth & Income' for r in report['results']['etf_barbell']['selection'])
    etf_text+=f" ปีนี้เลือก Growth & Income {growth_months}/12 เดือน ผลบวกจึงไม่ใช่หลักฐานว่า AI เลือกจังหวะชนะตลาด เทียบกับ SPY buy-and-hold ซึ่งกัน cash 1% ใช้วันเข้า/ออกและต้นทุนเดียวกันในตาราง"
    limitations=f"ค่าธรรมเนียม {100*a['fee']:.2f}% และ slippage {100*a['slippage']:.2f}% ทุกขาเป็นสมมติฐาน ไม่ใช่อัตราบัญชีผู้ใช้ FX คงที่ {a['thb_per_usd']:g} บาท/USD และ USDT=USD ไม่รวมภาษี FX/depeg ดอกเบี้ยเงินสด ค่าระบบ/ข้อมูล exchange failure/ADL หรือผลกระทบคำสั่งต่อ order book ไม่มีการถอนเงินระหว่างปี ค่าเฉลี่ยรายเดือนจึงไม่ใช่รายได้ประจำที่ถอนจริง Guard ใช้ rate ที่ชำระแล้วแทน quote ที่ daemon เห็นในอดีตซึ่งไม่มี snapshot เวลาออกจึงอาจต่างกัน ETF ledger เป็นหน่วย total-return ที่ปรับแล้ว ไม่ใช่จำนวนหุ้นสำหรับส่งคำสั่ง broker"
    quality=f"Binance ตรวจ checksum ของ 48 archives และความครบถ้วน: ราคา spot/perp/mark อย่างละ {report['dataset']['hourly_rows_per_market']:,} แท่งรายชั่วโมง กับ funding {report['dataset']['funding_events']:,} รอบ ใช้ mark ที่ open ชั่วโมงแทน settlement mark ระดับ tick ผล Funding จึงยังเป็นค่าประมาณ ETF/VIX จาก Yahoo มี {report['dataset']['etf_sessions']} sessions ในปี 2024 และ warmup ปี 2023 ตรวจเทียบปฏิทิน XNYS แต่ยังไม่ได้ audit ราคาทุกจุดกับอีกผู้ให้ข้อมูล Drawdown ของ ETF วัดสิ้นวัน จึงอาจต่ำกว่าการลดลงระหว่างวัน"
    links='<a href="report.json">JSON / metadata</a> · <a href="monthly.csv">ผลรายเดือน CSV</a> · <a href="trades-etf_barbell.csv">รายการ ETF</a> · <a href="trades-yield_core.csv">สองขา Yield</a> · <a href="funding.csv">Funding ledger</a> · <a href="../../dream-team-backtest-protocol.md">วิธีทดลองและรันซ้ำ</a>'
    body=f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Dream Team — จำลองทุน {a['capital_thb']:,.0f} บาท / 2024</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f5;color:#22343e;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:44px 28px}}header{{border-top:5px solid #168278;padding-top:24px}}h1{{font-size:clamp(28px,5vw,42px);line-height:1.35}}h2{{font-size:24px;margin-top:36px}}.eyebrow{{font-size:12px;letter-spacing:.15em;color:#60757d}}.callout{{background:#e5f0ee;padding:18px 22px;border-left:4px solid #168278}}figure{{margin:28px 0;background:white;padding:12px}}img{{width:100%;height:auto;display:block}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;background:white;width:100%;font-size:14px}}td,th{{padding:12px 14px;border-bottom:1px solid #d8e1e4;text-align:right;white-space:nowrap}}td:first-child,th:first-child{{text-align:left}}thead{{background:#e7edef}}.scope td{{white-space:normal;text-align:left}}.notes,footer{{font-size:14px;color:#536b76}}a{{color:#1765a0}}footer{{margin-top:36px;border-top:1px solid #cbd5d9;padding-top:20px}}@media(max-width:600px){{main{{padding:24px 16px}}figure{{padding:0}}}}</style>
<main><header><div class="eyebrow">QUANT DREAM TEAM · COMPONENT RESEARCH · 2024</div><h1>Dream Team กับทุน {a['capital_thb']/1e6:g} ล้านบาท<br>ผลจากส่วนที่จำลองได้</h1><p>ทดลองย้อนหลัง 1 ม.ค.–31 ธ.ค. 2024 ตามกติกาที่กำหนดก่อนคำนวณผล ไม่ได้เลือกพารามิเตอร์เพื่อทำให้ตัวเลขสูงที่สุด</p></header><div class="callout">{intro}</div>
<figure><img src="equity.png" alt="กราฟพอร์ตแยกกรณี Yield, ETF, Day Trader และเงินสด พร้อม drawdown และกำไรขาดทุนรายเดือน"><figcaption class="notes">แต่ละเส้นเริ่มจากทุนเท่ากัน เป็นคนละบัญชีจำลอง ค่าเฉลี่ยรายเดือนเป็น P&L ไม่มีการถอนเงิน</figcaption></figure>
<h2>ผลหลังต้นทุนจำลอง</h2><div class="scroll">{tables}</div><p class="notes">Day Trader เป็นผล ORB walk-forward จากรายงานก่อนหน้าในปีเดียวกัน Cash ไม่คิดดอกเบี้ย Max DD ของ Yield วัดรายชั่วโมง, ETF สิ้นวัน, Day Trader ภายในนาที จึงมีความละเอียดต่างกัน</p>
<h2>กำไรขาดทุนทั้ง 12 เดือน</h2><div class="scroll">{month_table}</div><p class="notes">P&L รายเดือนรวมมูลค่าที่ยังไม่ปิดสถานะ ปิดทุกสถานะคงเหลือสิ้นปีและหักต้นทุนแล้ว</p>
<h2>A · Yield 85% + เงินสด 15%</h2><p>{yield_text}</p><h2>B · ETF Barbell</h2><p>{etf_text}</p>
<h2>ส่วนไหนทดสอบแล้ว และส่วนไหนยังขาดข้อมูล</h2><table class="scope"><thead><tr><th>Engine</th><th>ขอบเขตจริงของรายงาน</th></tr></thead><tbody>{scope}</tbody></table>
<h2>สมมติฐานและข้อจำกัด</h2><p>{limitations}</p><p>{quality}</p><p>Margin stress exit เป็นแบบจำลองเชิงอนุรักษนิยม ไม่ใช่ liquidation engine จริง งานนี้ไม่แก้เพดาน Growth 5 ล้านบาทหรือ executor ETF $100,000 และไม่ส่งคำสั่งเงินจริง</p><p>ข้อมูลจาก <a href="https://github.com/binance/binance-public-data">Binance public archives</a> และ <a href="https://finance.yahoo.com/quote/SPY/history/">Yahoo Finance</a> ตรึง source hashes ไว้ใน JSON</p>
<h2>ตรวจรายละเอียด</h2><p>{links}</p><footer>Generated {report['generated_at']} · Live orders: 0 · Historical component research; not a forecast</footer></main></html>'''
    (out/'index.html').write_text(body,encoding='utf-8')
    text=[f"# Dream Team: ผลวิจัยทุน {a['capital_thb']/1e6:g} ล้านบาท / ปี 2024",'',intro,'',
          '| กรณี | เงินปลายปี | กำไร/ขาดทุน | ผลตอบแทน | เฉลี่ย/เดือน | Max DD |','|---|---:|---:|---:|---:|---:|',
          *markdown,'','![กราฟผลจำลอง](equity.png)','','## ผลรายเดือน (บาท)','',
          '| เดือน | Yield + เงินสด | ETF Barbell |','|---|---:|---:|',*monthly_md,'',
          '## กลไกและต้นทุน','',yield_text,'',etf_text,'','## ขอบเขตและข้อจำกัด','',limitations,'',quality,'']
    text += [f"- **{r['engine']}**: {r['coverage']}" for r in report['component_scope']]
    text += ['','[HTML พร้อมกราฟ](index.html) · [วิธีทดลอง/รันซ้ำ](../../dream-team-backtest-protocol.md) · [JSON](report.json) · [Monthly CSV](monthly.csv) · [ETF ledger](trades-etf_barbell.csv) · [Yield ledger](trades-yield_core.csv) · [Funding ledger](funding.csv)','']
    (out/'README.md').write_text('\n'.join(text),encoding='utf-8')


def export(report,out):
    out.mkdir(parents=True,exist_ok=True)
    report['monthly_summary']={k:monthly_summary(v) for k,v in curves(report).items()}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    write_csv(out/'monthly.csv',[{'method':k,**row} for k,v in curves(report).items() for row in monthly(v)])
    write_csv(out/'equity.csv',[{'method':k,**{f:row[f] for f in ('date','equity_thb','drawdown_pct')}}
                               for k,v in curves(report).items() for row in v['daily']])
    for name,result in curves(report).items():write_csv(out/f'trades-{name}.csv',result['trades'])
    write_csv(out/'funding.csv',report['results']['yield_core']['funding'])
    chart(report,out);render(report,out)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/dream-team-2024')
    p.add_argument('--capital-thb',type=float,default=10_000_000)
    p.add_argument('--output',type=Path)
    args=p.parse_args();a=Assumptions(capital_thb=args.capital_thb)
    data,manifest=load_data(args.cache)
    results={'yield_core':yield_core(data,a),'etf_barbell':etf_barbell(data['etf'],a)}
    daily=[{'date':r['date'],'equity_thb':a.capital_thb,'drawdown_pct':0} for r in results['yield_core']['daily']]
    results['cash']={'metrics':metrics(a.capital_thb,a.capital_thb,daily,0,0,0,execution_legs=0),'daily':daily,'trades':[]}
    comparisons={'spy_buy_hold':etf_barbell(data['etf'],a,buy_hold_spy=True)}
    previous=ROOT/'docs/reports/day-trader-2024-10000000thb/report.json'
    if a.capital_thb==10_000_000 and previous.exists():
        old=json.loads(previous.read_text())
        assert old['assumptions']['capital_thb']==a.capital_thb and old['assumptions']['fee']==a.fee and old['assumptions']['slippage']==a.slippage
        comparisons['day_trader']=old['results']['walk_forward']
    paths=['quant_core/dream_backtest.py','scripts/run_dream_team_backtest.py','scripts/fetch_dream_team_history.py',
           'requirements/backtest.txt',
           'scripts/run_day_trader_backtest.py','executors/etf_barbell_engine.py','executors/yield_auto_guard_daemon.py',
           'strategies/AlphaRocketPyramiding.py','install.sh','docs/dream-team-backtest-protocol.md']
    report={'status':'completed-component-research-not-full-stack','generated_at':datetime.now(timezone.utc).isoformat(),
            'period':{'start':'2024-01-01','end':'2024-12-31'},
            'assumptions':{**a.__dict__,'etf_price_basis':'adjusted_total_return_units',
                           'funding_guard_observation':'settled_rate_not_historical_daemon_quote'},'dataset':manifest,
            'results':results,'comparisons':comparisons,'live_orders_submitted':0,'changes_runtime_accounts':False,
            'code_sha256':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in paths},
            'comparison_source_sha256':hashlib.sha256(previous.read_bytes()).hexdigest() if 'day_trader' in comparisons else None,
            'component_scope':[
                {'engine':'Yield TWAP / Guard','coverage':'จำลอง Spot + Short BTC, funding จริงตามรอบ, กฎ guard, หลักประกันและต้นทุน; ไม่ได้จำลอง TWAP/partial fills จริง'},
                {'engine':'ETF Barbell','coverage':'ใช้ฟังก์ชันวิเคราะห์จริง + สมมติฐานเรียกเดือนละครั้ง; ผลตอบแทนรวมเงินจ่าย ไม่ใช่เงินปันผลสด'},
                {'engine':'Alpha Rocket','coverage':'ยังไม่ได้ backtest เพราะขาด AI bias snapshots; ถือส่วน 15% เป็นเงินสดในกรณี Yield'},
                {'engine':'Cross-exchange','coverage':'ยังไม่ได้ backtest; ขาดข้อมูลหลาย exchange และกติกาเปิดรายการครบปี'},
                {'engine':'Hummingbot / DeFi','coverage':'ยังไม่ได้ backtest; ขาด order book, fills, pool state และ gas/MEV ย้อนหลัง'}]}
    out=args.output or ROOT/f'docs/reports/dream-team-2024-{a.capital_thb:.0f}thb'
    export(report,out)
    print(json.dumps({k:v['metrics'] for k,v in results.items()},indent=2));print('REPORT',out/'index.html')


if __name__=='__main__':main()
