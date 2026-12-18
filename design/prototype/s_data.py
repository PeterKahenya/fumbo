# Data tables catalogue and one table (Exchange rates) with views, paged rows and provenance.
import json
from lib import *
from charts import *
from s_home import ROLE_PROP, ROLE_EXPR, delta

def spark_d(vals, w=120, h=30):
    lo, hi = min(vals), max(vals)
    if hi == lo: hi = lo + 1
    pts = [(i / (len(vals) - 1) * w, 2 + (1 - (v - lo) / (hi - lo)) * (h - 4)) for i, v in enumerate(vals)]
    return 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in pts)

CAT = [
    ('Exchange rates', 'Daily indicative rates of the Kenya shilling against 14 currencies: buying, selling and mean.', '18,204', 7, '11 Dec', 'CBK weekly bulletin', USD[-30:], False, True),
    ('Interbank rates', 'The average rate banks charge each other overnight, with volumes traded.', '2,611', 4, '11 Dec', 'CBK weekly bulletin', walk(71, 30, 9.1, 0.05), False, True),
    ('Treasury bill auctions', 'Results of weekly 91, 182 and 364-day Treasury bill auctions: offered, received, accepted and rates.', '1,248', 9, '11 Dec', 'CBK weekly bulletin', T91[-30:], False, True),
    ('Treasury bond auctions', 'Every Treasury bond auction since 2010: tenor, coupon, amounts and the average yield.', '386', 11, '16 Dec', 'Treasury bond auctions', walk(72, 30, 14.1, 0.12), False, True),
    ('Consumer price index', 'Monthly consumer price index by division, with month-on-month and year-on-year inflation.', '1,920', 6, '18 Dec', 'KNBS CPI release', CPI, False, True),
    ('Fuel pump prices', 'Maximum retail prices of super petrol, diesel and kerosene in 30 towns, set by EPRA each month.', '4,032', 6, '14 Dec', 'EPRA pump prices', FUEL, False, True),
    ('NSE daily prices', 'Daily closing values of NSE indices and the most traded shares.', '6,410', 8, '17 Dec', 'NSE daily prices', NASI[-30:], False, True),
    ('Diaspora remittances', 'Money sent home by Kenyans abroad, by month and by source region, in US dollars.', '288', 5, '17 Dec', 'Diaspora remittances', REMIT, False, True),
    ('Domestic debt', 'Government domestic debt by instrument and by holder, weekly.', '512', 7, '11 Dec', 'CBK weekly bulletin', walk(73, 30, 6.2, 0.02, 0.006), True, False),
    ('Mobile money transactions', 'Monthly number and value of mobile money transactions, agents and accounts.', '214', 5, '11 Dec', 'CBK weekly bulletin', walk(74, 30, 700, 9, 1.5), True, False),
]
SOURCES = ['All sources', 'CBK weekly bulletin', 'KNBS CPI release', 'EPRA pump prices', 'NSE daily prices', 'Diaspora remittances', 'Treasury bond auctions']

def catalogue():
    chips = ''
    for i, s in enumerate(SOURCES):
        chips += f'<button type="button" onClick="{{{{s{i}.pick}}}}" aria-pressed="{{{{s{i}.on}}}}" style="padding: 5px 10px; border-radius: 2px; font-size: 13px; border: 1px solid {{{{s{i}.bd}}}}; background: {{{{s{i}.bg}}}}; color: {{{{s{i}.fg}}}}; white-space: nowrap">{s}</button>'
    grid = f'''<sc-if value="{{{{isGrid}}}}" hint-placeholder-val="{{{{ true }}}}"><div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px">
<sc-for list="{{{{tables}}}}" as="t" hint-placeholder-count="9">
<a href="Table.dc.html" class="card-a fu" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 16px; display: flex; flex-direction: column; gap: 10px; min-width: 0; animation-delay: {{{{t.delay}}}}">
<div style="display: flex; justify-content: space-between; gap: 10px; align-items: flex-start"><span style="display: inline-flex; gap: 8px; align-items: center; font-weight: 600">{ic('table', 15, '#B4B4B4')}{{{{t.name}}}}</span>
<sc-if value="{{{{t.hiddenBadge}}}}" hint-placeholder-val="{{{{ false }}}}"><span style="display: inline-flex; gap: 5px; align-items: center; font-size: 11px; color: #B4B4B4; border: 1px solid #262626; border-radius: 2px; padding: 1px 6px; white-space: nowrap">{ic('eyeoff', 11)}Hidden from explorers</span></sc-if></div>
<div style="font-size: 13px; color: #B4B4B4; min-height: 39px">{{{{t.desc}}}}</div>
<div style="font-size: 12px; color: #8A8A8A; display: flex; gap: 6px; align-items: center; margin-top: -4px">{ic('runs', 12)}Filled by {{{{t.src}}}}</div>
<svg viewBox="0 0 120 30" preserveAspectRatio="none" aria-hidden="true" style="width: 100%; height: 34px; display: block; overflow: visible"><path d="{{{{t.d}}}}" fill="none" stroke="#338ced" stroke-width="1.5" vector-effect="non-scaling-stroke"></path></svg>
<div style="display: flex; gap: 12px; font-size: 12px; color: #8A8A8A; border-top: 1px solid #262626; padding-top: 10px; white-space: nowrap"><span><span class="num" style="color: #EFEFEF">{{{{t.rows}}}}</span> rows</span><span><span class="num" style="color: #EFEFEF">{{{{t.cols}}}}</span> columns</span><span style="margin-left: auto">Updated {{{{t.upd}}}}</span></div>
</a>
</sc-for></div></sc-if>'''
    lst = f'''<sc-if value="{{{{isList}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="overflow-x: auto"><table class="t" style="min-width: 900px"><thead><tr><th scope="col" style="width: 22%">Table</th><th scope="col" style="width: 40%">What it holds</th><th scope="col" style="width: 10%; text-align: right">Rows</th><th scope="col" style="width: 12%">Updated</th><th scope="col" style="width: 16%">Filled by</th></tr></thead><tbody>
<sc-for list="{{{{tables}}}}" as="t" hint-placeholder-count="9"><tr><th scope="row"><a href="Table.dc.html" class="lnk" style="font-weight: 500">{{{{t.name}}}}</a></th><td style="white-space: normal; color: #B4B4B4">{{{{t.desc}}}}</td><td class="num" style="text-align: right">{{{{t.rows}}}}</td><td style="color: #B4B4B4">{{{{t.upd}}}}</td><td style="color: #8A8A8A">{{{{t.src}}}}</td></tr></sc-for>
</tbody></table></div></div></sc-if>'''
    viewbtns = f'''<div role="group" aria-label="View" style="display: flex; gap: 2px; padding: 3px; background: #121212; border: 1px solid #262626; border-radius: 2px">
<button type="button" onClick="{{{{vGrid}}}}" aria-pressed="{{{{gridOn}}}}" aria-label="Show as cards" style="padding: 5px 7px; border: 0; border-radius: 2px; background: {{{{gridBg}}}}; color: #EFEFEF; display: grid">{ic('grid', 14)}</button>
<button type="button" onClick="{{{{vList}}}}" aria-pressed="{{{{listOn}}}}" aria-label="Show as a list" style="padding: 5px 7px; border: 0; border-radius: 2px; background: {{{{listBg}}}}; color: #EFEFEF; display: grid">{ic('tasks', 14)}</button></div>'''
    body = f'''{h1('Data tables', 'Everything stored that you can see. Descriptions are written by the agent and kept up to date as tables change.', viewbtns)}
<div class="fu d1" style="display: flex; gap: 12px; flex-wrap: wrap; align-items: center">
<label style="display: flex; align-items: center; gap: 8px; background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 7px 10px; color: #8A8A8A; width: 340px; max-width: 100%; box-sizing: border-box">{ic('search', 15)}<input value="{{{{q.v}}}}" onChange="{{{{q.set}}}}" aria-label="Search data tables" placeholder="Search by name or what it holds" style="background: transparent; border: 0; outline: 0; color: #EFEFEF; width: 100%; padding: 0"></label>
<div style="display: flex; gap: 6px; flex-wrap: wrap">{chips}</div>
</div>
<div class="fu d2" style="display: flex; justify-content: space-between; font-size: 13px; color: #8A8A8A; flex-wrap: wrap; gap: 8px"><span>{{{{countLine}}}}</span><sc-if value="{{{{isExplorer}}}}" hint-placeholder-val="{{{{ false }}}}"><span>Need another table? Ask an admin for access.</span></sc-if><sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}"><a href="Access.dc.html" class="lnk" style="color: #B4B4B4">2 tables are hidden from some explorers · Manage access</a></sc-if></div>
{grid}{lst}
<sc-if value="{{{{none}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="padding: 40px; text-align: center; color: #8A8A8A; border: 1px dashed #262626; border-radius: 4px">No tables match “{{{{q.v}}}}”. Try a word from the description, like “rates” or “prices”.</div></sc-if>'''
    data = json.dumps([dict(name=a, desc=b, rows=c, cols=d, upd=e, src=f, d=spark_d(g), hidden=h, explorer=i) for a, b, c, d, e, f, g, h, i in CAT], ensure_ascii=False)
    vals = f'''    const T = {data};
    const ex = ({ROLE_EXPR}) === 'Explorer';
    v.isExplorer = ex;
    const S = {json.dumps(SOURCES)};
    const src = st.src || 0;
    S.forEach((s, i) => {{ const on = i === src; v['s' + i] = {{ on: on ? 'true' : 'false', bd: on ? '#EFEFEF' : '#262626', bg: on ? '#EFEFEF' : '#171717', fg: on ? '#0B0B0B' : '#B4B4B4', pick: () => this.setState({{ src: i }}) }}; }});
    v.q = this.fld('q', '');
    const q = (v.q.v || '').toLowerCase().trim();
    const vis = T.filter(t => !ex || t.explorer);
    v.tables = vis.filter(t => (src === 0 || t.src === S[src]) && (!q || (t.name + ' ' + t.desc).toLowerCase().includes(q))).map((t, i) => Object.assign({{}}, t, {{ hiddenBadge: !ex && t.hidden, delay: (i * 0.04).toFixed(2) + 's' }}));
    v.none = v.tables.length === 0;
    v.countLine = (ex ? 'You can see ' + vis.length + ' of ' + T.length + ' tables' : T.length + ' tables · 33,825 rows') + (q || src ? ' · ' + v.tables.length + ' shown' : '');
    const g = (st.view || 'grid') === 'grid';
    v.isGrid = g; v.isList = !g; v.gridOn = g ? 'true' : 'false'; v.listOn = g ? 'false' : 'true'; v.gridBg = g ? '#262626' : 'transparent'; v.listBg = g ? 'transparent' : '#262626';
    v.vGrid = () => this.setState({{ view: 'grid' }}); v.vList = () => this.setState({{ view: 'list' }});'''
    page('Catalogue.dc.html', 'Fumbo · Data tables', shell('data', ['Data tables'], body), js_vals=vals, props=ROLE_PROP, role_expr=ROLE_EXPR, preview_h=1050)

# ---------------------------------------------------------------- one table
CURR = [('US dollar', 129.2875, 0.007), ('Sterling pound', 172.9012, 0.06), ('Euro', 151.3740, 0.03), ('Japanese yen, per 100', 83.1145, 0.02),
        ('Swiss franc', 161.4207, 0.05), ('Canadian dollar', 93.8811, 0.02), ('UAE dirham', 35.2034, 0.002), ('Chinese yuan', 18.0712, 0.004),
        ('Indian rupee', 1.5081, 0.0004), ('South African rand', 7.1402, 0.003), ('Uganda shilling', 28.4455, 0.01), ('Tanzania shilling', 19.2108, 0.01),
        ('Rwanda franc', 11.0392, 0.004), ('Burundi franc', 22.9047, 0.008)]

def table_page():
    import random
    r = random.Random(5)
    rows = []
    for di, day in enumerate(['11 Dec 2026', '10 Dec 2026', '9 Dec 2026']):
        for ci, (c, m, sp) in enumerate(CURR):
            mean = m * (1 + r.gauss(0, 0.0004) * di)
            spread = m * 0.0006
            rev = di == 0 and ci < 4
            if rev:
                mean = {0: 129.3100, 1: 172.9644, 2: 151.4022, 3: 83.0911}[ci]
            rows.append(dict(date=day, cur=c, buy=f'{mean - spread:,.4f}', sell=f'{mean + spread:,.4f}', mean=f'{mean:,.4f}', rev=rev,
                             doc=f'CBK Weekly Bulletin — {"11" if di == 0 else "11"} December 2026', run='147', stored='11 Dec 2026, 15:30', page='2'))
    rows = rows[:36]
    usd, usdD = line_chart('cx0', WEEK_LABELS, [('US dollar', BLUE, USD)], H=210, dp=2, area=True, xlabels=[0, 13, 26, 39, 51])
    gbp_s = [v * 1.3378 + (i % 7 - 3) * 0.05 for i, v in enumerate(walk(81, 52, 129.4, 0.07, 0.003, rev=0.05))]
    eur_s = [v * 1.1712 + (i % 5 - 2) * 0.04 for i, v in enumerate(walk(82, 52, 129.3, 0.06, 0.002, rev=0.05))]
    gbp, gbpD = line_chart('cx1', WEEK_LABELS, [('Sterling pound', BLUE, gbp_s)], H=210, dp=2, area=True, xlabels=[0, 13, 26, 39, 51])
    eur, eurD = line_chart('cx2', WEEK_LABELS, [('Euro', BLUE, eur_s)], H=210, dp=2, area=True, xlabels=[0, 13, 26, 39, 51])
    ib, ibD = line_chart('cib', WEEK_LABELS, [('Interbank rate', BLUE, walk(71, 52, 9.1, 0.05))], H=90, dp=2, unit='%', xlabels=[0, 51])
    tb, tbD = line_chart('ctb', WEEK_LABELS, [('91-day', BLUE, T91), ('364-day', ORANGE, T364)], H=90, dp=2, unit='%', xlabels=[0, 51], legend=False)
    # week-on-week change, diverging bars
    wow = [('US dollar', -0.05), ('Sterling pound', 0.21), ('Euro', 0.12), ('Japanese yen', 0.34), ('Swiss franc', 0.18), ('Chinese yuan', -0.02), ('South African rand', -0.41), ('Uganda shilling', 0.07)]
    mx = 0.5
    wrows = ''
    for n, d in wow:
        w = abs(d) / mx * 50
        bar = f'<span class="growx" style="position: absolute; top: 3px; bottom: 3px; {"left: 50%" if d > 0 else "right: 50%"}; width: {w:.1f}%; background: {"#338ced" if d > 0 else "#eb6263"}; border-radius: {"0 2px 2px 0" if d > 0 else "2px 0 0 2px"}; transform-origin: {"0" if d > 0 else "100%"} 50%"></span>'
        wrows += f'<div style="display: grid; grid-template-columns: 130px minmax(0, 1fr) 56px; gap: 10px; align-items: center; font-size: 12px"><span style="color: #B4B4B4">{n}</span><span style="position: relative; height: 18px"><span style="position: absolute; left: 50%; top: 0; bottom: 0; width: 1px; background: #474747"></span>{bar}</span><span class="num" style="text-align: right">{"+" if d > 0 else "−"}{abs(d):.2f}%</span></div>'
    kpis = ''
    for i, (n, v, dt, up) in enumerate([('US dollar', '129.31', '0.02', False), ('Sterling pound', '172.96', '0.36', True), ('Euro', '151.40', '0.18', True), ('Japanese yen, per 100', '83.09', '0.28', True)]):
        kpis += f'<div class="fu d{i + 1}" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px"><div style="font-size: 12px; color: #B4B4B4">{n}</div><div style="display: flex; gap: 8px; align-items: baseline"><span class="num" style="font-size: 22px; font-weight: 500">{v}</span>{delta(dt + " w/w", up)}</div><div style="font-size: 11px; color: #8A8A8A">KES, mean rate · 11 Dec</div></div>'
    curchips = ''.join(f'<button type="button" onClick="{{{{cc{i}.pick}}}}" aria-pressed="{{{{cc{i}.on}}}}" style="padding: 4px 10px; border-radius: 2px; font-size: 12px; border: 1px solid {{{{cc{i}.bd}}}}; background: {{{{cc{i}.bg}}}}; color: {{{{cc{i}.fg}}}}">{n}</button>' for i, n in enumerate(['US dollar', 'Sterling pound', 'Euro']))
    overview = f'''<sc-if value="{{{{tab0}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fade" style="display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; gap: 8px; align-items: center; font-size: 12px; color: #8A8A8A">{mark(13, '#8A8A8A')}Fumbo picked these views for the data in this table. Change them on a dashboard.</div>
<div style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px">{kpis}</div>
<div style="display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); gap: 12px">
{card(f"""<div style="display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 14px"><div><div style="font-weight: 500">Mean rate, last 52 weeks</div><div style="font-size: 12px; color: #8A8A8A">KES per unit</div></div><div style="display: flex; gap: 6px">{curchips}</div></div>
<sc-if value="{{{{cur0}}}}" hint-placeholder-val="{{{{ true }}}}">{usd}</sc-if><sc-if value="{{{{cur1}}}}" hint-placeholder-val="{{{{ false }}}}">{gbp}</sc-if><sc-if value="{{{{cur2}}}}" hint-placeholder-val="{{{{ false }}}}">{eur}</sc-if>""", '16px')}
{card(f"""<div style="font-weight: 500">Change on the week</div><div style="font-size: 12px; color: #8A8A8A; margin-bottom: 14px">Mean rate, 11 Dec vs 4 Dec · right means the shilling weakened</div><div style="display: flex; flex-direction: column; gap: 6px">{wrows}</div>""", '16px')}
</div>
<div style="font-weight: 500; margin-top: 4px">Related tables</div>
<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px">
{card(f"""<div style="display: flex; justify-content: space-between; margin-bottom: 10px"><a href="Table.dc.html" class="lnk" style="font-weight: 500">Interbank rates</a><span style="font-size: 12px; color: #8A8A8A">linked by date</span></div>{ib}""", '14px 16px')}
{card(f"""<div style="display: flex; justify-content: space-between; margin-bottom: 10px"><a href="Table.dc.html" class="lnk" style="font-weight: 500">Treasury bill auctions</a><span style="font-size: 12px; color: #8A8A8A">91 and 364-day · linked by week</span></div>{tb}""", '14px 16px')}
</div>
</div></sc-if>'''
    rows_tab = f'''<sc-if value="{{{{tab1}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade" style="display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 12px; align-items: start">
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; min-width: 0">
<div style="overflow-x: auto"><table class="t d" style="min-width: 640px"><thead><tr><th scope="col" style="width: 18%">Date</th><th scope="col" style="width: 28%">Currency</th><th scope="col" style="width: 18%; text-align: right">Buying</th><th scope="col" style="width: 18%; text-align: right">Selling</th><th scope="col" style="width: 18%; text-align: right">Mean</th></tr></thead><tbody>
<sc-for list="{{{{rows}}}}" as="r" hint-placeholder-count="12"><tr onMouseEnter="{{{{r.hover}}}}" style="background: {{{{r.bg}}}}">
<td class="num" style="color: #B4B4B4; background: {{{{r.bg}}}}">{{{{r.date}}}}</td><th scope="row" style="background: {{{{r.bg}}}}">{{{{r.cur}}}}</th><td class="num" style="text-align: right; background: {{{{r.bg}}}}">{{{{r.buy}}}}</td><td class="num" style="text-align: right; background: {{{{r.bg}}}}">{{{{r.sell}}}}</td>
<td class="num" style="text-align: right; background: {{{{r.bg}}}}"><span style="display: inline-flex; gap: 6px; align-items: center"><sc-if value="{{{{r.rev}}}}" hint-placeholder-val="{{{{ false }}}}"><span title="A revised value is waiting for approval" style="color: #fbb315; font-size: 12px">±</span></sc-if>{{{{r.mean}}}}</span></td></tr></sc-for>
</tbody></table></div>
<div style="display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; border-top: 1px solid #262626; font-size: 12px; color: #8A8A8A; gap: 10px; flex-wrap: wrap">
<span>Rows <span class="num" style="color: #EFEFEF">{{{{rangeLabel}}}}</span> of <span class="num">18,204</span> · newest first</span>
<span style="display: flex; gap: 6px">{btn('', 'secondary', icon='left', on='prev', size='s', aria='Previous page')}<span class="num" style="padding: 4px 8px; color: #EFEFEF">{{{{pageNo}}}} / 1,517</span>{btn('', 'secondary', icon='right', on='next', size='s', aria='Next page')}</span></div>
</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px; display: flex; flex-direction: column; gap: 10px; position: sticky; top: 16px">
<div style="font-size: 11px; color: #8A8A8A; letter-spacing: .06em" class="num">WHERE THIS VALUE CAME FROM</div>
<div><div style="font-weight: 500">{{{{pv.cur}}}} · {{{{pv.date}}}}</div><div class="num" style="font-size: 20px">{{{{pv.mean}}}}</div></div>
<div style="display: flex; flex-direction: column; gap: 8px; font-size: 13px">
<div style="display: flex; gap: 8px">{ic('doc', 14, '#8A8A8A', style='margin-top: 3px')}<span><span style="display: block">{{{{pv.doc}}}}</span><span style="display: block; color: #8A8A8A; font-size: 12px">Page {{{{pv.page}}}} · Indicative exchange rates</span></span></div>
<div style="display: flex; gap: 8px">{ic('runs', 14, '#8A8A8A', style='margin-top: 3px')}<span><a href="RunSummary.dc.html" class="lnk">Run #{{{{pv.run}}}}</a> of CBK weekly bulletin<span style="display: block; color: #8A8A8A; font-size: 12px">Stored {{{{pv.stored}}}}</span></span></div>
</div>
<sc-if value="{{{{pv.rev}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="border: 1px solid #4a3a12; border-radius: 4px; padding: 10px; font-size: 13px"><div style="display: flex; gap: 8px; align-items: center; font-weight: 500"><span style="width: 7px; height: 7px; border-radius: 2px; background: #fbb315"></span>A revision is waiting</div><div style="color: #B4B4B4; margin: 4px 0 6px">The 18 Dec bulletin says {{{{pv.newv}}}}. Run #148 asked for approval to change it.</div><a href="Approval.dc.html" class="lnk" style="color: #EFEFEF">Review the change</a></div></sc-if>
<div style="font-size: 12px; color: #8A8A8A; border-top: 1px solid #262626; padding-top: 10px">Point at any row to see its source.</div>
</div>
</div></sc-if>'''
    cols = [('Date', 'Date', 'The day the rate applies to', 'Run #1 · 2 Jan'), ('Currency', 'Text · 14 values', 'Which currency the rate is for', 'Run #1 · 2 Jan'),
            ('Unit', 'Number', 'How many units the rate is quoted for: 1, or 100 for the yen', 'Run #1 · 2 Jan'), ('Buying', 'Number · KES', 'What banks pay for one unit', 'Run #1 · 2 Jan'),
            ('Selling', 'Number · KES', 'What banks charge for one unit', 'Run #1 · 2 Jan'), ('Mean', 'Number · KES', 'The average of buying and selling', 'Run #1 · 2 Jan'),
            ('Bulletin date', 'Date', 'Which weekly bulletin the figure was read from', 'Run #36 · 13 Mar')]
    crows = ''.join(f'<tr><th scope="row" style="font-weight: 500">{a}</th><td style="color: #B4B4B4">{b}</td><td style="color: #B4B4B4; white-space: normal">{c}</td><td style="color: #8A8A8A">{d}</td></tr>' for a, b, c, d in cols)
    cols_tab = f'''<sc-if value="{{{{tab2}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="overflow-x: auto"><table class="t" style="min-width: 760px"><thead><tr><th scope="col" style="width: 18%">Column</th><th scope="col" style="width: 20%">Holds</th><th scope="col" style="width: 42%">Meaning</th><th scope="col" style="width: 20%">Added by</th></tr></thead><tbody>{crows}</tbody></table></div></div></sc-if>'''
    hist = [('148', 'approval', 'Today', '+62 rows so far · 4 revisions waiting', 'RunLive.dc.html'), ('147', 'completed', '11 Dec', '+62 rows · 4 revised', 'RunSummary.dc.html'),
            ('145', 'completed', '27 Nov', '+70 rows', 'RunSummary.dc.html'), ('36', 'completed', '13 Mar', 'Added the column Bulletin date', 'RunSummary.dc.html'),
            ('1', 'completed', '2 Jan', 'Created the table · approved by Amina Wanjiru', 'RunSummary.dc.html')]
    hrows = ''.join(f'<tr><td class="num"><a href="{h}" class="lnk">#{r}</a></td><td>{status(s)}</td><td style="color: #B4B4B4">{w}</td><td style="color: #B4B4B4">{t}</td></tr>' for r, s, w, t, h in hist)
    hist_tab = f'''<sc-if value="{{{{tab3}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><table class="t"><thead><tr><th scope="col" style="width: 10%">Run</th><th scope="col" style="width: 24%">Status</th><th scope="col" style="width: 14%">When</th><th scope="col" style="width: 52%">What it did to this table</th></tr></thead><tbody>{hrows}</tbody></table></div></sc-if>'''
    tabs = ''.join(f'<button type="button" role="tab" onClick="{{{{t{i}.pick}}}}" aria-selected="{{{{t{i}.on}}}}" style="background: transparent; border: 0; border-bottom: 2px solid {{{{t{i}.bd}}}}; color: {{{{t{i}.fg}}}}; padding: 8px 2px; margin-right: 18px; font-size: 14px">{n}</button>' for i, n in enumerate(['Overview', 'Rows', 'Columns', 'History']))
    right = f'<a href="Ask.dc.html" class="btn-s" style="display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; font-size: 13px; border-radius: 2px; background: #171717; border: 1px solid #262626">{ic("chat", 14)}Ask about this table</a>' + btn('Add to a dashboard', 'primary', icon='plus', on='addDash')
    body = f'''<div class="fu" style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-end">
<div style="min-width: 0; max-width: 820px"><h1 style="margin: 0; font-size: 28px; letter-spacing: -0.025em; font-weight: 600">Exchange rates</h1>
<div style="color: #B4B4B4; margin-top: 4px">Daily indicative rates of the Kenya shilling against 14 currencies, as published by the Central Bank of Kenya: buying, selling and mean.</div>
<div style="display: flex; gap: 14px; flex-wrap: wrap; margin-top: 10px; font-size: 12px; color: #8A8A8A"><span><span class="num" style="color: #EFEFEF">18,204</span> rows</span><span><span class="num" style="color: #EFEFEF">7</span> columns</span><span>Filled by <a href="Task.dc.html" class="lnk" style="color: #B4B4B4">CBK weekly bulletin</a></span><span>Updated 11 Dec by <a href="RunSummary.dc.html" class="lnk" style="color: #B4B4B4">run #147</a></span><span>Linked to Interbank rates and Treasury bill auctions</span></div></div>
<div style="display: flex; gap: 8px; flex-wrap: wrap">{right}</div>
</div>
<div role="tablist" class="fu d1" style="display: flex; border-bottom: 1px solid #262626">{tabs}</div>
{overview}{rows_tab}{cols_tab}{hist_tab}'''
    data = json.dumps(rows, ensure_ascii=False)
    newv = {'US dollar': '129.2875', 'Sterling pound': '172.9012', 'Euro': '151.3740', 'Japanese yen, per 100': '83.1145'}
    vals = f'''    const tab = st.tab ?? 0;
    for (let i = 0; i < 4; i++) {{ const on = i === tab; v['t' + i] = {{ on: on ? 'true' : 'false', bd: on ? '#EFEFEF' : 'transparent', fg: on ? '#EFEFEF' : '#8A8A8A', pick: () => this.setState({{ tab: i }}) }}; v['tab' + i] = on; }}
    const cc = st.cc || 0;
    for (let i = 0; i < 3; i++) {{ const on = i === cc; v['cc' + i] = {{ on: on ? 'true' : 'false', bd: on ? '#EFEFEF' : '#262626', bg: on ? '#EFEFEF' : '#171717', fg: on ? '#0B0B0B' : '#B4B4B4', pick: () => this.setState({{ cc: i }}) }}; v['cur' + i] = on; }}
    ['cx0', 'cx1', 'cx2', 'cib', 'ctb'].forEach(k => v[k] = this.chart(k));
    const R = {data}; const NV = {json.dumps(newv)};
    const pg = st.pg || 0; const per = 12;
    const hov = st.hov ?? 0;
    v.rows = R.slice(pg * per, pg * per + per).map((r, i) => Object.assign({{}}, r, {{ bg: i === hov ? '#1d1d1d' : 'transparent', hover: () => this.setState({{ hov: i }}) }}));
    const p = v.rows[Math.min(hov, v.rows.length - 1)] || R[0];
    v.pv = Object.assign({{}}, p, {{ newv: NV[p.cur] || '' }});
    v.rangeLabel = (pg * per + 1) + '–' + (pg * per + per); v.pageNo = pg + 1;
    v.prev = () => this.setState({{ pg: Math.max(0, pg - 1), hov: 0 }}); v.next = () => this.setState({{ pg: Math.min(2, pg + 1), hov: 0 }});
    v.addDash = () => this.say('Added “Mean rate, last 52 weeks” to My dashboard.');'''
    page('Table.dc.html', 'Fumbo · Exchange rates', shell('data', [('Data tables', 'Catalogue.dc.html'), 'Exchange rates'], body), js_vals=vals,
         js_methods=CHART_JS + chart_data_js({'cx0': usdD, 'cx1': gbpD, 'cx2': eurD, 'cib': ibD, 'ctb': tbD}), props=ROLE_PROP, role_expr=ROLE_EXPR,
         preview_h=1100, extra_css=REVEAL_CSS)

def build():
    catalogue(); table_page()
