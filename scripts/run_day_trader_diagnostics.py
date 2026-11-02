#!/usr/bin/env python3
"""Offline rule/cost ablations of the frozen 2024 THB 10m Day Trader study."""
import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime,timezone
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.day_backtest import (Assumptions,Config,ResearchRisk,grid,helpers,load_data,
                                      select_monthly,signals_for,simulate)
from quant_core.growth import POLICY
from scripts.run_day_trader_backtest import monthly,write_csv

LABELS={
    'baseline':('กติกาเดิม','Baseline'),
    'no_portfolio_gates':('ปิดกฎหยุด/ลดขนาดระดับพอร์ต','No portfolio gates'),
    'risk_1pct':('เสี่ยงต่อรายการ 1%','Risk per trade 1%'),
    'entries_6':('สูงสุด 6 entries/วัน','Max 6 entries/day'),
    'wider_stop':('ขยายระยะ stop 1.5 เท่า','Stop distance x1.5'),
    'later_flat':('ปิดก่อนตลาดปิด 1 นาที','Flat 1 min before close'),
    'always_select':('ไม่พัก CASH แม้ผลฝึกติดลบ','No CASH filter'),
    'lower_fee':('ลดเฉพาะ fee เป็น 0.02%','Fee 0.02% per leg'),
    'lower_slippage':('ลดเฉพาะ slippage เป็น 0.02%','Slippage 0.02% per leg'),
    'lower_both':('ลด fee และ slippage เป็น 0.02%','Both costs 0.02% per leg')}


def scenarios():
    a=Assumptions(capital_thb=10_000_000);r=ResearchRisk()
    return {
        'baseline':(a,r),
        'no_portfolio_gates':(a,replace(r,daily_loss_pct=None,soft_drawdown_pct=None,hard_drawdown_pct=None)),
        'risk_1pct':(a,replace(r,per_trade_pct=1)),
        'entries_6':(replace(a,max_entries=6),r),
        'wider_stop':(replace(a,stop_distance_multiplier=1.5),r),
        'later_flat':(replace(a,flat_buffer_seconds=60),r),
        'always_select':(a,r),
        'lower_fee':(replace(a,fee=.0002),r),
        'lower_slippage':(replace(a,slippage=.0002),r),
        'lower_both':(replace(a,fee=.0002,slippage=.0002),r)}


def row(group,name,method,result):
    m=result['metrics']
    return {'group':group,'case':name,'method':method,'label':LABELS[name][0],
            'net_pnl_thb':m['net_pnl_thb'],'return_pct':m['return_pct'],
            'max_drawdown_pct':m['max_drawdown_pct'],'trades':m['trades'],
            'fees_thb':m['fees_thb'],'slippage_thb':m['slippage_thb'],
            'hard_halt':m['hard_halt'],'soft_sized_trades':m['soft_sized_trades']}


def chart(report,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.ticker import FuncFormatter
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'text.color':'#22343e'})
    fig=plt.figure(figsize=(13,11),layout='constrained')
    gs=fig.add_gridspec(2,2,height_ratios=[1.5,1]);axes=[fig.add_subplot(gs[0,0]),fig.add_subplot(gs[0,1])]
    fig.suptitle('DAY TRADER  /  RULE & COST DIAGNOSTICS',x=.06,y=.985,ha='left',fontsize=19,fontweight='bold')
    fig.text(.06,.945,'THB 10,000,000  |  2024 historical data  |  Stops and data-integrity checks retained',fontsize=11)
    for ax,method,title in zip(axes,('walk_forward','default'),('Frozen monthly choices','Fixed default ORB')):
        cases=[(name,result[method]) for name,result in report['fixed_selection'].items() if method in result]
        vals=[r['metrics']['net_pnl_thb'] for _,r in cases]
        ax.barh([LABELS[n][1] for n,_ in cases],vals,color=['#168278' if v>=0 else '#a84c48' for v in vals])
        ax.invert_yaxis();ax.axvline(0,color='#7e929d',lw=.8);ax.grid(axis='x',alpha=.2)
        ax.set_title(title,loc='left',fontweight='bold');ax.set_xlabel('Annual net P&L (million THB)')
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e6:+.2f}'))
    ax=fig.add_subplot(gs[1,:])
    results={'baseline':report['fixed_selection']['baseline']['walk_forward'],**{k:v['result'] for k,v in report['reselected'].items()}}
    for name,r in results.items():
        ax.plot([datetime(2024,1,1)]+[datetime.fromisoformat(d['date']) for d in r['daily']],
                [10_000_000]+[d['equity_thb'] for d in r['daily']],label=LABELS[name][1],
                lw=2.4 if name=='baseline' else 1.8,ls='--' if name=='no_portfolio_gates' else '-')
    ax.set_title('Monthly selection recomputed using prior 3 months only',loc='left',fontweight='bold')
    ax.axhline(10_000_000,color='#7e929d',ls=':',lw=.8);ax.grid(axis='y',alpha=.2)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'{v/1e6:.2f}m'));ax.set_ylabel('Equity (THB)')
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2));ax.xaxis.set_major_formatter(mdates.DateFormatter('%b'))
    ax.legend(frameon=False,ncol=3,loc='best')
    fig.get_layout_engine().set(rect=(0,.03,1,.88))
    fig.text(.06,.012,'Exploratory sensitivity on a previously seen year. Lower costs are hypothetical. Live/Growth controls remain unchanged.',fontsize=10)
    fig.savefig(out/'diagnostics.png',dpi=160,facecolor='white');plt.close(fig)


def render(report,out):
    headers=['กรณี','กำไร/ขาดทุน (บาท)','ผลตอบแทน','Max DD','รายการ']
    def table(rows):
        return '<table><thead><tr>'+''.join(f'<th>{v}</th>' for v in headers)+'</tr></thead><tbody>'+''.join(
            '<tr>'+''.join(f'<td>{html.escape(v)}</td>' for v in [r['label'],f"{r['net_pnl_thb']:+,.2f}",f"{r['return_pct']:+.2f}%",f"{r['max_drawdown_pct']:.2f}%",str(r['trades'])])+'</tr>' for r in rows)+'</tbody></table>'
    summary=report['summary_rows']
    w=[r for r in summary if r['group']=='fixed' and r['method']=='walk_forward']
    d=[r for r in summary if r['group']=='fixed' and r['method']=='default']
    rese=[w[0]]+[r for r in summary if r['group']=='reselected']
    b=report['accounting_bridge'];m=report['fixed_selection']['baseline']['walk_forward']['metrics']
    intro=f"บัญชี Walk-forward เดิม: ขาดทุน {abs(m['net_pnl_thb']):,.2f} บาท, hard halt = {m['hard_halt']}, ลดขนาดเพราะ soft drawdown {m['soft_sized_trades']} รายการ, สัญญาณถูกปฏิเสธ {sum(m['rejected_signals'].values())} ครั้ง"
    if report['reselected']['no_portfolio_gates']['result']==report['fixed_selection']['baseline']['walk_forward']:
        intro+=' เมื่อปิดเกณฑ์หยุด/ลดขนาดระดับพอร์ตแล้วเลือกกลยุทธ์ใหม่ทุกเดือน ผลและรายการเทรดเหมือนเดิมทุกประการ จึงไม่พบว่าเกณฑ์กลุ่มนี้ทำให้ขาดทุนในกรณีที่ทดสอบ'
    bridge=f"สำหรับรายการเดิม/จำนวนหุ้นเดิม/เวลาเดิม P&L จากราคาอ้างอิงก่อนต้นทุน {b['reference_price_pnl_thb']:+,.2f} บาท − fee {b['fees_thb']:,.2f} − slippage รวมปัดราคาเสียเปรียบ {b['slippage_thb']:,.2f} = สุทธิ {b['net_pnl_thb']:+,.2f} บาท นี่คือการแยกบัญชี ไม่ใช่การรันกลยุทธ์ใหม่แบบไม่มีต้นทุน"
    caveat='ทุกกรณียังมี stop/target และไม่ผ่อนความครบถ้วนของข้อมูล ปิด portfolio gates หมายถึงปิด daily halt, soft drawdown ลดขนาด และ hard halt เท่านั้น ขยาย stop จะลดจำนวนหุ้นตามงบเสี่ยงเดิม ต้นทุน 0.02% เป็นสมมติฐาน sensitivity ยังไม่ใช่ fee/slippage ที่วัดจาก broker ของผู้ใช้'
    limits='ข้อมูล community ปี 2024 เดิมมีช่องว่าง 4,883 symbol-minutes และเป็น universe คงที่ 6 ตัว ใช้ FX คงที่ 35 บาท/USD ไม่รวมภาษี FX และค่าระบบ เป็น ORB Entry/Exit เท่านั้น การใช้ปีที่เห็นผลแล้ววิเคราะห์เพิ่มเติมเป็น exploratory ไม่ใช่ผลยืนยันบนข้อมูลใหม่ และไม่ได้เปลี่ยนกฎหรือทุนของบัญชี runtime'
    body=f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Day Trader — กฎเข้มเกินไปหรือไม่ / 2024</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f5;color:#22343e;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:44px 28px}}header{{border-top:5px solid #1765a0;padding-top:24px}}h1{{font-size:clamp(28px,5vw,42px);line-height:1.35}}h2{{font-size:23px;margin-top:36px}}.eyebrow{{font-size:12px;letter-spacing:.15em;color:#60757d}}.callout{{background:#e7eff4;padding:18px 22px;border-left:4px solid #1765a0}}.scroll{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;background:white;font-size:14px}}th,td{{padding:12px 14px;border-bottom:1px solid #d8e1e4;text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}thead{{background:#e7edef}}img{{width:100%;height:auto;display:block}}figure{{background:white;margin:28px 0;padding:12px}}a{{color:#1765a0}}footer,.notes{{font-size:14px;color:#536b76}}footer{{margin-top:36px;border-top:1px solid #ccd6db;padding-top:18px}}@media(max-width:600px){{main{{padding:24px 16px}}figure{{padding:0}}}}</style>
<main><header><div class="eyebrow">QUANT DREAM TEAM · DIAGNOSTICS · THB 10M · 2024</div><h1>กฎเข้มเกินไป<br>ทำให้ Day Trader ขาดทุนหรือไม่</h1><p>เปลี่ยนเงื่อนไขเพื่อแยกผลของความเสี่ยง วิธีออก และต้นทุน ใช้ราคาเดิมตลอดปี ไม่เลือกค่าที่ดีที่สุดแล้วอ้างเป็นกำไรในอนาคต</p></header>
<div class="callout">{intro}</div><h2>แยกกำไรจากราคาและต้นทุน</h2><p>{bridge}</p>
<figure><a href="diagnostics.png"><img src="diagnostics.png" alt="ผลเปลี่ยนกฎและต้นทุนของ Walk-forward และ Default พร้อมกราฟหลังเลือกกลยุทธ์ใหม่"></a><figcaption class="notes"><a href="diagnostics.png">เปิดกราฟขนาดเต็ม</a> · ตารางด้านล่างเลื่อนแนวนอนได้บนมือถือ</figcaption></figure>
<h2>1 · ตรึงกลยุทธ์รายเดือนเดิม แล้วเปลี่ยนกฎ</h2><div class="scroll">{table(w)}</div><p>{caveat}</p>
<h2>2 · เลือกกลยุทธ์ใหม่ภายใต้กฎ/ต้นทุนใหม่</h2><div class="scroll">{table(rese)}</div><p>ทุกเดือนเลือกจาก 126 แบบโดยใช้ข้อมูล 3 เดือนก่อนหน้าเท่านั้น กำไรช่วงฝึกไม่ถูกนับรวม บัญชีและ halt ต่อเนื่องตลอดปี ขั้นนี้รวมผลของกติกาต่อการเลือกด้วย ต่างจากตารางแรกที่ตรึงตัวเลือกไว้</p>
<h2>3 · กลยุทธ์ Default ที่กำหนดล่วงหน้า</h2><div class="scroll">{table(d)}</div><p>ใช้ตรวจว่ากฎช่วยหรือขัดขวางกลยุทธ์ที่เทรดถี่กว่า ค่า risk ต่อรายการที่เพิ่มขึ้นอาจเพิ่มทั้งกำไรและขาดทุน ต้องอ่าน Max DD และจำนวนรายการร่วมกัน</p>
<h2>ขอบเขตและข้อจำกัด</h2><p>{limits}</p><p>ข้อมูลเต็มใน <a href="report.json">JSON</a> · <a href="summary.csv">ตารางเปรียบเทียบ CSV</a> · <a href="monthly.csv">ผลรายเดือน</a> · <a href="../../day-trader-rule-diagnostics.md">กติกาและคำสั่งรันซ้ำ</a></p><footer>Generated {report['generated_at']} · Live orders: 0 · Research controls isolated from Growth policy</footer></main></html>'''
    (out/'index.html').write_text(body,encoding='utf-8')
    lines=['# Day Trader: กฎเข้มเกินไปทำให้ขาดทุนหรือไม่','','ทุน 10 ล้านบาท / ปี 2024 / วินิจฉัยย้อนหลัง','',intro,'',bridge,'']
    for title,rows in [('ตรึงตัวเลือก Walk-forward เดิม',w),('เลือกใหม่จาก 3 เดือนก่อนหน้า',rese),('Default ORB',d)]:
        lines+=['## '+title,'','| กรณี | กำไร/ขาดทุน (บาท) | ผลตอบแทน | Max DD | รายการ |','|---|---:|---:|---:|---:|']
        lines += [f"| {r['label']} | {r['net_pnl_thb']:+,.2f} | {r['return_pct']:+.2f}% | {r['max_drawdown_pct']:.2f}% | {r['trades']} |" for r in rows]
        lines+=['']
    lines+=['![Rule and cost diagnostics](diagnostics.png)','',caveat,'',limits,'',
            '[HTML](index.html) · [วิธีทดลอง](../../day-trader-rule-diagnostics.md) · [JSON](report.json) · [Summary CSV](summary.csv) · [Monthly CSV](monthly.csv)','']
    (out/'README.md').write_text('\n'.join(lines),encoding='utf-8')


def export(report,out):
    out.mkdir(parents=True,exist_ok=True)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    write_csv(out/'summary.csv',report['summary_rows'])
    months=[]
    for group,cases in (('fixed',report['fixed_selection']),('reselected',{k:{'walk_forward':v['result']} for k,v in report['reselected'].items()})):
        for name,results in cases.items():
            for method,result in results.items():
                write_csv(out/f'trades-{group}-{name}-{method}.csv',result['trades'])
                months.extend({'group':group,'case':name,'method':method,**m} for m in monthly(result))
    write_csv(out/'monthly.csv',months);chart(report,out);render(report,out)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/day-trader-2024')
    p.add_argument('--output',type=Path,default=ROOT/'docs/reports/day-trader-rule-diagnostics')
    args=p.parse_args();policy_before=dict(POLICY)
    baseline_path=ROOT/'docs/reports/day-trader-2024-10000000thb/report.json'
    base=json.loads(baseline_path.read_text());configs={c.name:c for c in grid()}
    signal_days,sessions,meta=load_data(args.cache);days,_,_=load_data(args.cache,interval=1)
    for key in ('bars_sha256','minute_bars_sha256'):assert meta[key]==base['dataset'][key]
    entry,exit_=helpers(sessions);signals=signals_for(signal_days,sessions,entry)
    year={d:v for d,v in days.items() if d.startswith('2024-')}
    chosen={s['month']:configs.get(s['selected']) for s in base['selection']}
    forced={s['month']:configs[s['best_training_strategy']] for s in base['selection']}
    fixed={};definitions=scenarios();summary=[]
    for name,(a,risk) in definitions.items():
        fixed[name]={}
        selections={'walk_forward':forced if name=='always_select' else chosen}
        if name!='always_select':selections['default']={m:Config() for m in chosen}
        for method,selection in selections.items():
            result=simulate(year,sessions,signals,exit_,selection,a,bar_seconds=60,risk_controls=risk)
            fixed[name][method]=result;summary.append(row('fixed',name,method,result))
            if name=='baseline':
                assert result['metrics']==base['results'][method]['metrics'],'Baseline metrics changed'
                assert result['trades']==base['results'][method]['trades'],'Baseline ledger changed'
            print(json.dumps(summary[-1],ensure_ascii=False),flush=True)
    rese={}
    for name in ('no_portfolio_gates','lower_both'):
        a,risk=definitions[name]
        choices,log=select_monthly(days,sessions,signals,exit_,a,
                                  progress=lambda s:print(name+' '+s,flush=True),risk_controls=risk)
        result=simulate(year,sessions,signals,exit_,choices,a,bar_seconds=60,risk_controls=risk)
        rese[name]={'selection':log,'result':result};summary.append(row('reselected',name,'walk_forward',result))
        print(json.dumps(summary[-1],ensure_ascii=False),flush=True)
    assert POLICY==policy_before,'Shared Growth policy changed'
    m=fixed['baseline']['walk_forward']['metrics']
    bridge={k:m[k] for k in ('net_pnl_thb','fees_thb','slippage_thb')}
    bridge['reference_price_pnl_thb']=round(m['net_pnl_thb']+m['fees_thb']+m['slippage_thb'],2)
    paths=['quant_core/day_backtest.py','scripts/run_day_trader_diagnostics.py','scripts/run_day_trader_backtest.py',
           'docs/day-trader-rule-diagnostics.md','quant_core/growth.py','vendor/day-trader.lock.json']
    report={'status':'completed-exploratory-diagnostics','generated_at':datetime.now(timezone.utc).isoformat(),
            'capital_thb':10000000,'period':base['period'],'fixed_selection':fixed,'reselected':rese,'summary_rows':summary,
            'scenario_assumptions':{k:{'execution':a.__dict__,'research_risk':r.__dict__} for k,(a,r) in definitions.items()},
            'baseline_selection':base['selection'],'baseline_ledger_reproduced':True,
            'baseline_exit_reasons':dict(Counter(t['reason'] for t in fixed['baseline']['walk_forward']['trades'])),
            'accounting_bridge':bridge,'live_orders_submitted':0,'shared_growth_policy_unchanged':True,
            'baseline_report_sha256':hashlib.sha256(baseline_path.read_bytes()).hexdigest(),
            'dataset':{k:base['dataset'][k] for k in ('dataset','revision','bars_sha256','minute_bars_sha256')},
            'data_quality_status':base['status'],'code_sha256':{f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in paths}}
    export(report,args.output)
    print('REPORT',args.output/'index.html',flush=True)


if __name__=='__main__':main()
