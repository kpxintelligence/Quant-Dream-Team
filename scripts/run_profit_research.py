#!/usr/bin/env python3
"""Develop on 2022–24, freeze selection, then evaluate 2025 without reselection."""
import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quant_core.profit_research import Assumptions, candidates, load_data, prepare, select, simulate

FILES = ('quant_core/profit_research.py', 'scripts/fetch_profit_history.py',
         'scripts/run_profit_research.py', 'docs/monthly-profit-research-protocol.md')


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def fingerprints():
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in FILES}


def develop(data, manifest, dest, assumptions):
    # Exclude every holdout row before any parameter is compared, not just the P&L.
    cutoff = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
    training_data = {s: {k: [r for r in rows if r['t'] < cutoff] for k, rows in source.items()}
                     for s, source in data.items()}
    trials = []
    feature_cache = {}
    for n, c in enumerate(candidates(), 1):
        key = (c.family, c.fast, c.slow, c.short)
        if key not in feature_cache:
            feature_cache[key] = prepare(training_data, c)
        results = {str(y): simulate(training_data, c, y, assumptions, feature_cache[key]) for y in (2022, 2023, 2024)}
        trials.append({'id': c.id, 'candidate': asdict(c),
                       'years': {y: r['metrics'] for y, r in results.items()},
                       'monthly': {y: r['monthly'] for y, r in results.items()}})
        print(f'Development {n}/36: {c.id}', flush=True)
    selection = select(trials)
    selection.update(frozen_at=datetime.now(timezone.utc).isoformat(), data_sha256=manifest['data_sha256'],
                     code_sha256=fingerprints(), assumptions=asdict(assumptions), training=trials)
    write_json(dest / 'selection.json', selection)
    return selection


def render(report, dest):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    cases = report['holdout']
    primary = cases['selected']['result']
    metric = primary['metrics']
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10})
    fig, axes = plt.subplots(2, 1, figsize=(12, 9), gridspec_kw={'height_ratios': [1.1, 1]}, constrained_layout=True)
    colors = {'selected': '#125d79', 'selected_cost_stress': '#8b9da6', 'diagnostic': '#bd784b',
              'diagnostic_cost_stress': '#d5b6a2', 'btc_benchmark': '#878d43', 'cash': '#969696'}
    for name, case in cases.items():
        if name.endswith('cost_stress'):
            continue
        daily = case['result']['daily']
        axes[0].plot([datetime.fromisoformat(d['date']) for d in daily], [d['equity_thb'] for d in daily],
                     label=case['chart_label'], color=colors[name], linewidth=1.8)
    axes[0].axhline(13_000_000, color='#394349', linestyle='--', label='THB 3m annual-profit target')
    axes[0].set_title('2025 holdout | THB 10m starting capital | no withdrawals', loc='left', fontweight='bold')
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v/1e6:.1f}m'))
    axes[0].set_ylabel('Equity (THB)')
    axes[0].legend(loc='upper left', ncol=2, fontsize=8)
    monthly = primary['monthly']
    axes[1].bar([m['month'][5:] for m in monthly], [m['net_pnl_thb'] for m in monthly],
                color=['#125d79' if m['net_pnl_thb'] >= 0 else '#b75c4f' for m in monthly])
    axes[1].axhline(250_000, color='#394349', linestyle='--', label='THB 250,000 each month')
    axes[1].axhline(0, color='#abb4b8', linewidth=.7)
    axes[1].set_title('Selected candidate: monthly net P&L, including unrealized changes', loc='left')
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v/1000:,.0f}k'))
    axes[1].set_ylabel('P&L (THB)')
    axes[1].set_xlabel('Month (UTC)')
    axes[1].legend(loc='upper right', fontsize=8)
    for ax in axes:
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=.15)
    fig.savefig(dest / 'profit-research.png', dpi=160)
    plt.close(fig)

    esc = html.escape
    fmt = lambda x: f'{x:,.2f}'
    rows = ''
    md_rows = []
    for name, case in cases.items():
        m = case['result']['metrics']
        cells = [case['label'], fmt(m['net_pnl_thb']), fmt(m['average_monthly_thb']), f"{m['months_target_hit']}/12",
                 f"{m['max_close_drawdown_pct']:.2f}%", f"{m['max_adverse_drawdown_pct']:.2f}% / {m['max_adverse_drawdown_thb']:,.0f}",
                 'ผ่าน' if m['risk_pass'] else 'ไม่ผ่าน', 'ผ่าน' if m['strict_target_pass'] else 'ไม่ผ่าน']
        rows += '<tr>' + ''.join(f'<td>{esc(c)}</td>' for c in cells) + '</tr>'
        md_rows.append('| ' + ' | '.join(cells) + ' |')
    monthly_rows = ''
    for m in primary['monthly']:
        monthly_rows += '<tr>' + ''.join(f'<td>{esc(c)}</td>' for c in [m['month'], fmt(m['net_pnl_thb']),
                       fmt(m['realized_net_thb']), fmt(m['unrealized_change_thb']), 'ถึง' if m['target_hit'] else 'ไม่ถึง']) + '</tr>'
    tr = report['selection']
    title = 'ผลค้นหากลยุทธ์: กำไร 250,000 บาท/เดือน'
    result_label = 'ผ่านเกณฑ์ย้อนหลังปีนี้' if metric['strict_target_pass'] else 'ยังไม่ผ่านเป้ากำไรทุกเดือน'
    caveats = 'กำไรสุทธิในรายงานหัก fee, slippage, funding และค่าเดินระบบสมมติ 5,000 บาท/เดือนแล้ว แต่ยังไม่รวมภาษี/FX จริง เงินกำไรตาม equity รวมการเปลี่ยนแปลงกำไรที่ยังไม่ปิดสถานะ ไม่เท่ากับเงินถอนพร้อมใช้; ไม่มีการถอนเงินต้นหรือส่งคำสั่งเงินจริง'
    scope = 'ทดสอบกลยุทธ์ราคาใหม่ BTC/ETH 36 แบบ: breakout และ EMA trend ทั้ง long-only และ long/short งบเสี่ยง 0.25/0.50/0.75% ต่อรายการ เลือกจากปี 2022–2024 ซึ่งจำลองเป็นบัญชีแยกปี แล้วตรึงค่าก่อนตรวจปี 2025 ไม่ใช่ผลรวมของ 11 skills, Alpha Rocket/Grok, Hummingbot หรือ DeFi'
    fallback = ('ไม่มีแบบใดผ่านเกณฑ์พัฒนาและมีกำไรรวม จึงเลือก CASH ตามกติกา แสดงแบบที่ได้อันดับสูงสุดในช่วงพัฒนาเป็น diagnostic เท่านั้น ไม่อนุมัติให้ใช้จริง'
                if tr['selected_id'] == 'CASH' else 'เลือกค่าจากช่วงพัฒนาเท่านั้น ไม่มีการเลือกใหม่ตามผลปี 2025 แบบอื่นที่แสดงเป็นตัวเทียบที่กำหนดไว้ล่วงหน้า')
    body = f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f3ef;color:#1b303a;font:16px/1.75 system-ui,sans-serif}}
main{{max-width:1160px;margin:auto;padding:42px 24px 64px}}h1{{font-size:clamp(25px,4.5vw,42px);line-height:1.3;margin:10px 0 20px}}h2{{font-size:23px;margin-top:34px}}
.eyebrow{{letter-spacing:.08em;font-size:12px;color:#5a6c73}}.verdict{{background:white;border-left:5px solid #b75c4f;padding:18px 22px}}.verdict strong{{font-size:23px}}
.metrics{{display:flex;flex-wrap:wrap;gap:28px;margin:22px 0}}.metrics div{{min-width:140px}}.metrics b{{display:block;font-size:26px}}small{{color:#586a72}}
img{{max-width:100%;height:auto;background:white}}.scroll{{overflow:auto;border:1px solid #ccd4d5;background:white}}table{{border-collapse:collapse;min-width:900px;width:100%;font-size:14px}}th,td{{padding:12px 14px;border-bottom:1px solid #dce2e3;text-align:right;vertical-align:top}}th:first-child,td:first-child{{text-align:left;min-width:230px}}th{{background:#e9edeb}}a{{color:#145f7a}}code{{overflow-wrap:anywhere;font-size:14px}}@media(max-width:480px){{main{{padding:24px 14px}}.verdict{{padding:14px}}}}
</style><main><div class="eyebrow">QUANT DREAM TEAM · OFFLINE RESEARCH · 2025 HOLDOUT</div><h1>{title}</h1>
<div class="verdict"><strong>{result_label}</strong><p>ทุน 10 ล้านบาท · เป้ากำไร 3 ล้านบาท/ปี และต้องได้อย่างน้อย 250,000 บาทครบทั้ง 12 เดือน · คัด drawdown ไม่เกิน 1 ล้านบาทและ 10%</p></div>
<div class="metrics"><div><small>กำไรสุทธิของแบบที่เลือก</small><b>{fmt(metric['net_pnl_thb'])} ฿</b></div><div><small>เดือนที่ถึงเป้า</small><b>{metric['months_target_hit']} / 12</b></div><div><small>ขาดจากเป้า 3 ล้านบาท/ปี</small><b>{fmt(max(0,3_000_000-metric['net_pnl_thb']))} ฿</b></div></div>
<p>{scope}</p><p><b>แบบที่เลือก:</b> <code>{esc(tr['selected_id'])}</code> · ผ่านคัดกรองช่วงพัฒนา {tr['eligible_count']}/36 แบบ</p><p>{fallback}</p>
<a href="profit-research.png"><img src="profit-research.png" alt="เส้นทุนปีทดสอบและกำไรสุทธิรายเดือน เทียบเป้า 250,000 บาท"></a>
<h2>ผลปีทดสอบที่แยกไว้</h2><div class="scroll" tabindex="0" aria-label="ตารางผลจำลอง เลื่อนแนวนอนได้"><table><thead><tr><th>บัญชีทดลองแยกกัน</th><th>กำไรสุทธิ ฿</th><th>เฉลี่ย/เดือน ฿</th><th>ถึงเป้า</th><th>DD ปิดแท่ง</th><th>DD adverse / บาท</th><th>ผ่านความเสี่ยง</th><th>ผ่านทุกเดือน</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>แต่ละแถวใช้ทุน 10 ล้านบาทแยกกัน ห้ามบวกกำไรเหมือนใช้ทุนก้อนเดียว Cost stress เพิ่ม fee/slippage จากอย่างละ 0.05% เป็น 0.10% ต่อขาโดยไม่เลือกกลยุทธ์ใหม่ BTC benchmark เริ่ม long 90% แล้วถือ รวม funding แต่ไม่มี risk halt ของ candidate</p>
<p>Adverse DD เป็นขอบเขตแบบอนุรักษนิยมจาก mark ที่แย่ที่สุดภายในแท่ง 4 ชั่วโมงของทั้งสองเหรียญก่อนเติม stop ไม่ได้สังเกตว่าราคาที่แย่ที่สุดเกิดพร้อมกันจริง การ halt ที่ open ถัดไปยังขาดทุนเกินเพดานได้ จึงรายงานทั้งค่า trigger และผลที่เกิดขึ้น</p>
<h2>กำไรของแบบที่เลือกทั้ง 12 เดือน</h2><div class="scroll" tabindex="0" aria-label="กำไรรายเดือน"><table><thead><tr><th>เดือน UTC</th><th>กำไรตาม equity ฿</th><th>Realized สุทธิ ฿</th><th>เปลี่ยน unrealized ฿</th><th>ถึง 250,000</th></tr></thead><tbody>{monthly_rows}</tbody></table></div>
<p>{caveats}</p><h2>สิ่งที่ผลนี้บอกได้</h2><p>หากไม่ผ่าน เราจะไม่เพิ่ม leverage หรือยกเลิกขีดจำกัดขาดทุนเพื่อให้ตัวเลขถึงเป้า ต้องมีกลยุทธ์ที่สร้างกำไรหลังต้นทุนและผ่านปีทดสอบก่อน จากนั้นจึงทดสอบ forward paper และการถอนกำไรจริงต่อ การผ่านข้อมูลย้อนหลังเพียงปีเดียวก็ยังไม่รับประกันรายได้อนาคต</p>
<p>ตรวจข้อมูลครบทั้งช่วงและ checksum ทุกไฟล์ รวม archive รายวันที่เติมแท่งจริงซึ่งหายจากรายเดือน {len(report['dataset']['daily_supplements'])} วัน/ตลาด ไม่มีการเติมราคาคาดเดา</p>
<p><a href="README.md">สรุปและผลทุกปีพัฒนา</a> · <a href="selection.json">ค่าที่ตรึงก่อนทดสอบ</a> · <a href="report.json">ตัวเลขและ ledger</a> · <a href="validation.json">ผลตรวจบัญชีอิสระ</a> · <a href="../../monthly-profit-research-protocol.md">กติกาและรันซ้ำ</a></p></main></html>'''
    (dest / 'index.html').write_text(body)
    training_rows = []
    for row in tr['training']:
        yr = row['years']
        training_rows.append('| ' + ' | '.join([row['id'], *[fmt(yr[str(y)]['net_pnl_thb']) for y in (2022, 2023, 2024)],
                                                str(sum(m['months_target_hit'] for m in yr.values())) + '/36',
                                                'ผ่าน' if row['id'] in tr['eligible_ids'] else 'ไม่ผ่าน']) + ' |')
    (dest / 'README.md').write_text(f'''# {title}

**{result_label}** — ทุน 10 ล้านบาท เป้ากำไรเดือนละ 250,000 บาท โดยลดจาก peak ไม่เกินทั้ง 1 ล้านบาทและ 10%

{scope}

เลือก **{tr['selected_id']}**; ผ่านคัดกรองช่วงพัฒนา {tr['eligible_count']}/36 แบบ {fallback}

![ผลปีทดสอบและกำไรรายเดือน](profit-research.png)

| บัญชีทดลองแยกกัน | กำไรสุทธิ ฿ | เฉลี่ย/เดือน ฿ | ถึงเป้า | DD ปิดแท่ง | DD adverse / บาท | ผ่านความเสี่ยง | ผ่านทุกเดือน |
|---|---:|---:|---:|---:|---:|---|---|
{chr(10).join(md_rows)}

{caveats}

แต่ละแถวเริ่มด้วย 10 ล้านบาทแยกกัน ไม่บวกกำไรเข้าด้วยกัน Cost stress ตรึงกลยุทธ์เดิม เพิ่ม fee/slippage เป็นอย่างละ 0.10% ต่อขา Adverse DD เป็นขอบเขตจาก mark ที่แย่ที่สุดในแท่งของทั้งสองเหรียญก่อน stop ไม่ใช่ราคาพอร์ตที่เกิดพร้อมกันจริง การ halt เป็น trigger ไม่ได้รับประกันเพดานความเสียหาย

## ทุกแบบในช่วงพัฒนา — ไม่ใช้ผลปี 2025 เลือกผู้ชนะ

ปีพัฒนาแต่ละปีเริ่มด้วยทุน 10 ล้านบาทใหม่ เป็น 3 episodes ไม่ใช่พอร์ตต่อเนื่อง แบบที่มีกำไรรวมบวกแต่มีปีใดฝ่า risk limit/hard halt ก็ไม่ผ่าน

| แบบ | 2022 ฿ | 2023 ฿ | 2024 ฿ | เดือนถึงเป้า | ผ่านคัดกรอง |
|---|---:|---:|---:|---:|---|
{chr(10).join(training_rows)}

ข้อมูลครบ 2021–2025 โดยปี 2021 ใช้อุ่นเครื่อง; {len(report['dataset']['sources'])} archives พร้อม SHA-256 รวมการเติมด้วย archive รายวันที่ตรวจ checksum แล้ว {len(report['dataset']['daily_supplements'])} วัน/ตลาด ไม่ forward-fill

ผลยังไม่ครอบคลุม AI snapshots, order books, queue, DeFi pools, ภาษี, FX/depeg, exchange default และ downtime จึงไม่ใช่รายได้ที่ยืนยันแล้วหรือผลทั้งระบบ การค้นหา 36 แบบยังมี selection bias และปีทดสอบเพียงปีเดียวต้องมี forward test ต่อ

[รายงานและรายเดือน](index.html) · [กติกา](../../monthly-profit-research-protocol.md) · [ค่าที่ตรึง](selection.json) · [ตัวเลข/ledger](report.json) · [ตรวจบัญชี](validation.json)
''')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=Path.home() / '.vibe-trading/research/profit-target-2025')
    p.add_argument('--output', type=Path, default=ROOT / 'docs/reports/profit-target-2025')
    p.add_argument('--phase', choices=('develop', 'holdout', 'all'), default='all')
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data, manifest = load_data(args.cache)
    assumptions = Assumptions()
    selection_file = args.output / 'selection.json'
    if args.phase == 'develop' or (args.phase == 'all' and not selection_file.exists()):
        selection = develop(data, manifest, args.output, assumptions)
    else:
        selection = json.loads(selection_file.read_text())
    if selection['data_sha256'] != manifest['data_sha256'] or selection['code_sha256'] != fingerprints() or selection['assumptions'] != asdict(assumptions):
        raise ValueError('Frozen selection mismatch. Document the change and explicitly rerun development; never silently refit holdout.')
    print(json.dumps({k: selection[k] for k in ('selected_id', 'diagnostic_id', 'eligible_count', 'frozen_at')}, indent=2), flush=True)
    if args.phase == 'develop':
        return
    by_id = {c.id: c for c in candidates()}
    picked = by_id.get(selection['selected_id'])
    holdout = {}
    def add(key, label, chart_label, c, a=assumptions, benchmark=False):
        result = simulate(data, c, 2025, a, record=True, benchmark=benchmark)
        holdout[key] = {'label': label, 'chart_label': chart_label,
                        'candidate_id': c.id if c else ('BTC_HOLD' if benchmark else 'CASH'),
                        'assumptions': asdict(a), 'result': result}
        print(key, json.dumps(result['metrics'], ensure_ascii=False), flush=True)
    add('selected', 'แบบที่เลือกจากช่วงพัฒนา', 'Selected (training only)', picked)
    add('selected_cost_stress', 'แบบที่เลือก: ต้นทุนเพิ่มเท่าตัว', 'Selected: double costs', picked, replace(assumptions, fee=.001, slippage=.001))
    if selection['diagnostic_id'] != selection['selected_id']:
        diagnostic = by_id[selection['diagnostic_id']]
        add('diagnostic', 'อันดับสูงสุดช่วงพัฒนา (diagnostic)', 'Training leader (diagnostic)', diagnostic)
        add('diagnostic_cost_stress', 'Diagnostic: ต้นทุนเพิ่มเท่าตัว', 'Diagnostic: double costs', diagnostic, replace(assumptions, fee=.001, slippage=.001))
    add('btc_benchmark', 'BTC 90% ซื้อถือ (ไม่มี risk halt)', 'BTC 90% hold benchmark', None, benchmark=True)
    add('cash', 'ถือเงินสด หักค่าเดินระบบ', 'Cash less operating cost', None)
    report = {'created_at': datetime.now(timezone.utc).isoformat(), 'purpose': 'monthly trading profit, not principal withdrawals',
              'selection_sha256': hashlib.sha256(selection_file.read_bytes()).hexdigest(), 'selection': selection,
              'dataset': manifest, 'code_sha256': fingerprints(), 'holdout': holdout}
    write_json(args.output / 'report.json', report)
    render(report, args.output)


if __name__ == '__main__':
    main()
