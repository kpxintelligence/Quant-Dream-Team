#!/usr/bin/env python3
"""Rerun allocated 2024 components, aggregate one capital and model withdrawals."""
import argparse
from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core import dream_backtest as dream
from quant_core import day_backtest as day_trade
from quant_core.income_backtest import Assumptions,Component,simulate
from scripts.run_day_trader_backtest import write_csv

LABELS={
    'reserve12_mix':('หลัก: ETF + Yield / สำรอง 12 เดือน','ETF + Yield / 12m reserve'),
    'reserve12_with_day':('ETF + Yield + Day / สำรอง 12 เดือน','Add Day Trader / 12m reserve'),
    'reserve12_etf':('ETF / สำรอง 12 เดือน','ETF / 12m reserve'),
    'reserve12_spy':('SPY benchmark / สำรอง 12 เดือน','SPY benchmark / 12m reserve'),
    'reserve6_mix':('ETF + Yield / สำรอง 6 เดือน','ETF + Yield / 6m reserve'),
    'cash_only':('เงินสดทั้งหมด','Cash only'),
    'mix_no_withdrawal':('กรณีควบคุม: พอร์ตหลักไม่ถอน','Same main mix / no withdrawal')}


def definitions():
    return {
        'reserve12_mix':{'reserve':3_060_000,'etf_barbell':3_940_000,'yield_core':3_000_000},
        'reserve12_with_day':{'reserve':3_060_000,'etf_barbell':3_440_000,'yield_core':3_000_000,'day_trader':500_000},
        'reserve12_etf':{'reserve':3_060_000,'etf_barbell':6_940_000},
        'reserve12_spy':{'reserve':3_060_000,'spy_buy_hold':6_940_000},
        'reserve6_mix':{'reserve':1_530_000,'etf_barbell':5_470_000,'yield_core':3_000_000},
        'cash_only':{'reserve':10_000_000},
        'mix_no_withdrawal':{'reserve':3_060_000,'etf_barbell':3_940_000,'yield_core':3_000_000}}


def summary(report):
    return [{'scenario':name,'label':LABELS[name][0],**v['result']['metrics']} for name,v in report['scenarios'].items()]


def chart(report,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.ticker import FuncFormatter
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'text.color':'#22343e','axes.edgecolor':'#b8c6cb'})
    fig=plt.figure(figsize=(13,10),layout='constrained');grid=fig.add_gridspec(2,2,height_ratios=[1.25,1])
    top=fig.add_subplot(grid[0,:]);reserve_ax=fig.add_subplot(grid[1,0]);monthly_ax=fig.add_subplot(grid[1,1])
    fig.suptitle('THB 250,000 / MONTH  —  WITHDRAWAL RESEARCH',x=.06,y=.985,ha='left',fontsize=19,fontweight='bold')
    fig.text(.06,.945,'One THB 10,000,000 capital per scenario  |  2024 data  |  Modeled trading costs + THB 5,000 monthly expenses',fontsize=10)
    colors={'reserve12_mix':'#1765a0','reserve12_with_day':'#a16a37','reserve12_etf':'#168278',
            'reserve12_spy':'#79659a','reserve6_mix':'#b34e49','cash_only':'#7f8c92','mix_no_withdrawal':'#345b65'}
    for name,case in report['scenarios'].items():
        r=case['result'];dates=[datetime(2024,1,1)]+[datetime.fromisoformat(v['date']) for v in r['daily']]
        vals=[10_000_000]+[v['equity_thb'] for v in r['daily']]
        top.plot(dates,vals,label=LABELS[name][1],color=colors[name],
                 ls='--' if name in ('mix_no_withdrawal','reserve12_spy') else '-',lw=2 if name=='reserve12_mix' else 1.4)
        if name in ('reserve12_mix','reserve6_mix'):
            reserve_ax.plot(dates,[case['allocation_thb']['reserve']]+[v['reserve_thb'] for v in r['daily']],
                            label='12-month reserve' if name=='reserve12_mix' else '6-month reserve',color=colors[name],lw=2)
    top.axhline(10_000_000,color='#80949e',lw=.7,ls=':');top.set_title('Capital remaining after withdrawals and expenses',loc='left',fontweight='bold')
    top.set_ylabel('THB million');top.legend(frameon=False,ncol=2,loc='best',fontsize=9)
    reserve_ax.set_title('Central reserve available for payments',loc='left',fontweight='bold');reserve_ax.set_ylabel('THB million')
    reserve_ax.legend(frameon=False,loc='best',fontsize=9)
    for ax in (top,reserve_ax):
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2));ax.xaxis.set_major_formatter(mdates.DateFormatter('%b'))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e6:.2f}'));ax.grid(axis='y',alpha=.2)
        ax.set_xlim(datetime(2024,1,1),datetime(2024,12,31))
    rows=report['scenarios']['reserve12_mix']['result']['monthly'];x=list(range(1,13))
    monthly_ax.bar([i-.18 for i in x],[r['investment_pnl_thb'] for r in rows],width=.36,color='#1765a0',label='Investment P&L after costs')
    monthly_ax.bar([i+.18 for i in x],[r['withdrawal_paid_thb'] for r in rows],width=.36,color='#a9b8bf',label='Cash paid out')
    monthly_ax.axhline(0,color='#7e929d',lw=.8);monthly_ax.set_xticks(x);monthly_ax.set_xlabel('Month in 2024')
    monthly_ax.set_title('Main scenario: profit versus cash paid',loc='left',fontweight='bold');monthly_ax.set_ylabel('THB thousand')
    monthly_ax.yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1000:,.0f}'));monthly_ax.grid(axis='y',alpha=.2)
    monthly_ax.legend(frameon=False,fontsize=9,loc='best')
    fig.get_layout_engine().set(rect=(0,.04,1,.89))
    fig.text(.06,.012,'Reserve-funded payments are not all profit. No tax / changing FX. Unmodeled engines excluded. Historical research, not future income.',fontsize=9)
    fig.savefig(out/'withdrawals.png',dpi=160,facecolor='white');plt.close(fig)


def render(report,out):
    def table(headers,rows):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+html.escape(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
    def md(headers,rows):
        return ['| '+' | '.join(headers)+' |','|'+'|'.join('---' for _ in headers)+'|',*['| '+' | '.join(str(v) for v in row)+' |' for row in rows]]
    def money(v):return f'{v:,.2f}'
    cases=report['scenarios'];main=cases['reserve12_mix']['result'];m=main['metrics']
    headers=['กรณี','เงินคงเหลือหลังถอน','กำไร/ขาดทุนหลังต้นทุน','ถอนจ่ายแล้ว','จ่ายครบ/12 เดือน','เดือนแรกที่จ่ายไม่ครบ']
    rows=[]
    for r in summary(report):
        rows.append([r['label'],money(r['final_thb']),f"{r['net_pnl_thb']:+,.2f}",money(r['withdrawal_paid_thb']),
                     str(r['full_payment_months']) if r['withdrawal_requested_thb'] else 'ไม่ขอถอน',r['first_shortfall_month'] or '—'])
    ah=['กรณี','สำรอง','ETF','Yield (รวมเงินสดภายใน)','Day Trader','SPY']
    ar=[[LABELS[k][0]]+[f"{v['allocation_thb'].get(n,0):,.0f}" for n in ('reserve','etf_barbell','yield_core','day_trader','spy_buy_hold')]
        for k,v in cases.items() if k!='mix_no_withdrawal']
    mh=['เดือน','กำไร/ขาดทุน','ค่าเดินระบบที่รวมแล้ว','ถอนจ่าย','เงินคงเหลือรวม','สำรองคงเหลือ']
    mr=[[v['month'],f"{v['investment_pnl_thb']:+,.2f}",money(v['operating_expense_thb']),money(v['withdrawal_paid_thb']),money(v['end_equity_thb']),money(v['reserve_end_thb'])] for v in main['monthly']]
    low=cases['reserve6_mix']['result'];lh=['เดือน','ถอนจ่าย','ส่วนขาด','สำรอง','ค่าใช้จ่ายค้างจ่าย']
    lr=[[v['month'],money(v['withdrawal_paid_thb']),money(v['withdrawal_shortfall_thb']),money(v['reserve_end_thb']),money(v['expense_payable_thb'])] for v in low['monthly']]
    intro=f"กรณีหลักถอนจ่ายครบ {m['full_payment_months']}/12 เดือน รวม {money(m['withdrawal_paid_thb'])} บาท แต่กำไรหลังต้นทุนสมมติรวม {money(m['net_pnl_thb'])} บาท เงินคงเหลือหลังถอน {money(m['final_thb'])} บาท เงินต้นลดสุทธิ {money(m['principal_decline_thb'])} บาท จ่ายครบจากเงินสำรองไม่ได้หมายความว่ากลยุทธ์หาเงินมาทดแทนการถอนได้ครบ"
    funding=f"กรณีหลักใช้เงินสำรอง 3.06 ล้านบาท, ETF 3.94 ล้านบาท และ Yield 3 ล้านบาท รวม 10 ล้านบาทเพียงก้อนเดียว เงินสำรองรวมค่าเดินระบบสมมติ 5,000 บาท/เดือน โอนเฉพาะกำไรจากบัญชีที่ปิดถาวรแล้วหลังหน่วง 3 วันปฏิทิน ไม่ขายเงินต้นเพื่อบังคับจ่ายครบ"
    bridge=f"บัญชีตรวจสอบ: ทุนเริ่ม 10,000,000 + กำไรหลังต้นทุน {money(m['net_pnl_thb'])} − ถอน {money(m['withdrawal_paid_thb'])} = เงินคงเหลือ {money(m['final_thb'])} บาท กำไรครอบคลุมเป้าถอนทั้งปี {m['profit_coverage_of_requested_pct']:.2f}% (รวมมูลค่าบัญชีลงทุน จึงไม่เท่ากับเงินสดพร้อมจ่ายทุกเดือน)"
    cash=f"สิ้นปีเงินสำรองพร้อมใช้ {money(m['reserve_final_thb'])} บาท รองรับเงินจ่ายและค่าเดินระบบอีก {m['reserve_months_without_new_income']:.2f} เดือนหากไม่มีรายรับใหม่ อีก {money(m['pending_profit_transfers_thb'])} บาทเป็นกำไรจากการปิดบัญชีลงทุนสิ้นปีที่พ้นช่วงหน่วงหลังปีทดสอบ จึงไม่ใช้จ่ายย้อนหลัง; เงินต้นที่อยู่ในบัญชีลงทุนยังนับในเงินคงเหลือรวม"
    risk=f"NAV ของกรณีหลักให้ผลตอบแทนที่ปรับการถอนแล้ว {m['cashflow_adjusted_return_pct']:+.2f}% และ drawdown สิ้นวัน {m['max_eod_drawdown_pct']:.2f}% การลดลงของยอดเงินหลังถอนจึงไม่ใช่ drawdown จากการลงทุนทั้งหมด รายงานนี้รวมมูลค่าและเงินไหลออก ยังไม่ใช่การรัน portfolio-wide Risk Governor ที่ควบคุมทุก order ร่วมกัน"
    limitations='ปี 2024 เคยเห็นผลแล้ว การจัดสรรนี้เป็นโจทย์วิจัย ไม่ใช่พอร์ตที่ผ่านการยืนยันหรือการหา allocation ที่ดีที่สุด รัน ETF/Yield/Day ใหม่ที่ทุนจริงของแต่ละบัญชี ไม่คูณเปอร์เซ็นต์จากทุนเต็ม 10 ล้านบาท ETF เป็น adjusted total-return units และมี TQQQ ที่มี leverage ภายใน, Yield ใช้ funding ที่ชำระแล้วและ mark รายชั่วโมง, Day ใช้ ORB subset บนข้อมูล community ที่มีช่องว่าง Fee และ slippage อย่างละ 0.10% ต่อขาเป็นสมมติฐาน FX คงที่ 35 บาท/USD และ USDT=USD ไม่รวมภาษี FX/depeg ค่าโอน/แปลงเงิน failure/ADL/MEV หรือ liquidity จริง ผลนี้ไม่ใช่รายได้หลังภาษีที่รับรองว่าถอนได้จริง และใช้ยืนยันระยะเกษียณไม่ได้'
    scope_rows=[[s['engine'],s['status'],s['basis']] for s in report['component_scope']]
    links='<a href="report.json">JSON / metadata</a> · <a href="summary.csv">ผลเปรียบเทียบ</a> · <a href="monthly.csv">รายเดือนทุกกรณี</a> · <a href="treasury.csv">บัญชีเงินสด</a> · <a href="../../income-withdrawal-protocol.md">กติกาและคำสั่งรันซ้ำ</a>'
    body=f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ทุน 10 ล้านบาท / ถอนเดือนละ 250,000 บาท</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f5;color:#22343e;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:44px 28px}}header{{border-top:5px solid #1765a0;padding-top:24px}}h1{{font-size:clamp(28px,5vw,42px);line-height:1.35}}h2{{font-size:23px;margin-top:36px}}.eyebrow{{font-size:12px;letter-spacing:.15em;color:#60757d}}.callout{{background:#e7eff4;padding:18px 22px;border-left:4px solid #1765a0}}.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;background:white;font-size:14px}}th,td{{padding:12px 14px;border-bottom:1px solid #d8e1e4;text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}thead{{background:#e7edef}}.scope td{{white-space:normal;text-align:left}}img{{width:100%;height:auto;display:block}}figure{{background:white;margin:28px 0;padding:12px}}a{{color:#1765a0}}footer,.notes{{font-size:14px;color:#536b76}}footer{{margin-top:36px;border-top:1px solid #ccd6db;padding-top:18px}}@media(max-width:600px){{main{{padding:24px 16px}}figure{{padding:0}}}}</style>
<main><header><div class="eyebrow">QUANT DREAM TEAM · WITHDRAWAL RESEARCH · 2024</div><h1>ทุน 10 ล้านบาท<br>ถอนใช้เดือนละ 250,000 บาท</h1><p>แยกกำไรที่สร้างได้ เงินสำรองที่ใช้จ่าย และเงินต้นที่เหลือหลังถอน ทดสอบ 1 ม.ค.–31 ธ.ค. 2024 ด้วยบัญชีรวมหนึ่งก้อนต่อกรณี</p></header>
<div class="callout">{intro}</div><p>{funding}</p>
<figure><a href="withdrawals.png"><img src="withdrawals.png" alt="เงินคงเหลือหลังถอน เงินสำรอง 6 และ 12 เดือน และกำไรเทียบกับเงินที่ถอน"></a><figcaption class="notes"><a href="withdrawals.png">เปิดกราฟขนาดเต็ม</a> · ตารางด้านล่างเลื่อนแนวนอนได้บนมือถือ</figcaption></figure>
<h2>เงินต้นเหลือเท่าไร หลังจ่ายเงินใช้ชีวิต</h2>{table(headers,rows)}<p class="notes">ตัวเลขทุกคอลัมน์เป็นบาท กำไรหักค่าเทรดและค่าเดินระบบสมมติแล้ว แต่ยังไม่หักภาษี ค่าเดินระบบที่ค้างจ่ายนับเป็นหนี้ลด equity ส่วนเงินถอนที่ขาดไม่สร้างหนี้ให้พอร์ต และไม่มีการตามจ่ายย้อนหลังอัตโนมัติ</p>
<h2>ทุนก้อนเดียวแบ่งอย่างไร</h2>{table(ah,ar)}<p>Yield รวมเงินสด 15% ภายใน engine อยู่แล้ว ไม่เพิ่มหรือบวกซ้ำกับเงินสำรองส่วนกลาง กรณีไม่ถอนใช้การจัดสรรเดียวกับกรณีหลักและยังหักค่าเดินระบบเหมือนกัน</p>
<h2>กรณีหลัก: เงินเข้าออกทั้ง 12 เดือน</h2>{table(mh,mr)}<p>{bridge}</p><p>{cash}</p>
<h2>เมื่อกันเงินสำรองเพียง 6 เดือน</h2>{table(lh,lr)}<p>บัญชีลงทุนอาจยังมีมูลค่าหรือกำไร แต่ยังไม่ใช่เงินสำรองที่โอนได้ตามนโยบายนี้ จึงอาจจ่ายไม่ครบโดยไม่ต้องมีการล้มละลายทั้งพอร์ต</p>
<h2>ความเสี่ยงและขอบเขต Agent</h2><p>{risk}</p><div class="scope">{table(['Engine','สถานะในการทดลอง','หลักฐาน/ข้อจำกัด'],scope_rows)}</div>
<h2>ข้อจำกัดที่ต้องอ่านก่อนใช้ตัวเลข</h2><p>{limitations}</p><p>ทั้งหมดเป็น offline research ไม่มีคำสั่งเงินจริง ไม่แก้ Growth policy หรือเพดานบัญชี 5 ล้านบาท สมมติฐานการเคลื่อนย้ายเงินไม่ใช่การรับรองการโอนธนาคารจริง</p><p>{links}</p><footer>Generated {report['generated_at']} · Live orders: 0 · Source/data fingerprints in report.json</footer></main></html>'''
    (out/'index.html').write_text(body,encoding='utf-8')
    lines=['# ทุน 10 ล้านบาท / ถอนเดือนละ 250,000 บาท','',intro,'',funding,'',
           '![กราฟเงินคงเหลือและเงินจ่าย](withdrawals.png)','','## ผลเปรียบเทียบ (บาท)','',*md(headers,rows),'',
           '## การจัดสรรทุน (บาท)','',*md(ah,ar),'','## กรณีหลักรายเดือน','',*md(mh,mr),'',bridge,'',cash,'',
           '## เงินสำรอง 6 เดือน','',*md(lh,lr),'','## ขอบเขต','',risk,'',*md(['Engine','สถานะ','หลักฐาน/ข้อจำกัด'],scope_rows),'',limitations,'',
           '[HTML](index.html) · [วิธีทดลอง](../../income-withdrawal-protocol.md) · [JSON](report.json) · [Summary CSV](summary.csv) · [Monthly CSV](monthly.csv) · [Treasury CSV](treasury.csv)','']
    (out/'README.md').write_text('\n'.join(lines),encoding='utf-8')


def export(report,out):
    out.mkdir(parents=True,exist_ok=True)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    write_csv(out/'summary.csv',summary(report))
    write_csv(out/'monthly.csv',[{'scenario':k,**v} for k,c in report['scenarios'].items() for v in c['result']['monthly']])
    write_csv(out/'treasury.csv',[{'scenario':k,**v} for k,c in report['scenarios'].items() for v in c['result']['cash_ledger']])
    write_csv(out/'equity.csv',[{'scenario':k,**{f:v[f] for f in ('date','equity_thb','reserve_thb','expense_payable_thb','withdrawn_to_date_thb','investment_pnl_to_date_thb','unit_nav','units','drawdown_pct')}} for k,c in report['scenarios'].items() for v in c['result']['daily']])
    for key,c in report['components'].items():
        write_csv(out/f'trades-{key}.csv',c['result']['trades'])
        if 'funding' in c['result']:write_csv(out/f'funding-{key}.csv',c['result']['funding'])
    chart(report,out);render(report,out)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dream-cache',type=Path,default=Path.home()/'.vibe-trading/research/dream-team-2024')
    p.add_argument('--day-cache',type=Path,default=Path.home()/'.vibe-trading/research/day-trader-2024')
    p.add_argument('--output',type=Path,default=ROOT/'docs/reports/income-withdrawal-2024')
    args=p.parse_args();a=Assumptions();data,manifest=dream.load_data(args.dream_cache)
    components={};objects={};scenarios={};day_inputs=None;day_meta=None
    calendar=tuple((date(2024,1,1)+timedelta(days=i)).isoformat() for i in range(366))
    growth_before=(ROOT/'quant_core/growth.py').read_bytes()
    for name,allocation in definitions().items():
        chosen=[]
        for engine,capital in allocation.items():
            if engine=='reserve':continue
            key=f'{engine}-{capital}'
            if key not in components:
                assumptions=dream.Assumptions(capital_thb=capital)
                if engine=='yield_core':
                    result=dream.yield_core(data,assumptions);expected=calendar;closed=result['metrics']['exit_time'][:10]
                elif engine in ('etf_barbell','spy_buy_hold'):
                    result=dream.etf_barbell(data['etf'],assumptions,buy_hold_spy=engine=='spy_buy_hold')
                    expected=tuple(manifest['test_dates']);closed='2024-12-31'
                elif engine=='day_trader':
                    if day_inputs is None:
                        signal_days,sessions,day_meta=day_trade.load_data(args.day_cache)
                        minute_days,_,_=day_trade.load_data(args.day_cache,interval=1)
                        entry,exit_=day_trade.helpers(sessions)
                        signals=day_trade.signals_for(signal_days,sessions,entry)
                        day_inputs=(minute_days,sessions,signals,exit_)
                    minute_days,sessions,signals,exit_=day_inputs
                    assumptions=day_trade.Assumptions(capital_thb=capital)
                    choices,selection=day_trade.select_monthly(*day_inputs,assumptions,progress=lambda s:print(s,flush=True))
                    year={d:v for d,v in minute_days.items() if d.startswith('2024-')}
                    result=day_trade.simulate(year,sessions,signals,exit_,choices,assumptions,bar_seconds=60)
                    result['selection']=selection;expected=tuple(sorted(year));closed='2024-12-31'
                else:raise ValueError('Unsupported component')
                assert result['metrics']['initial_thb']==capital
                assert expected==tuple(v['date'] for v in result['daily'])
                components[key]={'engine':engine,'capital_thb':capital,'assumptions':assumptions.__dict__,
                                 'expected_dates':expected,'closed_on':closed,'result':result}
                objects[key]=Component(engine,capital,result['daily'],expected,closed)
                print('COMPONENT',key,json.dumps(result['metrics'],ensure_ascii=False),flush=True)
            chosen.append(key)
        config=replace(a,monthly_withdrawal_thb=0) if name=='mix_no_withdrawal' else a
        result=simulate([objects[k] for k in chosen],allocation['reserve'],config)
        scenarios[name]={'allocation_thb':allocation,'component_ids':chosen,'assumptions':config.__dict__,'result':result}
        print('SCENARIO',name,json.dumps(result['metrics'],ensure_ascii=False),flush=True)
    assert (ROOT/'quant_core/growth.py').read_bytes()==growth_before
    paths=['quant_core/income_backtest.py','scripts/run_income_withdrawal.py','docs/income-withdrawal-protocol.md',
           'quant_core/dream_backtest.py','quant_core/day_backtest.py','quant_core/growth.py','executors/etf_barbell_engine.py',
           'executors/yield_auto_guard_daemon.py','requirements/backtest.txt','vendor/day-trader.lock.json']
    report={'status':'completed-exploratory-withdrawal-research','generated_at':datetime.now(timezone.utc).isoformat(),
            'period':{'start':a.start,'end':a.end},'assumptions':a.__dict__,'components':components,'scenarios':scenarios,
            'datasets':{'dream':manifest,'day':{k:day_meta[k] for k in ('dataset','revision','bars_sha256','minute_bars_sha256')}},
            'code_sha256':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in paths},
            'live_orders_submitted':0,'changes_runtime_accounts':False,'growth_policy_unchanged':True,
            'tax_modeled':False,'cashflow_clock':'UTC data dates; month-end after valuation',
            'component_scope':[
                {'engine':'ETF Barbell','status':'รันใหม่ตามทุนที่แบ่ง','basis':'ฟังก์ชันเลือกจริง; rebalance รายเดือน; adjusted total-return units; ไม่จำลอง broker settlement จริง'},
                {'engine':'Yield','status':'รันใหม่ตามทุนที่แบ่ง','basis':'Spot + Short BTC, funding ที่ชำระแล้วและ guard; margin/TWAP execution เป็นแบบจำลอง'},
                {'engine':'Day Trader 11 skills','status':'ORB subset เท่านั้น / ทุน 500,000 บาท','basis':'Entry/Exit + เลือกจากอดีต 3 เดือนใหม่ทุกเดือน; ไม่ใช่ผลทั้ง 11 skills'},
                {'engine':'Alpha Rocket','status':'ยังประเมินรายได้ไม่ได้','basis':'ขาด historical AI bias snapshots ไม่แต่งผลตอบแทนและไม่จัดสรรทุนในรายงานนี้'},
                {'engine':'Cross-exchange funding','status':'ยังประเมินรายได้ไม่ได้','basis':'ขาดประวัติหลายกระดานและกติกาเปิดรายการครบปี'},
                {'engine':'Hummingbot CEX','status':'ยังประเมินรายได้ไม่ได้','basis':'ขาด order-book/queue/partial-fill snapshots สำหรับ replay ครบปี'},
                {'engine':'DeFi / Gateway','status':'ยังประเมินรายได้ไม่ได้','basis':'ขาด pool state, gas, MEV และ LP automation ที่ผ่าน end-to-end'},
                {'engine':'Vibe-Trading / OpenSpace','status':'เครื่องมือวิจัย','basis':'ไม่ได้เป็นบัญชีสร้างรายได้แยกอีกก้อน'}]}
    export(report,args.output)
    print('REPORT',args.output/'index.html',flush=True)


if __name__=='__main__':main()
