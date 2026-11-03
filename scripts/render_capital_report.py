#!/usr/bin/env python3
"""Render recorded capital results; does not select or change trading policies."""
from datetime import datetime, timezone
import gzip
from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from render_vibe_report import money, table, markdown_table

OUT = ROOT/'docs/reports/capital-50m-liquidity-2026'


def label(key):
    rule, cap, mode = key.rsplit('-', 2)
    return f'{rule.upper()} · เสี่ยงไม่เกิน {cap}% · '+('ถือข้ามเดือน' if mode == 'carry' else 'ปิดสิ้นเดือน')


def render(out):
    read = lambda f: json.loads((out/f).read_text())
    report = read('report.json'); dev = read('development.json'); choice = read('selection.json')
    selected = report['selected']; retro = report['retrospective_best']; counterpart = report['counterpart']
    posthoc = read('posthoc-candidate.json') if (out/'posthoc-candidate.json').exists() else None
    research_candidate = posthoc['candidate'] if posthoc else None
    cases = report['cases']; a = cases[selected+'-base']['metrics']; b = cases[selected+'-double_cost']['metrics']
    focus = list(dict.fromkeys(k for k in (selected, research_candidate, counterpart, 'sgov-0-carry', 'spy-99-carry', 'qqq-99-carry', retro)
                             if k and k+'-base' in cases))
    ledgers = json.loads(gzip.decompress((out/'selected-ledgers.json.gz').read_bytes()))
    selected_ledger = ledgers[selected+'-base']; capital = report['capital']; limit = report['loss_budget_thb']
    limit_pct = 100*limit/capital
    allkeys = list(dev['cases'])
    risk_comparison = read('risk-comparison.json') if (out/'risk-comparison.json').exists() else None
    budget_headings = ['กลยุทธ์เดียวกัน / ต้นทุน', 'กำไร DD1ล้าน ฿', 'กำไร DD5ล้าน ฿',
                       'DD ที่เกิดจริง / งบ1ล้าน ฿', 'DD ที่เกิดจริง / งบ5ล้าน ฿', 'กำไรเปลี่ยน ฿']
    budget_rows = []; previous_report = None
    if risk_comparison:
        previous_report = json.loads((ROOT/risk_comparison['baseline_directory']/'report.json').read_text())
        budget_keys = list(dict.fromkeys(k for k in (risk_comparison['old_selected'], selected, research_candidate, retro) if k))
        for key in budget_keys:
            for cost in ('base', 'double_cost'):
                pair = risk_comparison['cases'][key+'-'+cost]
                budget_rows.append([label(key)+' / '+cost, money(pair['old']['pnl']), money(pair['new']['pnl']),
                    money(pair['old']['adverse_dd']), money(pair['new']['adverse_dd']), money(pair['profit_change'])])
    raw_best = max(allkeys, key=lambda k: cases[k+'-base']['metrics']['pnl'])
    raw = cases[raw_best+'-base']['metrics']; raw_stress = cases[raw_best+'-double_cost']['metrics']
    raw_halt = datetime.fromtimestamp(raw['halt_at'], timezone.utc).date().isoformat() if raw['halt_at'] else 'ไม่มี'
    def pair_ok(key): return all(cases[key+'-'+c]['metrics']['risk_pass'] and cases[key+'-'+c]['metrics']['capacity_pass']
                                 for c in ('base', 'double_cost'))
    selected_status = 'ผ่านเกณฑ์ย้อนหลังทั้งสองต้นทุน' if pair_ok(selected) else 'ไม่ผ่านเกณฑ์ย้อนหลังครบทั้งสองต้นทุน'
    statuses = {k: 'benchmark ภายใต้ risk controller' for k in focus}
    statuses[counterpart] = 'เทียบวิธีรับรู้กำไร'; statuses['sgov-0-carry'] = 'benchmark SGOV'
    if retro: statuses[retro] = 'เด่นหลังเห็น 2026'
    if research_candidate: statuses[research_candidate] = 'เด่นย้อนหลังในกลุ่มผ่านทั้งสองช่วง'
    statuses[selected] = 'เลือกจาก 2022–2025'
    headings = ['แบบ / สถานะ', 'กำไร 10 เดือน ฿', 'เฉลี่ย/เดือน ฿', 'กำไรต้นทุนเท่าตัว ฿', 'DD base / stress ฿', 'ผ่านเกณฑ์ 2026']
    def row(key, status=''):
        x = cases[key+'-base']['metrics']; y = cases[key+'-double_cost']['metrics']
        return [label(key)+(f' — {status}' if status else ''), money(x['pnl']), money(x['average_monthly']),
                money(y['pnl']), money(x['adverse_dd'])+' / '+money(y['adverse_dd']), 'ผ่านทั้งสอง' if pair_ok(key) else 'ไม่ผ่าน']
    focus_rows = [row(k, statuses[k]) for k in focus]
    monthly_head = ['เดือน', 'กำไรจากมูลค่าพอร์ต ฿', 'กำไรที่รับรู้ ฿', 'กำไรจากมูลค่าพอร์ต / ต้นทุนเท่าตัว ฿']
    monthly_rows = [[r['month'], money(r['pnl']), money(r['realized']), money(cases[selected+'-double_cost']['monthly'][i]['pnl'])]
                    for i, r in enumerate(cases[selected+'-base']['monthly'])]
    if research_candidate:
        monthly_head += ['กำไรตัวพิจารณาเพิ่มเติม ฿', 'กำไรตัวพิจารณา / ต้นทุนเท่าตัว ฿']
        for i, monthly_row in enumerate(monthly_rows):
            monthly_row += [money(cases[research_candidate+'-'+cost]['monthly'][i]['pnl']) for cost in ('base', 'double_cost')]
    dev_head = ['แบบ', 'กำไร 48 เดือน base ฿', 'กำไร stress ฿', 'DD base / stress ฿', 'คัดผ่านทั้งสองต้นทุน']
    def dev_row(k):
        x, y = dev['cases'][k]['base']['metrics'], dev['cases'][k]['double_cost']['metrics']
        return [label(k), money(x['pnl']), money(y['pnl']), money(x['adverse_dd'])+' / '+money(y['adverse_dd']),
                'ผ่าน' if k in choice['eligible'] else 'ไม่ผ่าน']
    month_first = {}
    for p in selected_ledger['trace']:
        if p['phase'] == 'after_open_orders':
            month_first.setdefault(datetime.fromtimestamp(p['t'], timezone.utc).strftime('%Y-%m'), p)
    holdings = []
    for month, point in month_first.items():
        fx = selected_ledger['config']['budget']['fx']; equity = point['equity']
        positions = ', '.join(f"{k[4:]} {100*v['q']*point['prices'][k]*fx/equity:.1f}%"
                              for k, v in point['positions'].items()) or 'ไม่มีสถานะ'
        holdings.append([month, positions, f"{100*point['cash']*fx/equity:.1f}%", point['state']])
    gap_rows = []
    for group, description in [('risky_gap_stress', 'เฉพาะ ETF นอก SGOV'), ('gap_stress', 'ETF ทุกตัวรวม SGOV')]:
        for drop in ('10', '20'):
            gap_rows.append([description, drop+'%', money(cases[selected+'-base'][group][drop]['loss_thb']),
                             money(cases[selected+'-double_cost'][group][drop]['loss_thb'])])
    counts = {k: sum(x[k] for checks in (dev['checks'], report['checks']) for x in checks.values())
              for k in ('events', 'marks', 'decisions', 'signal_days_independently_rebuilt')}

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    import numpy as np
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10})
    fig, axes = plt.subplots(2, 1, figsize=(12, 8.4), layout='constrained')
    comparisons = [(selected+'-base', '#17646c', 'Selected / base costs', '-'),
                   (selected+'-double_cost', '#ae704a', 'Selected / double costs', '--'),
                   ('sgov-0-carry-base', '#8b9398', 'SGOV / liquidity capped', ':')]
    if retro and retro != selected: comparisons.append((retro+'-base', '#8d709a', 'Best after seeing 2026', '-.'))
    if research_candidate and research_candidate not in (selected, retro):
        comparisons.append((research_candidate+'-base', '#315a9a', 'Post-hoc candidate passing both periods', '-'))
    for key, color, title, style in comparisons:
        daily = cases[key]['daily']
        axes[0].plot([datetime(2026, 1, 1)]+[datetime.fromisoformat(r['date']) for r in daily],
                     [capital]+[r['equity'] for r in daily], color=color, linestyle=style, label=title, lw=1.8)
    if previous_report:
        daily = previous_report['cases'][previous_report['selected']+'-base']['daily']
        axes[0].plot([datetime(2026, 1, 1)]+[datetime.fromisoformat(r['date']) for r in daily],
                     [capital]+[r['equity'] for r in daily], color='#bd8c56', linestyle='--',
                     label='Previous THB1m-budget selection', lw=1.4)
    axes[0].set_title(f'THB {capital/1e6:g}m | Jan–Oct 2026 | previously seen diagnostic', loc='left', fontweight='bold')
    axes[0].set_ylabel('Portfolio equity (THB, fixed FX)')
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x/1e6:.1f}m'))
    axes[0].legend(fontsize=8, ncol=2)
    for shift, cost, color in [(-.18, 'base', '#17646c'), (.18, 'double_cost', '#a9c6c0')]:
        axes[1].bar(np.arange(10)+shift, [r['pnl'] for r in cases[selected+'-'+cost]['monthly']],
                    width=.35, color=color, label=cost.replace('_', ' '))
    axes[1].axhline(0, color='#65776f', lw=.8)
    axes[1].axhline(250_000, color='#354641', linestyle=':', label='250k reference; not selection objective')
    axes[1].set_title('Selected using 2022–2025: monthly portfolio P&L, not withdrawals', loc='left')
    axes[1].set_xticks(np.arange(10), [r['month'][5:] for r in cases[selected+'-base']['monthly']])
    axes[1].set_xlabel('2026 month'); axes[1].set_ylabel('Net portfolio P&L (THB)')
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x/1000:,.0f}k'))
    axes[1].legend(fontsize=8)
    for ax in axes:
        ax.spines[['top', 'right']].set_visible(False); ax.grid(axis='y', alpha=.15); ax.set_axisbelow(True)
    fig.savefig(out/'comparison.png', dpi=160); plt.close(fig)
    fig, ax = plt.subplots(figsize=(12, 5.7), layout='constrained')
    for mode, marker in [('carry', 'o'), ('monthly', '^')]:
        for ok, color in [(True, '#17646c'), (False, '#c1a38c')]:
            points = [cases[k+'-base']['metrics'] for k in allkeys if k.endswith(mode) and pair_ok(k) == ok]
            if points:
                ax.scatter([p['adverse_dd'] for p in points], [p['pnl'] for p in points], marker=marker,
                           color=color, alpha=.7, s=40, label=mode+(' / both costs pass' if ok else ' / fails a screen'))
    ax.scatter([a['adverse_dd']], [a['pnl']], marker='*', color='#092d37', s=230, label='Development-selected')
    if research_candidate:
        point = cases[research_candidate+'-base']['metrics']
        ax.scatter([point['adverse_dd']], [point['pnl']], marker='D', color='#315a9a', s=90, label='Post-hoc / both periods pass')
    ax.axvline(limit, linestyle='--', color='#a65f4a', label=f'THB {limit/1e6:g}m drawdown limit')
    ax.axhline(0, color='#65776f', lw=.8)
    ax.set_title('All 93 configurations | base-cost profit and adverse drawdown', loc='left', fontweight='bold')
    ax.set_xlabel('Adverse drawdown (THB)'); ax.set_ylabel('Net profit over 10 months (THB)')
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x/1e6:.1f}m'))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x/1e6:.1f}m'))
    ax.spines[['top', 'right']].set_visible(False); ax.grid(alpha=.15); ax.legend(fontsize=8, ncol=2)
    fig.savefig(out/'risk-return.png', dpi=160); plt.close(fig)

    conclusion = (f"ตัวที่เลือกจากปี 2022–2025 คือ {label(selected)} ผล ม.ค.–ต.ค. 2026 กำไรรวม "
        f"{money(a['pnl'])} บาท เฉลี่ย {money(a['average_monthly'])} บาท/เดือน ต้นทุนเท่าตัวเหลือ "
        f"{money(b['pnl'])} บาท และ {selected_status}")
    caveat = ('เป็นกำไรตามบัญชีจำลองหลัง fee/slippage และค่าใช้จ่ายสมมติ ยังไม่หักภาษีหรือ FX จริง '
              'ไม่ใช่รายได้ที่ได้เท่ากันทุกเดือน ไม่ใช่ fresh holdout และไม่มีการถอนหรือคำสั่งเงินจริง')
    benchmark_difference = a['pnl']-cases['sgov-0-carry-base']['metrics']['pnl']
    benchmark_text = (f"กำไรของตัวที่เลือก {'สูงกว่า' if benchmark_difference >= 0 else 'ต่ำกว่า'} SGOV-only "
        f"{money(abs(benchmark_difference))} บาทในช่วง2026 จึงต้องอ่านเทียบbenchmarkด้วย ไม่ถือว่าการเพิ่มกฎเทรดทำให้ชนะส่วนพักเงินโดยอัตโนมัติ")
    raw_status = 'ผ่านเกณฑ์ย้อนหลังทั้งสองต้นทุน' if pair_ok(raw_best) else 'ไม่ผ่านเกณฑ์ย้อนหลังครบทั้งสองต้นทุน'
    raw_halt_text = f'บัญชี base hard halt วันที่ {raw_halt}' if raw['hard_halt'] else 'บัญชี base ไม่เกิด hard halt ในช่วงนี้'
    raw_heading = 'กำไรสูงสุดที่พบก่อนคัดความเสี่ยง'
    raw_text = (f"เมื่อดูเฉพาะกำไรโดยยังไม่คัดrisk ตัวเลขสูงสุดใน93แบบคือ {label(raw_best)} "
        f"กำไร {money(raw['pnl'])} บาท / 10 เดือน และDD {money(raw['adverse_dd'])} บาท "
        f"ต้นทุนเท่าตัวกำไร {money(raw_stress['pnl'])} บาท และDD {money(raw_stress['adverse_dd'])} บาท "
        f"{raw_status} {raw_halt_text} กำไรเฉลี่ยทั้งช่วงไม่ได้แปลว่ามีรายได้เท่ากันทุกเดือน "
        'ตัวเลขนี้แสดงผู้เด่นเมื่อเห็นผลครบแล้ว ไม่เปลี่ยนตัวเลือกที่คัดจาก2022–2025')
    posthoc_text = ''
    if posthoc:
        x = cases[research_candidate+'-base']['metrics']; y = cases[research_candidate+'-double_cost']['metrics']
        training = dev['cases'][research_candidate]
        posthoc_text = (f"ตัวพิจารณาเพิ่มเติมคือ {label(research_candidate)} กำไรปี2026 {money(x['pnl'])} บาท "
            f"เฉลี่ย {money(x['average_monthly'])} บาท/เดือน ต้นทุนเท่าตัวเฉลี่ย {money(y['average_monthly'])} บาท/เดือน "
            f"DD base/stress {money(x['adverse_dd'])}/{money(y['adverse_dd'])} บาท "
            f"มีเดือนขาดทุน {x['losing_months']}/10 เดือน และมูลค่าพอร์ตเพิ่มอย่างน้อย250,000บาท {x['equity_hits']}/10 เดือน "
            f"ช่วง2022–2025กำไร {money(training['base']['metrics']['pnl'])} บาท "
            f"เฉลี่ย {money(training['base']['metrics']['average_monthly'])} บาท/เดือนตลอด48เดือน "
            f"DDสูงสุดเมื่อรวมสองต้นทุน {money(max(z['metrics']['adverse_dd'] for z in training.values()))} บาท "
            'ผ่านเกณฑ์ทั้งสองช่วงแต่เลือกแถวนี้หลังเห็น2026แล้ว จึงเป็นcandidateสำหรับทดสอบต่อ ไม่ใช่ตัวที่เลือกไว้ก่อนหรือหลักฐานรายได้อนาคต '
            'ไม่ได้เปลี่ยนfrozen selection')
    retro_text = ''
    if retro:
        m = cases[retro+'-base']['metrics']; stress = cases[retro+'-double_cost']['metrics']
        retro_text = (f"ตัวเด่นหลังเห็นผล 2026 คือ {label(retro)} กำไร {money(m['pnl'])} บาท "
                      f"(ต้นทุนเท่าตัว {money(stress['pnl'])} บาท) "
                      f"{'ผ่าน' if retro in choice['eligible'] else 'ไม่ผ่าน'}การคัดจากปี 2022–2025 "
                      'การเห็นกำไรสูงกว่าในปี 2026 ไม่เปลี่ยนตัวเลือกที่ตรึงไว้')
    evidence = (f"รอบแรก development 186 บัญชีไม่มีผู้ผ่านสภาพคล่องและ risk พร้อมกัน "
        f"รอบสองเพิ่ม holding cap ตาม prior ADV แล้วตรวจ 372 บัญชี: {counts['events']:,} events, "
        f"{counts['marks']:,} จุดประเมิน, {counts['decisions']:,} การปรับสถานะ และ "
        f"{counts['signal_days_independently_rebuilt']:,} วัน-กรณีของสัญญาณที่สร้างซ้ำอิสระ "
        f"คัดผ่าน development {len(choice['eligible'])}/93 แบบ")
    risk_intro = f'คงเพดานขาดทุนจากยอดสูงสุด {money(limit)} บาท ({limit_pct:g}% ของทุนใหม่) ตามกรอบเดิม'
    comparison_html = comparison_md = ''
    protocol_link = '../../capital-liquidity-research-protocol.md'
    if risk_comparison:
        risk_intro = (f'ผู้ใช้เลือกวงเงินขาดทุนจากยอดสูงสุด {money(limit)} บาท ({limit_pct:g}% ของทุน50ล้าน) '
                      'จึงรันบัญชีและคัดกลยุทธ์ใหม่ทั้งหมด โดยไม่เปลี่ยนข้อมูล กฎสัญญาณ หรือค่าต้นทุน')
        evidence = (f"ปรับเฉพาะวงเงินขาดทุนตามคำตอบผู้ใช้จาก1ล้านเป็น5ล้านบาท ตรวจใหม่372บัญชี: "
            f"{counts['events']:,} events, {counts['marks']:,} จุดประเมิน, {counts['decisions']:,} การปรับสถานะ "
            f"และ {counts['signal_days_independently_rebuilt']:,} วัน-กรณีของสัญญาณที่สร้างซ้ำอิสระ "
            f"คัดผ่าน development {len(choice['eligible'])}/93 แบบ เก็บรอบงบ1ล้านเดิมไว้เทียบทุกกลยุทธ์และต้นทุน")
        comparison_text = ('แต่ละแถวใช้กลยุทธ์และต้นทุนเดียวกัน เปลี่ยนเฉพาะวงเงินขาดทุน '
            'ตัวที่เลือกในรอบเก่ากับรอบใหม่อาจต่างกัน จึงต้องแยกผลของวงเงินจากผลของการเลือกกลยุทธ์ '
            'กำไรที่สูงขึ้นไม่ใช่การเพิ่มทุนหรือleverage และงบ5ล้านไม่ใช่การรับประกันขาดทุนสูงสุดจริง')
        comparison_html = '<h2>เปลี่ยนวงเงินขาดทุน1ล้านเป็น5ล้าน ส่งผลอย่างไร</h2>'+table('risk-budget', budget_headings, budget_rows)+f'<p>{comparison_text}</p>'
        comparison_md = '## เปรียบเทียบวงเงิน1ล้านกับ5ล้าน\n\n'+markdown_table(budget_headings, budget_rows)+'\n\n'+comparison_text+'\n'
        protocol_link = '../../capital-risk5m-protocol.md'
    links = '''<a href="README.md">สรุปบน GitHub</a> · <a href="../../capital-50m-guide.md">การทำงานและรันซ้ำ</a> · <a href="../../capital-liquidity-research-protocol.md">กติกาที่ตรึง</a> · <a href="../capital-50m-2026/README.md">รอบแรกที่ไม่ผ่าน</a> · <a href="frozen.json">Source/data freeze</a> · <a href="selection.json">Selection</a> · <a href="development.json">Development</a> · <a href="report.json">ทุกผลลัพธ์</a> · <a href="selected-ledgers.json.gz">บัญชีแถวหลัก</a> · <a href="EVIDENCE.md">หลักฐานทดสอบ</a>'''
    links = links.replace('../../capital-liquidity-research-protocol.md', protocol_link)
    if risk_comparison:
        links += ' · <a href="study-contract.json">ทุนและวงเงินที่ผู้ใช้เลือก</a> · <a href="risk-comparison.json">เปรียบเทียบครบทุกแบบ</a> · <a href="../capital-50m-liquidity-2026/README.md">ผลกรอบ1ล้านเดิม</a>'
    if posthoc:
        links += ' · <a href="posthoc-candidate.json">ตัวพิจารณาเพิ่มเติมหลังเห็นผล</a> · <a href="posthoc-ledgers.json.gz">บัญชีตัวพิจารณาเพิ่มเติม</a>'
    html = f'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ทุน 50 ล้านบาท — Quant Dream Team</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6f4ef;color:#233533;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1160px;margin:auto;padding:40px 28px 64px}}h1{{font-size:clamp(28px,4vw,42px);line-height:1.35;margin:16px 0 24px}}h2{{font-size:23px;margin:36px 0 14px}}.kicker{{font-size:12px;letter-spacing:.07em;color:#65776f}}.finding{{background:white;border-left:5px solid #17646c;padding:20px 24px}}.finding strong{{font-size:22px}}.scroll{{overflow:auto;background:white;border:1px solid #d4ddd6}}table{{border-collapse:collapse;min-width:1000px;width:100%;font-size:14px}}th,td{{padding:12px 14px;text-align:right;border-bottom:1px solid #e1e6df;vertical-align:top}}th{{background:#e8eee8}}th:first-child,td:first-child{{text-align:left;min-width:220px}}#holdings td:nth-child(2){{text-align:left;min-width:350px}}a{{color:#17646c}}img{{width:100%;height:auto;display:block;background:#fff}}code{{overflow-wrap:anywhere}}summary{{cursor:pointer;color:#17646c;margin:24px 0}}.scroll:focus-visible,a:focus-visible,summary:focus-visible{{outline:3px solid #a65f4a;outline-offset:3px}}@media(max-width:700px){{main{{padding:24px 15px 48px}}.finding{{padding:16px}}}}
</style></head><body><main><div class="kicker">QUANT DREAM TEAM · CAPITAL STUDY · 03 NOV 2026</div>
<h1>ทุน 50 ล้านบาท<br>ค้นหากำไรสุทธิสูงสุดภายใต้กรอบขาดทุน</h1>
<div class="finding"><strong>กำไรตามผลจำลอง {money(a['pnl'])} บาท / 10 เดือน</strong><p>{escape(conclusion)}</p></div>
<p>เกณฑ์คัดเป็นกำไรสุทธิสูงสุดในชุดที่ทดสอบ {risk_intro}</p>
<p>{caveat}</p>
<a href="comparison.png"><img src="comparison.png" alt="กราฟมูลค่าพอร์ต50ล้านของตัวที่เลือก ต้นทุนเท่าตัวและ SGOV พร้อมกำไรมูลค่าพอร์ตรายเดือน"></a>
<p><a href="comparison.png">เปิดกราฟขนาดเต็ม</a> · ยอดเริ่มต้น50ล้านทุกบัญชีแยกกัน ไม่รวมผลข้ามกลยุทธ์</p>
<h2>ตัวที่เลือกก่อนเปิดผล2026 เทียบกับตัวเด่นย้อนหลัง</h2>{table('focus', headings, focus_rows)}
<p>{escape(retro_text)}</p>
<p><strong>{benchmark_text}</strong></p>
{('<h2>ตัวพิจารณาเพิ่มเติมที่ผ่านทั้งสองช่วง แต่เลือกหลังเห็นผลแล้ว</h2><p>'+escape(posthoc_text)+'</p>') if posthoc else ''}
<h2>{raw_heading}</h2><p>{escape(raw_text)}</p>
{comparison_html}
<p>SGOV เป็น ETF ตั๋วเงินคลังสหรัฐระยะ0–3เดือน ตาม <a href="https://www.ishares.com/us/products/314116/ishares-0-3-month-treasury-bond-etf">ข้อมูลผู้ออกกองทุน iShares</a> มีความเสี่ยงราคาและค่าเงิน ผลในตารางมาจากราคา total return ย้อนหลัง ไม่ใช่การนำ yield วันนี้ไปคูณทุน</p>
<h2>มูลค่าพอร์ตเพิ่มเท่าไร และรับรู้กำไรเท่าไร</h2>{table('monthly', monthly_head, monthly_rows)}
<p>การถือข้ามเดือนลดการขายและซื้อกลับ แต่กำไรที่ยังอยู่ในราคาทรัพย์สินยังไม่ใช่เงินถอน กำไรrealizedในตารางเป็นบัญชีหน่วยtotal-return ไม่ใช่cash-dividend ledger ทั้งสองวิธีขายหมดเมื่อจบตุลาคมและยังไม่มีการถอนใช้ เดือนขาดทุนของตัวเลือก: {a['losing_months']}/10 เดือน</p>
<h2>สถานะจริงในแบบจำลองต้นเดือนของตัวที่เลือก</h2>{table('holdings', ['เดือน', 'หลังส่งคำสั่งวันแรก (%equity)', 'USD cash', 'สถานะความเสี่ยง'], holdings)}
<p>เป้าหมายสัญญาณอาจถูกลดโดยต้นทุน สภาพคล่อง การพักเทรด และdrawdown ตารางแสดงสถานะหลังคำสั่งครั้งแรกของเดือน ไม่ใช่สัดส่วนคงที่ทั้งเดือน</p>
<h2>ทดสอบครบ93แบบในกรอบขาดทุน{limit/1e6:g}ล้านบาท</h2><a href="risk-return.png"><img src="risk-return.png" alt="กำไรรวมเทียบ drawdown ทั้ง93แบบ และเส้นเพดานขาดทุน{limit/1e6:g}ล้านบาท"></a>
<details><summary>เปิดผลปี2026ทั้ง93แบบ</summary>{table('all-cases', headings, [row(k) for k in allkeys])}</details>
<details><summary>เปิดผลพัฒนา2022–2025ทั้ง93แบบ</summary>{table('development', dev_head, [dev_row(k) for k in allkeys])}</details>
<h2>ผลของต้นทุนและความเสี่ยงที่ยังเหลือ</h2>{table('costs', ['ต้นทุน', 'Base ฿', 'Double cost ฿'], [[n, money(a[k]), money(b[k])] for n, k in [('ค่าธรรมเนียม','fees'), ('Slippage','slippage'), ('ค่าเดินระบบ','opex')]])}
{table('gaps', ['ชุดที่ช็อก','ราคาลดทันที','ลดจากpeak / base ฿','ลดจากpeak / stress ฿'], gap_rows)}
<p>Gap stressเป็นsnapshotเมื่อปรับสถานะ ไม่ใช่ความน่าจะเป็นหรือผลทั้งเส้นทาง stopไม่รับประกันว่าจะเสียไม่เกินวงเงิน และ SGOVไม่ใช่เงินสดเงินบาท</p>
<p><strong>FX ยังไม่ถูกจำลอง:</strong> ถ้าเงิน50ล้านอยู่ในUSDและบาทแข็งจนมูลค่าUSDลด2% จะกระทบราว1ล้านบาท แม้ราคาETFไม่เปลี่ยน ลด5%กระทบราว2.5ล้านบาท การผ่านกรอบที่FX35คงที่จึงยังไม่พิสูจน์ว่าจะรักษาDDเงินบาทจริงได้ ต้องวัดรวมFXและต้นทุนhedgeก่อนใช้ทุนจริง</p>
<h2>หลักฐานและสิ่งที่ทดสอบ</h2><p>{evidence}</p>
<p>สภาพคล่อง: จำกัดinventoryแต่ละETFไม่เกิน0.9%ของADV20วันก่อนหน้า เงินที่ลงไม่ได้ถือUSD cash คำสั่งปิดriskยังถูกตรวจเกณฑ์order1% ไม่สมมติ fillสมบูรณ์ในตลาดจริง Fee/slippageอย่างละ5bpต่อด้าน เท่าตัว10bp และค่าเดินระบบ5,000บาทต่อเดือน คงFX35 ไม่รวมภาษี/FX hedge/settlement/downtime/order-book impact</p>
<p>ข้อมูล19ETF ครบถึง30ตุลาคม2026 รอบแรกและการแก้executionถูกเปิดเผยไว้ ทั้งสองรอบใช้กฎสัญญาณเดิม ไม่มีการเรียกKronos/Vibe inferenceใหม่ ไม่มีcrypto/DeFiในกำไรนี้ และไม่มีการตั้ง live capital</p><p>{links}</p>
</main></body></html>'''
    (out/'index.html').write_text(html)
    md = f'''# ทุน50ล้านบาท: กำไรสูงสุดในชุดที่ทดสอบ

{conclusion}

ทุน50ล้านบาทต่อบัญชีแยกกัน เพดานdrawdown {money(limit)} บาท / {limit_pct:g}% ไม่มีการถอน เป้าหมาย250,000บาท/เดือนไม่ใช้จัดอันดับอีกต่อไป

**{caveat}**

![Equity และกำไรมูลค่าพอร์ตรายเดือน](comparison.png)

{markdown_table(headings, focus_rows)}

{retro_text}

{benchmark_text}

{('## ตัวพิจารณาเพิ่มเติมที่เลือกหลังเห็นผล\n\n'+posthoc_text) if posthoc else ''}

{comparison_md}

## กำไรสูงสุดที่พบก่อนคัดความเสี่ยง

{raw_text}

## ผลรายเดือนของตัวที่เลือก

{markdown_table(monthly_head, monthly_rows)}

กำไรrealizedในหน่วยราคาปรับtotal return ไม่ใช่cash dividendจริง เดือนขาดทุน {a['losing_months']}/10 เดือน ขายหมดเมื่อจบช่วง ไม่ annualize10เดือน

## Development ที่ใช้คัดก่อน2026

{markdown_table(dev_head, [dev_row(k) for k in dict.fromkeys([selected, research_candidate, retro]) if k])}

## สถานะหลังคำสั่งต้นเดือน

{markdown_table(['เดือน','ETF % equity','USD cash','risk state'], holdings)}

## ข้อจำกัดความเสี่ยง

{markdown_table(['ชุดที่ช็อก','ราคาลดทันที','ลดจากpeak / base ฿','ลดจากpeak / stress ฿'], gap_rows)}

FXคง35: USDอ่อนลง2%กระทบเงิน50ล้านราว1ล้านบาท และ5%กระทบราว2.5ล้านบาทหากยังไม่hedge ผลrisk passในงานนี้ยังไม่รวมค่าเงิน ภาษีหักณที่จ่าย ค่าป้องกันFX market impact หรือsettlement ไม่มีการประกันขาดทุนไม่เกิน{limit/1e6:g}ล้านบาท

![กำไรและความเสี่ยงทั้ง93แบบ](risk-return.png)

{evidence}

เก็บfullledgersเฉพาะแถวหลักใน `selected-ledgers.json.gz` ผลอื่นมีsummaryและhashบัญชี รันซ้ำจากcacheเดิมเพื่อตรวจhashได้ การทดสอบนี้ไม่รวมทุกagentหรือทุกตลาด ไม่มีKronos/Vibe inferenceใหม่

{('[ตัวพิจารณาเพิ่มเติม](posthoc-candidate.json) ส่งออกfullledgersอีกสองบัญชีใน [posthoc-ledgers.json.gz](posthoc-ledgers.json.gz) โดยตรวจhashตรงกับรอบevaluateเดิม ไม่แก้selection') if posthoc else ''}

[รายงานทั้งหมดพร้อมตาราง](index.html) · [วิธีรันซ้ำ](../../capital-50m-guide.md) · [กติกาที่ตรึง]({protocol_link}) · [รอบแรกที่ไม่ผ่าน](../capital-50m-2026/README.md) · [หลักฐานทดสอบ](EVIDENCE.md)
'''
    (out/'README.md').write_text(md)
    (out/'render-manifest.json').write_text(json.dumps(dict(focus=focus, selected=selected, retro=retro, research_candidate=research_candidate,
        rows=dict(focus=len(focus), monthly=10, holdings=len(holdings), **{'all-cases':93}, development=93, costs=3, gaps=4,
                  **({'risk-budget':len(budget_rows)} if risk_comparison else {})),
        pnl=a['pnl'], average_monthly=a['average_monthly'], selected_status=selected_status), indent=2)+'\n')
    print(json.dumps(dict(selected=selected, pnl=a['pnl'], stress_pnl=b['pnl'], adverse_dd=a['adverse_dd'],
                          retrospective_best=retro, output=str(out)), indent=2))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=OUT)
    render(parser.parse_args().directory)
