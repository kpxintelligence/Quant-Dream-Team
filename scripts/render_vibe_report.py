#!/usr/bin/env python3
"""Render the recorded Vibe experiment; never invoke an LLM or select a policy."""
import argparse
from datetime import datetime, timezone
import gzip
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    'baseline-base': 'Kronos เดิม · ต้นทุนปกติ',
    'proposal-base': 'กฎ Vibe · ต้นทุนปกติ',
    'baseline-double_cost': 'Kronos เดิม · ต้นทุนเท่าตัว',
    'proposal-double_cost': 'กฎ Vibe · ต้นทุนเท่าตัว',
}


def money(value):
    return f'{value:,.2f}'


def table(name, headings, rows):
    def row(values, tag):
        return '<tr>' + ''.join(f'<{tag}>' + escape(str(v)) + f'</{tag}>' for v in values) + '</tr>'
    return (f'<div class="scroll" tabindex="0" aria-label="ตาราง {name} เลื่อนแนวนอนได้">'
            f'<table id="{name}"><thead>' + row(headings, 'th') + '</thead><tbody>'
            + ''.join(row(r, 'td') for r in rows) + '</tbody></table></div>')


def markdown_table(headings, rows):
    return '\n'.join('| ' + ' | '.join(map(str, r)) + ' |' for r in
                     [headings, ['---'] * len(headings), *rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=ROOT/'docs/reports/vibe-kronos-2026')
    out = parser.parse_args().directory
    read = lambda name: json.loads((out/name).read_text())
    card = read('run-card.json')
    runtime = read('runtime-validation.json')
    audit = read('validation.json')
    ledgers = json.loads(gzip.decompress((out/'ledgers.json.gz').read_bytes()))
    cases = card['cases']
    base = cases['proposal-base']['metrics']
    stress = cases['proposal-double_cost']['metrics']
    old = cases['baseline-base']['metrics']
    policy = card['proposal']
    assert policy == dict(min_forecast_return=.01, min_hold_sessions=10,
                          trend_filter='sma60', switch_margin=0.)
    assert runtime['status'] == 'completed' and not card['goal_pass']

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    import numpy as np

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10})
    fig, axes = plt.subplots(2, 1, figsize=(12, 8.5), layout='constrained')
    styles = {
        'baseline-base': ('#8b9398', '-', 'Kronos baseline'),
        'proposal-base': ('#17646c', '-', 'Vibe proposal'),
        'baseline-double_cost': ('#8b9398', '--', 'Baseline, double costs'),
        'proposal-double_cost': ('#17646c', '--', 'Proposal, double costs'),
    }
    for name, (color, style, label) in styles.items():
        daily = [p for p in ledgers[name]['trace'] if p['phase'] == 'close_after_settlement']
        assert len(daily) == 209
        dates = [datetime.fromtimestamp(p['t'], timezone.utc) for p in daily]
        axes[0].plot(dates, [p['equity'] for p in daily], color=color, ls=style,
                     lw=1.8, label=label)
    months = cases['proposal-base']['monthly']
    axes[0].plot([datetime(2026, 1, 1)] + [datetime(2026, i, 28) for i in range(1, 11)],
                 [10_000_000 + 250_000*i for i in range(11)], color='#ac6748', ls=':',
                 lw=1.5, label='Cumulative 250k/month target; no withdrawals')
    axes[0].set_title('Vibe + Kronos | THB 10m | Jan–Oct 2026 diagnostic', loc='left', fontweight='bold')
    axes[0].set_ylabel('Portfolio equity (THB)')
    axes[0].yaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x/1e6:.1f}m'))
    axes[0].legend(loc='upper left', fontsize=8, ncol=2)
    x = np.arange(10)
    for shift, name, color, label in ((-.18, 'proposal-base', '#17646c', 'Proposal, base costs'),
                                     (.18, 'proposal-double_cost', '#a8c1bc', 'Proposal, double costs')):
        axes[1].bar(x+shift, [m['pnl'] for m in cases[name]['monthly']], width=.35,
                    color=color, label=label)
    axes[1].axhline(250_000, color='#ac6748', ls=':', label='250k monthly target')
    axes[1].axhline(0, color='#6d7775', lw=.8)
    axes[1].set_xticks(x, [m['month'][5:] for m in months])
    axes[1].set_xlabel('2026 month')
    axes[1].set_ylabel('Realized net profit (THB)')
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x/1000:,.0f}k'))
    axes[1].set_title('Only 2 of 10 months reach the target at either cost level', loc='left')
    axes[1].legend(fontsize=8)
    for ax in axes:
        ax.spines[['top', 'right']].set_visible(False)
        ax.grid(axis='y', alpha=.15)
        ax.set_axisbelow(True)
    fig.savefig(out/'comparison.png', dpi=160)
    plt.close(fig)

    headings = ['กรณี', 'กำไรรวม ฿', 'เฉลี่ย/เดือน ฿', 'ถึงเป้า', 'Adverse DD ฿', 'กรอบย้อนหลัง']
    rows = []
    for name, label in LABELS.items():
        m = cases[name]['metrics']
        rows.append([label, money(m['pnl']), money(m['average_monthly']),
                     f"{m['hits']}/{m['months']}", money(m['adverse_dd']),
                     'ผ่าน' if m['risk_pass'] else 'เกิน 1 ล้าน'])
    monthly_heads = ['เดือน'] + list(LABELS.values())
    monthly_rows = [[m['month']] + [money(cases[k]['monthly'][i]['pnl']) for k in LABELS]
                    for i, m in enumerate(months)]
    cost_heads = ['กรณี', 'ค่าธรรมเนียม ฿', 'Slippage ฿', 'ค่าเดินระบบ ฿', 'วันที่ลงทุน / 209']
    cost_rows = [[label] + [money(cases[k]['metrics'][s]) for s in ('fees', 'slippage', 'opex')]
                 + [cases[k]['metrics']['invested_sessions']] for k, label in LABELS.items()]
    gap_heads = ['ETF ลดทันที', 'DD กฎใหม่ / ต้นทุนปกติ ฿', 'DD กฎใหม่ / ต้นทุนเท่าตัว ฿']
    gap_rows = [[drop+'%'] + [money(cases[k]['gap_stress'][drop]['loss_thb'])
                             for k in ('proposal-base', 'proposal-double_cost')]
                for drop in ('10', '20', '50', '100')]
    responsibilities = {
        'macro': 'อ่าน price proxies ณ 31 ธ.ค. 2025; ไม่มี GDP/CPI vintage',
        'catalyst': 'ระบุว่าไม่มีคลังข่าวย้อนหลัง จึงไม่อ้าง catalyst',
        'quant': 'เสนอและตรึงกฎหนึ่งชุดก่อนเห็นผลใหม่',
        'risk': 'ทบทวนกฎ ต้นทุน และข้อจำกัด; เปลี่ยนเพดานไม่ได้',
        'pm': 'สั่ง backtest ผ่าน MCP แล้วสรุปผล',
    }
    role_rows = [[t['agent'].upper(), responsibilities[t['agent']], t['iterations'], t['status']]
                 for t in runtime['tasks']]
    role_heads = ['บทบาท', 'สิ่งที่ทำจริง', 'Iterations', 'สถานะ']
    checks = audit['checks']
    counts = {k: sum(c[k] for c in checks.values()) for k in ('events', 'marks', 'decisions')}
    saved_cost = old['fees'] + old['slippage'] - base['fees'] - base['slippage']
    links = '''<a href="README.md">สรุปบน GitHub</a> · <a href="../../vibe-kronos-integration.md">ติดตั้งและหลักการทำงาน</a> · <a href="../../vibe-kronos-protocol.md">กติกาที่ตรึงก่อนรัน</a> · <a href="run-card.json">Run Card</a> · <a href="proposal.json">ข้อเสนอที่ตรึง</a> · <a href="evidence.json">ข้อมูลที่ให้ทีม</a> · <a href="ledgers.json.gz">บัญชีทั้งหมด</a> · <a href="runtime-validation.json">ผล runtime</a> · <a href="validation.json">ตรวจบัญชี</a> · <a href="tool-trace.jsonl">Tool traces</a> · <a href="narrative-review.json">ตรวจข้อความเอเจนต์</a> · <a href="EVIDENCE.md">หลักฐานการทดสอบ</a>'''
    html = f'''<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ผลทดลอง Vibe-Trading + Kronos</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6f4ef;color:#233533;font:16px/1.8 system-ui,sans-serif}}main{{max-width:1160px;margin:auto;padding:40px 28px 64px}}h1{{font-size:clamp(28px,4vw,42px);line-height:1.35;margin:16px 0 24px}}h2{{font-size:23px;margin:36px 0 14px}}.kicker{{font-size:12px;letter-spacing:.07em;color:#65776f}}.finding{{background:#fff;border-left:5px solid #ac6748;padding:20px 24px}}.finding strong{{font-size:22px}}.flow{{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;margin:28px 0}}.flow div{{border-top:2px solid #17646c;padding-top:12px}}.flow b{{display:block}}.scroll{{overflow:auto;background:#fff;border:1px solid #d4ddd6}}table{{border-collapse:collapse;width:100%;min-width:850px;font-size:14px}}th,td{{padding:12px 14px;text-align:right;border-bottom:1px solid #e1e6df;vertical-align:top}}th{{background:#e8eee8}}th:first-child,td:first-child{{text-align:left;min-width:175px}}#roles td:nth-child(2){{text-align:left;min-width:340px}}img{{display:block;width:100%;height:auto;background:#fff}}a{{color:#17646c}}code{{font-size:14px;overflow-wrap:anywhere}}.note{{color:#586a62}}.scroll:focus-visible,a:focus-visible{{outline:3px solid #ac6748;outline-offset:3px}}@media(max-width:700px){{main{{padding:24px 15px 48px}}.flow{{grid-template-columns:1fr 1fr;gap:18px}}.finding{{padding:16px}}}}
</style></head><body><main><div class="kicker">QUANT DREAM TEAM · LOCAL AGENT RESEARCH · 03 NOV 2026</div>
<h1>ให้ Vibe-Trading วิจัยร่วมกับ Kronos<br>รันทีมจริง แล้ววัดผลด้วยบัญชีเทรด</h1>
<div class="finding"><strong>ทีมทำงานครบ — เป้ากำไรยังไม่ผ่าน</strong><p>กฎใหม่กำไรรวม {money(base['pnl'])} บาทใน 10 เดือน เฉลี่ย {money(base['average_monthly'])} บาท/เดือน ถึงเป้า 250,000 บาทเพียง 2/10 เดือน เมื่อเพิ่มต้นทุนซื้อขายเป็นสองเท่า เหลือเฉลี่ย {money(stress['average_monthly'])} บาท/เดือน ผลนี้ช่วยลด drawdown ย้อนหลัง แต่กำไรต้นทุนปกติต่ำกว่ากฎเดิม</p></div>
<div class="flow"><div><b>01 · Route</b>ใช้ preset ของโครงการ จัด 5 บทบาทด้วย Qwen ในเครื่อง</div><div><b>02 · Ground</b>ราคาและ forecast ที่ตรวจ hash พร้อมระบุข้อมูลที่ขาด</div><div><b>03 · Test</b>ตรึงกฎหนึ่งชุด เปรียบเทียบ 4 บัญชีและตรวจต้นทุน</div><div><b>04 · Deliver</b>Run Card บัญชี กราฟ และข้อความดิบของทุกบทบาท</div></div>
<p>ทุนเริ่ม 10 ล้านบาทแยกต่อกรณี กำไรมาจากผลตอบแทน ETF ที่ถือ: SPY, QQQ, GLD, TLT หรือ DBC เลือกครั้งละหนึ่งตัวหรือเงินสด จำกัดสัดส่วนหลังซื้อขาย 50% ไม่มี leverage และไม่มีการบวกกำไรข้ามบัญชี</p>
<a href="comparison.png"><img src="comparison.png" alt="กราฟมูลค่าพอร์ตสี่กรณีและกำไรรายเดือนของกฎ Vibe ที่ต้นทุนปกติและเท่าตัว เทียบเป้า 250000 บาท"></a>
<p class="note">เส้นเป้าหมายสะสมแสดงกำไร 250,000 บาทต่อเดือนเพื่อเทียบขนาดเท่านั้น การจำลองนี้ไม่ได้ถอนเงิน 250,000 บาทออกจากบัญชี</p>
<h2>ผลเทียบกับ Kronos เดิม</h2>{table('cases', headings, rows)}
<p>Adverse DD รวมการประเมินที่ราคาต่ำสุดของแท่งและต้นทุนปิด ตามวิธีเดิม กรอบย้อนหลังต้องผ่านทั้ง 1 ล้านบาทและ 10% ทุกแถวใช้ราคา/forecasts ชุดเดียวกัน บัญชีเดิมสร้างใหม่แล้วได้กำไรและผลรายเดือนตรงกับรายงาน Kronos เดิมทุกค่า</p>
<h2>กฎที่ Quant Agent เสนอ</h2><p>Kronos ต้องพยากรณ์ผลตอบแทน 5 sessions เกิน 1% และราคาปิดล่าสุดสูงกว่า SMA60 เลือก ETF ที่ forecast สูงสุด ตรวจสัญญาณตามตารางเดิม เมื่อสินทรัพย์เดิมยังผ่านเกณฑ์จะรออย่างน้อย 10 sessions ก่อนสลับไปตัวอื่น แต่ถ้าไม่ผ่านเกณฑ์หรือเกิด risk exit สามารถออกก่อนครบได้</p>
<p>ตัวนับ 10 sessions อิงวันที่เปลี่ยนเป้าหมายของแผน ไม่ใช่อายุทุกคำสั่งซื้อ และไม่เริ่มใหม่เพราะการปิดสถานะสิ้นเดือนหรือหยุดพักความเสี่ยง ไม่มี switch margin เพิ่ม และไม่มีการเปลี่ยนพารามิเตอร์หลังเห็นผลรอบนี้</p>
<h2>กำไรที่รับรู้จริงในบัญชีจำลองแต่ละเดือน</h2>{table('monthly', monthly_heads, monthly_rows)}
<p>ผล ม.ค.–ต.ค. 2026 เป็นข้อมูลที่เคยเห็นแล้วทั้งหมด รวมถึงใช้ผลเดิมเป็นข้อมูลให้ Quant เสนอกฎ จึงเป็น diagnostic ไม่ใช่ unseen test เอเจนต์เสนอกฎครั้งเดียว แล้วโปรแกรม replay กฎจากแท่งที่ปิดแล้ว ไม่ใช่เอเจนต์ห้าตัวตัดสินใจใหม่ทุกวันในอดีต</p>
<h2>ลดต้นทุนได้ แต่รายได้ไม่ได้เพิ่มตาม</h2>{table('costs', cost_heads, cost_rows)}
<p>ต้นทุนปกติลด fee + slippage รวม {money(saved_cost)} บาท และจำนวนวันที่ถือ ETF ลดจาก {old['invested_sessions']} เป็น {base['invested_sessions']} วัน แต่กำไรลดลง {money(old['pnl']-base['pnl'])} บาทด้วย เมื่อคิดต้นทุนเท่าตัว กฎเดิมแตะ hard halt ขณะที่กฎใหม่ไม่แตะในประวัติชุดนี้ ความต่างนี้ยังไม่ยืนยันว่าจะทนตลาดใหม่ได้</p>
<h2>ถ้าราคากระโดดลงก่อนขายได้</h2>{table('gaps', gap_heads, gap_rows)}
<p>สมมติให้ ETF ที่ถือ ณแต่ละจุดปรับขนาดลดทันที แล้วขายด้วย fee/slippage เดิม ตารางแสดงการลดลงจากจุดสูงสุดที่มากที่สุด ไม่ใช่กำไรขาดทุนเพิ่มที่นำไปบวกกับผล 10 เดือน ไม่ใช่การประมาณโอกาสเกิด และไม่ใช่ full-path crisis backtest แม้ shock 10% กรณีกฎใหม่ต้นทุนปกติก็มี DD เกิน 1 ล้านบาท จึงใช้ stop เป็นคำรับประกันเพดานขาดทุนไม่ได้</p>
<h2>เอเจนต์ทำอะไรจริงบ้าง</h2>{table('roles', role_heads, role_rows)}
<p>ใช้ upstream SwarmRuntime, worker, ChatLLM และ MCP จริง ใช้เวลา {runtime['seconds']:.2f} วินาที รวม {sum(t['iterations'] for t in runtime['tasks'])} iterations / 6 tool calls และ input {runtime['total_input_tokens']:,} / output {runtime['total_output_tokens']:,} tokens ตาม runtime ทุกบทบาทใช้ <code>qwen2.5:7b</code> เดียวกันผ่าน Ollama local จึงไม่ใช่ห้าโมเดลอิสระ ไม่มี paid inference API และไม่ส่งคำสั่งเงินจริง</p>
<p>รอบนี้นำ 245 forecasts ที่ Kronos-small สร้างจริงในงานก่อนกลับมาใช้ ไม่สร้าง forecasts ใหม่ ไม่ fine-tune และไม่ใช่การทดสอบ Web UI/Electron, ทุกตลาด, Shadow Account หรือการเชื่อม Hummingbot ของ Vibe-Trading</p>
<h2>ตรวจข้อความ AI แยกจากตัวเลข</h2><p>ตัวเลขรายงานหลักมาจาก ledger โดยตรง ตรวจซ้ำ {counts['events']:,} events, {counts['marks']:,} จุดประเมินพอร์ต และ {counts['decisions']:,} การปรับขนาด ข้อความดิบของเอเจนต์ยังมีจุดต้องแก้: Macro เรียก snapshot สิ้นปี 2025 ว่า “current”, Quant อธิบาย 10 sessions ราวกับเป็นขั้นต่ำการถือทุกครั้ง และ PM ไม่ย้ำว่าเป็นข้อมูลที่เคยเห็นแล้ว/ไม่ใช่ live พร้อมปัดกำไรเดิมคลาดเคลื่อน 0.01 บาท</p>
<p>เก็บข้อความดิบครบและบันทึกข้อแก้ไว้ใน narrative review ไม่แทนที่ข้อความให้ดูเหมือนเอเจนต์ตอบถูกทั้งหมด Catalyst ระบุข้อมูลข่าวไม่พร้อมตามหลักฐาน ดังนั้นผล “completed” หมายถึงกระบวนการรันครบ ไม่ใช่การรับรองความถูกต้องของคำอธิบายทุกประโยค</p>
<h2>สมมติฐานและขอบเขต</h2><p>Fee/slippage อย่างละ 0.05% ต่อขา; stress อย่างละ 0.10%; ค่าเดินระบบ 5,000 บาท/เดือน; FX คงที่ 35 บาท/USD ราคาเป็น adjusted total-return units ไม่ใช่บัญชีหุ้น/ปันผลจริงของ broker ไม่มีภาษี, FX จริง, order-book impact, default, downtime, settlement หรือการถอนใช้ ยังไม่มีผล forward paper บนข้อมูลใหม่ และไม่อ้างว่า Kronos/LLM ไม่เคยเห็นข้อมูลช่วงทดสอบ</p>
<p>{links}</p></main></body></html>'''
    (out/'index.html').write_text(html)
    summaries = []
    for path in sorted((out/'swarm').rglob('summary.md')):
        summaries.append(f'- [{path.parts[-3]}]({path.relative_to(out).as_posix()})')
    md = f'''# Vibe-Trading + Kronos: ทดลองทีมวิจัยจริงใน Quant

**ยังไม่ผ่านเป้ากำไร 250,000 บาททุกเดือน** ทีมรันครบ 5 บทบาท กฎที่เสนอช่วยลด drawdown/cost ในประวัติ แต่ลดกำไรต้นทุนปกติด้วย ข้อมูล ม.ค.–ต.ค. 2026 เคยเห็นแล้วทั้งหมด เป็น diagnostic ไม่ใช่ unseen/forward paper หรือผลเงินจริง

![Equity และกำไรรายเดือน](comparison.png)

{markdown_table(headings, rows)}

ทุนเริ่ม 10 ล้านบาทต่อแถวแยกบัญชี ไม่บวกกำไรข้ามแถว ไม่ถอนใช้ ไม่ annualize 10 เดือนเป็นหนึ่งปี

## กฎที่ตรึง

Forecast 5 sessions >1%, previous close >SMA60, top-1 ETF, 50% exposure cap, switch margin 0. รอ 10 sessions ก่อนเปลี่ยนจากเป้าหมายที่ยังผ่านเกณฑ์ แต่ signal invalidation/risk exit ออกก่อนครบได้ ตัวนับอิงแผน ไม่ reset เมื่อปิดสิ้นเดือนหรือพักความเสี่ยง

{markdown_table(monthly_heads, monthly_rows)}

## ต้นทุนและ gap stress

{markdown_table(cost_heads, cost_rows)}

{markdown_table(gap_heads, gap_rows)}

Gap stress เป็น snapshot shock ต่อ ETF ที่ถือ แล้วหาการลดลงจาก peak สูงสุด ไม่ใช่ P&L เพิ่ม ไม่ใช่ความน่าจะเป็น/ผล crisis path แม้ shock 10% ก็ทะลุกรอบ 1 ล้านบาทได้ จึงไม่รับประกันเงินต้นหรือเพดานขาดทุน

## ขอบเขตการทำงานจริง

{markdown_table(role_heads, role_rows)}

Run `{runtime['run_id']}` ใช้ {runtime['seconds']:.2f} วินาที, 11 iterations, 6 MCP calls, input {runtime['total_input_tokens']:,} / output {runtime['total_output_tokens']:,} tokens ที่ runtime รายงาน ใช้ Qwen 2.5 7B เดียวกันทั้งห้าบทบาทผ่าน local Ollama ไม่ใช่ห้าโมเดลอิสระ ไม่ใช้ paid LLM API

ใช้ Kronos forecasts จริงที่เก็บไว้ 245 ชุด ไม่เรียกโมเดลสร้างใหม่ ไม่ได้ติดตั้ง/ทดสอบทั้ง Web UI, Electron, Shadow Account, ทุกตลาด หรือ Hummingbot adapter ของ upstream

ตรวจบัญชีอิสระ {counts['events']} events / {counts['marks']} marks / {counts['decisions']} sizing decisions; ผล baseline ตรงกับงาน Kronos เดิมทุกค่า ไม่มี mock LLM ในรอบนี้ แต่ข้อความ AI ยังมีความคลาดเคลื่อนที่บันทึกไว้ใน [narrative-review.json](narrative-review.json) ตัวเลขหลักมาจากบัญชี

ข้อความดิบของเอเจนต์:

{chr(10).join(summaries)}

Fee/slippage base อย่างละ 0.05% ต่อขา, stress อย่างละ 0.10%, opex 5,000 บาท/เดือน, FX 35. ใช้ adjusted total-return units ไม่มีภาษี/FX จริง/order-book impact/default/downtime/settlement/withdrawal สมมติฐานหนึ่งชุดนี้ถูกเสนอจากข้อมูลที่เคยเห็น ไม่ใช่หลักฐานว่าชนะตลาดใหม่

## ตรวจและสร้างรายงานซ้ำ

ต้องมี cache ราคาที่ hash ตรงกับงาน Kronos เดิม; Git ไม่รวม cache เต็มชุด การสร้างกราฟใช้ `.venv` ที่มี matplotlib

```sh
.venv-vibe/bin/python scripts/run_vibe_research.py --phase validate
.venv/bin/python scripts/render_vibe_report.py
.venv/bin/python tests/test_vibe_report_browser.py
```

[คู่มือติดตั้ง/หลักการทำงาน](../../vibe-kronos-integration.md) · [กติกา](../../vibe-kronos-protocol.md) · [Run Card](run-card.json) · [Proposal](proposal.json) · [หลักฐาน](EVIDENCE.md)
'''
    (out/'README.md').write_text(md)
    print(json.dumps(dict(report=str(out/'index.html'), goal_pass=card['goal_pass'], checks=counts)))


if __name__ == '__main__':
    main()
