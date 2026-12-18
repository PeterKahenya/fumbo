# Home: the landing dashboard.
from lib import *
from charts import *

ROLE_PROP = {'role': {'editor': 'enum', 'options': ['Superuser', 'Admin', 'Explorer'], 'default': 'Superuser', 'section': 'Viewing as'}}
ROLE_EXPR = "this.props.role ?? 'Superuser'"

def page_dots(n, done, cur, size=6, gap=4):
    out = ''
    for i in range(n):
        if i < done:
            out += f'<span style="width: {size}px; height: {size}px; border-radius: 50%; background: #338ced"></span>'
        elif i == cur:
            out += f'<span class="live ring" style="width: {size}px; height: {size}px; border-radius: 50%; background: #338ced"></span>'
        else:
            out += f'<span style="width: {size}px; height: {size}px; border-radius: 50%; box-shadow: inset 0 0 0 1px #474747"></span>'
    return f'<span aria-hidden="true" style="display: inline-flex; gap: {gap}px; align-items: center">{out}</span>'

def delta(text, up, good=None):
    col = '#338ced' if up else '#eb6263'
    arrow = '▲' if up else '▼'
    return f'<span class="num" style="font-size: 12px; color: {col}; white-space: nowrap">{arrow} {text}</span>'

KPIS = [
    # label, target, dp, prefix, suffix, delta text, up, series, color, source
    ('KES per US dollar', 129.24, 2, '', '', '0.07 w/w', False, USD[-26:], BLUE, 'Exchange rates · 11 Dec'),
    ('91-day Treasury bill', 7.84, 2, '', '%', '0.03 pp', True, T91[-26:], BLUE, 'Treasury bill auctions · 11 Dec'),
    ('Inflation, November', 4.4, 1, '', '%', '0.2 pp', False, CPI[-12:], BLUE, 'Consumer price index · Nov'),
    ('Remittances, November', 498, 0, 'US$ ', 'M', '3.1% m/m', True, REMIT[-12:], BLUE, 'Diaspora remittances · Nov'),
    ('NSE All Share Index', 168.24, 2, '', '', '1.2% w/w', True, NASI[-26:], BLUE, 'NSE daily prices · 17 Dec'),
]

def kpi_tile(i, k):
    label, target, dp, pre, suf, dtext, up, series, color, src = k
    return f'''<div class="fu d{i + 1}" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px 14px 12px; min-width: 0; display: flex; flex-direction: column; gap: 6px">
<div style="font-size: 12px; color: #B4B4B4; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{label}</div>
<div style="display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap"><span class="num" style="font-size: 24px; font-weight: 500; letter-spacing: -0.02em">{{{{k{i}}}}}</span>{delta(dtext, up)}</div>
<div style="margin: 2px 0">{spark(series, color, h=30)}</div>
<div style="font-size: 11px; color: #8A8A8A; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{src}</div>
</div>'''

ACTIVITY = [
    ('running', '15:30', 'CBK weekly bulletin <span class="num">#148</span> started', 'Scheduled · reading the 18 December bulletin', 'RunLive.dc.html'),
    ('approval', '11:02', 'EPRA pump prices <span class="num">#88</span> is waiting for approval', 'Wants to delete 12 rows the source withdrew', 'Approvals.dc.html'),
    ('failed', '09:12', 'KNBS CPI release <span class="num">#33</span> failed', 'Page 7 is a scanned image and could not be read', 'RunFailed.dc.html'),
    ('file', '08:40', 'A new file matches no task', 'kra_revenue_q3_2026.pdf in the watched folder', 'Tasks.dc.html'),
    ('rolled', 'Yesterday', 'Brian rolled back Diaspora remittances <span class="num">#19</span>', '24 rows removed, 2 values restored', 'Runs.dc.html'),
    ('completed', 'Yesterday', 'CBK weekly bulletin <span class="num">#147</span> completed', '71 rows added, 4 figures revised', 'RunSummary.dc.html'),
]

def act_mark(kind):
    if kind == 'file':
        return f'<span style="color: #B4B4B4; width: 14px; display: grid; place-items: center">{ic("file", 13)}</span>'
    m = {'running': '<span class="live ring" style="width: 8px; height: 8px; border-radius: 50%; background: #338ced"></span>',
         'approval': '<span style="width: 8px; height: 8px; border-radius: 2px; background: #fbb315"></span>',
         'failed': '<span style="width: 8px; height: 8px; border-radius: 2px; background: #dc3c3d"></span>',
         'rolled': '<span class="num" style="font-size: 12px; color: #B4B4B4; line-height: 1">↺</span>',
         'completed': '<span style="width: 8px; height: 8px; border-radius: 2px; background: #0aac23"></span>'}[kind]
    return f'<span style="width: 14px; display: grid; place-items: center">{m}</span>'

TABLES = [
    ('Exchange rates', 'CBK weekly bulletin', '18,204', '+62 rows · 4 figures revised', '11 Dec, 15:31'),
    ('NSE daily prices', 'NSE daily prices', '6,410', '+62 rows', '17 Dec, 18:05'),
    ('Fuel pump prices', 'EPRA pump prices', '4,032', '+96 rows', '14 Dec, 18:12'),
    ('Interbank rates', 'CBK weekly bulletin', '2,611', '+5 rows · 1 column added', '11 Dec, 15:31'),
    ('Treasury bill auctions', 'CBK weekly bulletin', '1,248', '+3 rows', '11 Dec, 15:32'),
    ('Consumer price index', 'KNBS CPI release', '1,920', '+12 rows before the run failed', '18 Dec, 09:12'),
]

def build():
    c1, d1 = line_chart('cu', WEEK_LABELS, [('KES per US dollar', BLUE, USD)], H=230, dp=2, area=True, xlabels=[0, 9, 18, 27, 36, 45, 51])
    c2, d2 = line_chart('ct', WEEK_LABELS, [('91-day', BLUE, T91), ('182-day', ORANGE, T182), ('364-day', AQUA, T364)], H=206, dp=2, unit='%', xlabels=[0, 17, 34, 51])

    kpis = ''.join(kpi_tile(i, k) for i, k in enumerate(KPIS))
    acts = ''.join(f'''<a href="{href}" class="card-a" style="display: flex; gap: 10px; padding: 9px 14px; border-top: 1px solid #262626; align-items: flex-start">
<span style="margin-top: 4px">{act_mark(kind)}</span>
<span style="flex: 1; min-width: 0"><span style="display: block; font-size: 13px">{t}</span><span style="display: block; font-size: 12px; color: #8A8A8A">{sub}</span></span>
<span class="num" style="font-size: 11px; color: #8A8A8A; white-space: nowrap; margin-top: 2px">{when}</span></a>''' for kind, when, t, sub, href in ACTIVITY)
    rows = ''.join(f'''<tr><th scope="row"><a href="Table.dc.html" class="lnk" style="font-weight: 500">{n}</a></th><td style="color: #B4B4B4">{src}</td><td class="num" style="text-align: right">{r}</td><td style="color: #B4B4B4">{chg}</td><td class="num" style="color: #8A8A8A; text-align: right">{u}</td></tr>''' for n, src, r, chg, u in TABLES)

    live = f'''<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}">
<div class="fu" style="display: grid; grid-template-columns: minmax(0, 2.2fr) repeat(2, minmax(0, 1fr)); gap: 12px">
<a href="RunLive.dc.html" class="card-a" style="position: relative; overflow: hidden; background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap">
<span class="sweep" aria-hidden="true" style="height: 1px; top: auto; bottom: 0"></span>
<span class="live ring" style="width: 9px; height: 9px; border-radius: 50%; background: #338ced; flex: none"></span>
<span style="min-width: 0; flex: 1"><span style="display: block; font-weight: 500">CBK weekly bulletin is running<span aria-hidden="true" style="display: inline-flex; margin-left: 3px"><span class="b1"></span><span class="b2"></span><span class="b3"></span></span></span>
<span style="display: block; font-size: 12px; color: #8A8A8A">Reading page 4 of 12 · Treasury bills · 62 rows added so far</span></span>
{page_dots(12, 3, 3)}
<span style="display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: #EFEFEF; white-space: nowrap">Watch live {ic('arrow', 14)}</span>
</a>
<a href="Approvals.dc.html" class="card-a" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; display: flex; align-items: center; gap: 12px">
<span style="width: 9px; height: 9px; border-radius: 2px; background: #fbb315; flex: none"></span>
<span style="min-width: 0; flex: 1"><span style="display: block; font-weight: 500"><span class="num">2</span> approvals waiting</span><span style="display: block; font-size: 12px; color: #8A8A8A">Oldest closes in <span class="num">{{{{left}}}}</span></span></span>{ic('right', 15, '#8A8A8A')}</a>
<a href="Tasks.dc.html" class="card-a" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; display: flex; align-items: center; gap: 12px">
<span style="color: #B4B4B4">{ic('file', 15)}</span>
<span style="min-width: 0; flex: 1"><span style="display: block; font-weight: 500"><span class="num">1</span> file matches no task</span><span style="display: block; font-size: 12px; color: #8A8A8A">kra_revenue_q3_2026.pdf</span></span>{ic('right', 15, '#8A8A8A')}</a>
</div>
</sc-if>'''

    right = f'''{btn('Last 52 weeks', 'secondary', icon='calendar')}<a href="Dashboard.dc.html" class="btn-s" style="display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; font-size: 13px; border-radius: 2px; background: #171717; border: 1px solid #262626">{ic('grid', 14)}Open Macro weekly</a>'''
    body = f'''{h1('{{greet}}, {{me.first}}', 'Friday 18 December 2026 · 6 tables updated this week', right)}
{live}
<div style="display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px">{kpis}</div>
<div style="display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr); gap: 12px">
{card(f"""<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 14px"><div><div style="font-weight: 500">Kenya shilling per US dollar</div><div style="font-size: 12px; color: #8A8A8A">Weekly mean rate · Exchange rates</div></div>
<div style="text-align: right"><div class="num" style="font-size: 18px">129.24</div><div style="font-size: 11px; color: #8A8A8A">11 Dec 2026</div></div></div>{c1}""", '16px', cls='fu d2')}
{card(f"""<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 8px"><div><div style="font-weight: 500">Treasury bill rates</div><div style="font-size: 12px; color: #8A8A8A">Weekly auction average · Treasury bill auctions</div></div><a href="Ask.dc.html" class="btn-g" style="padding: 4px 8px; border-radius: 2px; font-size: 12px; color: #B4B4B4; display: inline-flex; gap: 6px; align-items: center">{ic('chat', 13)}Ask</a></div>{c2}""", '16px', cls='fu d3')}
</div>
<div style="display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr); gap: 12px; align-items: start">
<div class="fu d3" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; min-width: 0">
<div style="display: flex; justify-content: space-between; align-items: center; padding: 12px 14px"><span style="font-weight: 500">Recently updated tables</span><a href="Catalogue.dc.html" class="lnk" style="font-size: 12px; color: #B4B4B4">All data tables</a></div>
<div style="overflow-x: auto"><table class="t" style="min-width: 620px"><thead><tr><th scope="col" style="width: 24%">Table</th><th scope="col" style="width: 22%">Filled by</th><th scope="col" style="width: 11%; text-align: right">Rows</th><th scope="col" style="width: 27%">Last change</th><th scope="col" style="width: 16%; text-align: right">Updated</th></tr></thead><tbody>{rows}</tbody></table></div>
</div>
<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}">
<div class="fu d4" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; min-width: 0">
<div style="display: flex; justify-content: space-between; align-items: center; padding: 12px 14px"><span style="font-weight: 500">Activity</span><a href="Runs.dc.html" class="lnk" style="font-size: 12px; color: #B4B4B4">All runs</a></div>
{acts}
</div>
</sc-if>
<sc-if value="{{{{isExplorer}}}}" hint-placeholder-val="{{{{ false }}}}">
<div class="fu d4" style="display: flex; flex-direction: column; gap: 12px; min-width: 0">
{card(f"""<div style="font-weight: 500; margin-bottom: 10px">Your dashboards</div>
<a href="Dashboard.dc.html" class="card-a" style="display: flex; align-items: center; gap: 10px; padding: 10px; border: 1px solid #262626; border-radius: 4px; margin-bottom: 8px">{ic('grid', 15, '#B4B4B4')}<span style="flex: 1"><span style="display: block">Macro weekly</span><span style="display: block; font-size: 12px; color: #8A8A8A">Shared by Brian Otieno · 8 widgets</span></span>{chip('Shared')}</a>
<a href="Dashboards.dc.html" class="card-a" style="display: flex; align-items: center; gap: 10px; padding: 10px; border: 1px solid #262626; border-radius: 4px">{ic('grid', 15, '#B4B4B4')}<span style="flex: 1"><span style="display: block">My dashboard</span><span style="display: block; font-size: 12px; color: #8A8A8A">3 pinned answers</span></span>{chip('Personal')}</a>""", '14px')}
{card(f"""<div style="display: flex; gap: 10px; align-items: flex-start">{ic('chat', 16, '#B4B4B4')}<div><div style="font-weight: 500">Ask about the data</div><div style="font-size: 13px; color: #8A8A8A; margin: 2px 0 10px">Plain questions get answers as charts, tables and figures.</div>
<a href="Ask.dc.html" class="lnk" style="font-size: 13px">“How has the shilling moved this year?”</a></div></div>""", '14px')}
</div>
</sc-if>
</div>'''

    methods = CHART_JS + chart_data_js({'cu': d1, 'ct': d2})
    targets = [[k[1], k[2], k[3], k[4]] for k in KPIS]
    vals = f'''    const e = this.ease();
    const K = {targets};
    K.forEach((k, i) => {{ const x = k[0] * (0.94 + 0.06 * e); v['k' + i] = k[2] + this.nf(x, k[1]) + k[3]; }});
    v.cu = this.chart('cu'); v.ct = this.chart('ct');
    v.greet = 'Good afternoon';
    v.isExplorer = ({ROLE_EXPR}) === 'Explorer';
    const s = Math.max(0, (st.left ?? 2832));
    v.left = String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');'''
    mount = '''
    this.countUp(1100);
    if (this.motion()) this._tick = setInterval(() => this.setState({ left: Math.max(0, ((this.state || {}).left ?? 2832) - 1) }), 1000);'''
    page('Home.dc.html', 'Fumbo · Home', shell('home', ['Home'], body), js_vals=vals, js_methods=methods, props=ROLE_PROP,
         preview_h=1200, extra_css=REVEAL_CSS, role_expr=ROLE_EXPR, did_mount=mount, will_unmount=' clearInterval(this._tick);')
