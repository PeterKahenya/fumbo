# Dashboards list, one dashboard with an edit mode, and the Ask assistant.
import json
from lib import *
from charts import *
from s_home import ROLE_PROP, ROLE_EXPR, delta, KPIS, kpi_tile

def mini_preview(blocks):
    """A schematic thumbnail: blocks [(col, row, w, h, kind)] on a 6x4 grid."""
    out = ''
    for c, r, w, h, k in blocks:
        inner = ''
        if k == 'line':
            inner = '<svg viewBox="0 0 60 20" preserveAspectRatio="none" aria-hidden="true" style="position: absolute; inset: 6px; width: calc(100% - 12px); height: calc(100% - 12px)"><path d="M0 14 L8 12 L16 13 L24 8 L32 10 L40 6 L48 7 L60 3" fill="none" stroke="#338ced" stroke-width="1.5" vector-effect="non-scaling-stroke"></path></svg>'
        elif k == 'bars':
            inner = '<span style="position: absolute; inset: 6px; display: flex; align-items: flex-end; gap: 2px">' + ''.join(f'<span style="flex: 1; height: {h2}%; background: #338ced; opacity: .8"></span>' for h2 in [40, 55, 48, 70, 62, 80]) + '</span>'
        elif k == 'kpi':
            inner = '<span style="position: absolute; left: 6px; top: 6px; width: 40%; height: 4px; background: #333"></span><span style="position: absolute; left: 6px; bottom: 6px; width: 60%; height: 8px; background: #8A8A8A"></span>'
        elif k == 'table':
            inner = '<span style="position: absolute; inset: 6px; display: flex; flex-direction: column; gap: 3px">' + ''.join('<span style="height: 3px; background: #2e2e2e"></span>' for _ in range(5)) + '</span>'
        out += f'<span style="grid-column: {c} / span {w}; grid-row: {r} / span {h}; background: #1c1c1c; border-radius: 2px; position: relative; overflow: hidden">{inner}</span>'
    return f'<span aria-hidden="true" style="display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); grid-template-rows: repeat(4, 22px); gap: 4px; padding: 10px; background: #121212; border-bottom: 1px solid #262626">{out}</span>'

DASHES = [
    ('Macro weekly', 'Shared', 'Brian Otieno', '8 widgets · updated 11 Dec', [(1, 1, 2, 1, 'kpi'), (3, 1, 2, 1, 'kpi'), (5, 1, 2, 1, 'kpi'), (1, 2, 4, 2, 'line'), (5, 2, 2, 2, 'bars'), (1, 4, 6, 1, 'table')]),
    ('Markets daily', 'Shared', 'Kevin Mwangi', '6 widgets · updated 17 Dec', [(1, 1, 3, 2, 'line'), (4, 1, 3, 2, 'line'), (1, 3, 2, 2, 'kpi'), (3, 3, 4, 2, 'table')]),
    ('My dashboard', 'Personal', 'You', '5 widgets · 3 pinned from Ask', [(1, 1, 3, 2, 'bars'), (4, 1, 3, 2, 'line'), (1, 3, 6, 2, 'table')]),
    ('FX desk', 'Personal', 'You', '4 widgets · updated today', [(1, 1, 2, 1, 'kpi'), (3, 1, 2, 1, 'kpi'), (5, 1, 2, 1, 'kpi'), (1, 2, 6, 3, 'line')]),
]

def dashboards():
    def dcard(i, d):
        name, kind, who, meta, blocks = d
        return f'''<a href="Dashboard.dc.html" class="card-a fu d{i + 1}" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; display: flex; flex-direction: column; min-width: 0">
{mini_preview(blocks)}
<span style="padding: 12px 14px; display: flex; flex-direction: column; gap: 4px"><span style="display: flex; justify-content: space-between; gap: 8px; align-items: center"><span style="font-weight: 600">{name}</span>{chip(kind)}</span>
<span style="font-size: 12px; color: #8A8A8A">{"By " + who + " · " if who != "You" else ""}{meta}</span></span></a>'''
    shared = ''.join(dcard(i, d) for i, d in enumerate(DASHES[:2]))
    mine = ''.join(dcard(i + 2, d) for i, d in enumerate(DASHES[2:]))
    tables = ['Exchange rates', 'Treasury bill auctions', 'Consumer price index', 'Diaspora remittances', 'Fuel pump prices', 'NSE daily prices']
    tchips = ''.join(f'<button type="button" onClick="{{{{tp{i}.flip}}}}" aria-pressed="{{{{tp{i}.on}}}}" style="padding: 5px 10px; border-radius: 2px; font-size: 12px; border: 1px solid {{{{tp{i}.bd}}}}; background: {{{{tp{i}.bg}}}}; color: {{{{tp{i}.fg}}}}">{t}</button>' for i, t in enumerate(tables))
    skel = ''.join(f'<span class="shim" style="grid-column: span {w}; height: {h}px; border-radius: 4px"></span>' for w, h in [(2, 54), (2, 54), (2, 54), (4, 110), (2, 110), (6, 60)])
    new_body = f'''<sc-if value="{{{{phaseForm}}}}" hint-placeholder-val="{{{{ true }}}}"><div style="display: flex; flex-direction: column; gap: 14px">
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Name</span><input value="{{{{dn.v}}}}" onChange="{{{{dn.set}}}}" placeholder="Inflation watch" style="{INPUT}"></label>
<div style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Start from</span>
<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px">
<button type="button" onClick="{{{{pickAi}}}}" aria-pressed="{{{{aiOn}}}}" style="text-align: left; padding: 12px; border-radius: 4px; border: 1px solid {{{{aiBd}}}}; background: {{{{aiBg}}}}; color: #EFEFEF"><span style="display: flex; gap: 8px; align-items: center; font-weight: 500">{mark(13)}A suggested layout</span><span style="display: block; font-size: 12px; color: #8A8A8A; margin-top: 4px">Fumbo picks charts and tables that suit the data</span></button>
<button type="button" onClick="{{{{pickBlank}}}}" aria-pressed="{{{{blankOn}}}}" style="text-align: left; padding: 12px; border-radius: 4px; border: 1px solid {{{{blankBd}}}}; background: {{{{blankBg}}}}; color: #EFEFEF"><span style="display: flex; gap: 8px; align-items: center; font-weight: 500">{ic('grid', 14)}Blank</span><span style="display: block; font-size: 12px; color: #8A8A8A; margin-top: 4px">Add widgets yourself</span></button>
</div></div>
<sc-if value="{{{{aiPicked}}}}" hint-placeholder-val="{{{{ true }}}}"><div style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Which tables?</span><div style="display: flex; gap: 6px; flex-wrap: wrap">{tchips}</div></div></sc-if>
</div></sc-if>
<sc-if value="{{{{phaseWork}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade" style="display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; gap: 10px; align-items: center"><span class="spin" style="width: 14px; height: 14px; border-radius: 50%; border: 1.5px solid #338ced; border-right-color: transparent"></span><span>{{{{workLine}}}}<span aria-hidden="true" style="display: inline-flex; margin-left: 2px"><span class="b1"></span><span class="b2"></span><span class="b3"></span></span></span></div>
<div style="display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px">{skel}</div></div></sc-if>
<sc-if value="{{{{phaseDone}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="display: flex; flex-direction: column; gap: 10px">
<div style="display: flex; gap: 10px; align-items: center"><span style="width: 20px; height: 20px; border-radius: 50%; background: #0aac23; color: #0B0B0B; display: grid; place-items: center">{ic('check', 12, sw=3)}</span><span style="font-weight: 500">{{{{doneLine}}}}</span></div>
<ul style="margin: 0; padding-left: 18px; color: #B4B4B4; font-size: 13px; display: flex; flex-direction: column; gap: 3px"><li>Headline figures for each table</li><li>Inflation by month, as bars</li><li>Remittances over two years, as a line</li><li>The latest rows, as a table</li></ul></div></sc-if>'''
    new_actions = f'''<sc-if value="{{{{phaseForm}}}}" hint-placeholder-val="{{{{ true }}}}">{btn('Cancel', 'secondary', on='closeNew')}{btn('Create dashboard', 'primary', on='create')}</sc-if>
<sc-if value="{{{{phaseWork}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Creating…', 'primary', disabled='phaseWork', extra='; opacity: .6')}</sc-if>
<sc-if value="{{{{phaseDone}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Close', 'secondary', on='closeNew')}<a href="Dashboard.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 7px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 6px 12px; font-size: 13px; font-weight: 500">Open it {ic('arrow', 14)}</a></sc-if>'''
    dlg = dialog('newOpen', 'closeNew', 'New dashboard', new_body, new_actions, width=560)
    body = f'''{h1('Dashboards', 'Your own layouts, and shared ones published by admins. Charts you pin from Ask land on My dashboard.', btn('New dashboard', 'primary', icon='plus', on='openNew'))}
<div style="font-weight: 500" class="fu">Shared with everyone</div>
<div style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px">{shared}
<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fu d3" style="border: 1px dashed #333333; border-radius: 4px; padding: 16px; display: flex; flex-direction: column; gap: 6px; justify-content: center; color: #8A8A8A; font-size: 13px; grid-column: span 2">{ic('users', 16)}<span style="color: #B4B4B4">Publish one of yours to share it.</span><span>Explorers see only the widgets built from tables they can access.</span></div></sc-if></div>
<div style="font-weight: 500; margin-top: 6px" class="fu d2">Yours</div>
<div style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px">{mine}</div>
{dlg}'''
    vals = '''    const ph = st.ph || 'form';
    v.newOpen = !!st.newOpen; v.phaseForm = ph === 'form'; v.phaseWork = ph === 'work'; v.phaseDone = ph === 'done';
    v.openNew = () => this.setState({ newOpen: true, ph: 'form', wk: 0 });
    v.closeNew = () => { clearInterval(this._w); this.setState({ newOpen: false }); };
    v.dn = this.fld('dn', '');
    const ai = (st.start || 'ai') === 'ai';
    v.aiPicked = ai; v.aiOn = ai ? 'true' : 'false'; v.blankOn = ai ? 'false' : 'true';
    v.aiBd = ai ? '#338ced' : '#262626'; v.aiBg = ai ? 'rgba(51,140,237,.08)' : '#121212'; v.blankBd = ai ? '#262626' : '#338ced'; v.blankBg = ai ? '#121212' : 'rgba(51,140,237,.08)';
    v.pickAi = () => this.setState({ start: 'ai' }); v.pickBlank = () => this.setState({ start: 'blank' });
    const tp = st.tp || [false, false, true, true, false, false];
    for (let i = 0; i < 6; i++) { const on = tp[i]; v['tp' + i] = { on: on ? 'true' : 'false', bd: on ? '#338ced' : '#262626', bg: on ? 'rgba(51,140,237,.14)' : '#121212', fg: on ? '#EFEFEF' : '#B4B4B4', flip: () => { const a = ((this.state || {}).tp || [false, false, true, true, false, false]).slice(); a[i] = !a[i]; this.setState({ tp: a }); } }; }
    const lines = ['Reading the table descriptions', 'Looking at what kind of data each column holds', 'Choosing charts that suit it', 'Laying it out'];
    v.workLine = lines[Math.min(3, st.wk || 0)];
    const name = v.dn.v || 'Inflation watch';
    v.doneLine = name + ' is ready — ' + (ai ? '6 widgets laid out for you' : 'an empty layout to fill');
    v.create = () => {
      if (!ai) { this.setState({ ph: 'done' }); return; }
      this.setState({ ph: 'work', wk: 0 });
      clearInterval(this._w);
      this._w = setInterval(() => { const k = ((this.state || {}).wk || 0) + 1; if (k >= 4) { clearInterval(this._w); this.setState({ ph: 'done' }); } else this.setState({ wk: k }); }, 650);
    };'''
    page('Dashboards.dc.html', 'Fumbo · Dashboards', shell('dash', ['Dashboards'], body), js_vals=vals, props=ROLE_PROP, role_expr=ROLE_EXPR,
         preview_h=900, will_unmount=' clearInterval(this._w);')

# ---------------------------------------------------------------- one dashboard
def dashboard():
    cu, du = line_chart('du', WEEK_LABELS, [('KES per US dollar', BLUE, USD)], H=200, dp=2, area=True, xlabels=[0, 13, 26, 39, 51])
    ct, dt = line_chart('dt', WEEK_LABELS, [('91-day', BLUE, T91), ('182-day', ORANGE, T182), ('364-day', AQUA, T364)], H=170, dp=2, unit='%', xlabels=[0, 17, 34, 51])
    cr, dr = bar_chart('dr', [f'{MONTHS[i % 12]} {25 + i // 12}' for i in range(12, 24)], REMIT[-12:], BLUE, H=170, unit=' US$ M', xlabels=[0, 3, 6, 9, 11])
    cc, dc = bar_chart('dc', [f'{MONTHS[i % 12]} {25 + i // 12}' for i in range(12, 24)], [round(v, 1) for v in CPI[-12:]], BLUE, H=130, dp=1, unit='%', xlabels=[0, 5, 11])
    auctions = [('17 Dec', '91-day', '7.84', '24,013.5', '+0.03'), ('17 Dec', '182-day', '8.12', '9,870.0', '+0.01'), ('17 Dec', '364-day', '9.51', '12,441.3', '−0.02'),
                ('10 Dec', '91-day', '7.81', '22,104.0', '+0.02'), ('10 Dec', '182-day', '8.11', '8,955.5', '0.00')]
    arows = ''.join(f'<tr><td class="num" style="color: #B4B4B4">{a}</td><th scope="row">{b}</th><td class="num" style="text-align: right">{c}%</td><td class="num" style="text-align: right; color: #B4B4B4">{d}</td><td class="num" style="text-align: right; color: {"#338ced" if e.startswith("+") else "#eb6263" if e.startswith("−") else "#8A8A8A"}">{e}</td></tr>' for a, b, c, d, e in auctions)
    kp = ''.join(kpi_tile(i, k) for i, k in enumerate(KPIS[:4]))

    def widget(key, span, title, sub, inner, pinned=False, rows=1):
        pin = f'<span style="display: inline-flex; gap: 5px; align-items: center; font-size: 11px; color: #B4B4B4; border: 1px solid #262626; border-radius: 2px; padding: 1px 6px">{ic("pin", 11)}Pinned from Ask</span>' if pinned else ''
        return f'''<sc-if value="{{{{w_{key}.show}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fu" style="grid-column: span {span}; background: #171717; border: 1px {{{{edStyle}}}} {{{{edBd}}}}; border-radius: 4px; padding: 14px 16px; min-width: 0; position: relative; transition: border-color .2s">
<div style="display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; margin-bottom: 12px">
<div style="display: flex; gap: 8px; align-items: flex-start; min-width: 0"><sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{ false }}}}"><span style="color: #8A8A8A; cursor: grab; margin-top: 2px" aria-hidden="true">{ic('drag', 14)}</span></sc-if><div style="min-width: 0"><div style="font-weight: 500">{title}</div><div style="font-size: 12px; color: #8A8A8A">{sub}</div></div></div>
<div style="display: flex; gap: 6px; align-items: center">{pin}<sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{ false }}}}"><button type="button" onClick="{{{{w_{key}.remove}}}}" aria-label="Remove {title}" class="btn-g" style="background: transparent; border: 0; color: #8A8A8A; padding: 3px; border-radius: 2px; display: grid">{ic('x', 14)}</button></sc-if></div>
</div>
{inner}
</div></sc-if>'''
    grid = f'''<div style="display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 12px; align-items: start">
<sc-if value="{{{{w_kpi.show}}}}" hint-placeholder-val="{{{{ true }}}}"><div style="grid-column: span 12; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; position: relative">{kp}
<sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{ false }}}}"><button type="button" onClick="{{{{w_kpi.remove}}}}" aria-label="Remove headline figures" class="pop" style="position: absolute; top: -8px; right: -8px; width: 22px; height: 22px; border-radius: 50%; background: #262626; border: 1px solid #3a3a3a; color: #EFEFEF; display: grid; place-items: center; padding: 0">{ic('x', 12)}</button></sc-if></div></sc-if>
{widget('usd', 8, 'Kenya shilling per US dollar', 'Exchange rates · weekly mean', cu)}
{widget('rem', 4, 'Diaspora remittances', 'US$ millions a month · last 12 months', cr)}
{widget('tb', 6, 'Treasury bill rates', 'Weekly auction average', ct)}
{widget('auc', 6, 'Latest Treasury bill auctions', 'Treasury bill auctions · newest first', f'<div style="margin: 0 -16px -14px; border-top: 1px solid #262626"><table class="t d"><thead><tr><th scope="col" style="width: 18%">Auction</th><th scope="col" style="width: 20%">Bill</th><th scope="col" style="width: 18%; text-align: right">Rate</th><th scope="col" style="width: 26%; text-align: right">Accepted, KES M</th><th scope="col" style="width: 18%; text-align: right">Change, pp</th></tr></thead><tbody>{arows}</tbody></table></div>')}
{widget('cpi', 5, 'Inflation by month', 'Consumer price index · year on year', cc, pinned=True)}
<sc-if value="{{{{showDebt}}}}" hint-placeholder-val="{{{{ true }}}}">{widget('debt', 7, 'Domestic debt by holder', 'Domestic debt · 11 Dec · KES trillions', '<div style="display: flex; flex-direction: column; gap: 8px">' + ''.join(f'<div style="display: grid; grid-template-columns: 150px minmax(0, 1fr) 56px; gap: 10px; align-items: center; font-size: 12px"><span style="color: #B4B4B4">{n}</span><span style="height: 12px; background: #262626; border-radius: 2px; overflow: hidden"><span class="growx" style="display: block; height: 100%; width: {w}%; background: #338ced; border-radius: 0 2px 2px 0"></span></span><span class="num" style="text-align: right">{v}</span></div>' for n, w, v in [('Banks', 100, '2.79'), ('Pension funds', 62, '1.73'), ('Insurance companies', 25, '0.70'), ('Other investors', 44, '1.19')]) + '</div>')}</sc-if>
<sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{ false }}}}"><button type="button" onClick="{{{{addWidget}}}}" class="pop" style="grid-column: span 12; border: 1px dashed #3a3a3a; border-radius: 4px; background: transparent; color: #B4B4B4; padding: 22px; display: flex; gap: 8px; align-items: center; justify-content: center">{ic('plus', 15)}Add a chart or table</button></sc-if>
</div>'''
    ranges = ''.join(f'<button type="button" onClick="{{{{r{i}.pick}}}}" aria-pressed="{{{{r{i}.on}}}}" style="padding: 4px 10px; border: 0; border-radius: 2px; font-size: 12px; background: {{{{r{i}.bg}}}}; color: {{{{r{i}.fg}}}}">{n}</button>' for i, n in enumerate(['1M', '3M', '6M', '1Y', '2Y']))
    tools = f'''<div role="group" aria-label="Time range" style="display: flex; gap: 2px; padding: 3px; background: #121212; border: 1px solid #262626; border-radius: 2px">{ranges}</div>
<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}"><span style="display: inline-flex; align-items: center; gap: 10px; padding: 0 4px; font-size: 13px; color: #B4B4B4">Shared<button type="button" aria-pressed="{{{{sh.on}}}}" aria-label="Shared with everyone" onClick="{{{{flipShare}}}}" style="width: 34px; height: 20px; border-radius: 10px; border: 0; padding: 2px; background: {{{{sh.bg}}}}; display: flex; justify-content: {{{{sh.just}}}}; transition: background .15s"><span style="width: 16px; height: 16px; border-radius: 50%; background: {{{{sh.knob}}}}"></span></button></span>
<sc-if value="{{{{notEditing}}}}" hint-placeholder-val="{{{{ true }}}}">{btn('Edit layout', 'secondary', icon='pencil', on='startEdit')}</sc-if>
<sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Done', 'primary', icon='check', on='stopEdit')}</sc-if></sc-if>'''
    body = f'''<div class="fu" style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-end">
<div><div style="display: flex; gap: 12px; align-items: center"><h1 style="margin: 0; font-size: 28px; letter-spacing: -0.025em; font-weight: 600">Macro weekly</h1>{chip('{{shLabel}}')}</div>
<div style="font-size: 13px; color: #8A8A8A; margin-top: 4px">By Brian Otieno · updated 11 Dec · refreshes when its tables change</div></div>
<div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap">{tools}</div>
</div>
<sc-if value="{{{{isExplorer}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fu d1" style="display: flex; gap: 8px; align-items: center; font-size: 13px; color: #8A8A8A">{ic('eyeoff', 14)}1 widget isn’t shown because it uses a table you can’t see.</div></sc-if>
<sc-if value="{{{{editing}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="display: flex; gap: 8px; align-items: center; font-size: 13px; color: #B4B4B4; background: #121212; border: 1px solid #262626; border-radius: 4px; padding: 8px 12px">{ic('drag', 14)}Drag widgets by their handle to move them. Changes save as you go.</div></sc-if>
{grid}'''
    vals = f'''    const ex = ({ROLE_EXPR}) === 'Explorer';
    v.isExplorer = ex; v.showDebt = !ex;
    const ed = !!st.editing && !ex;
    v.editing = ed; v.notEditing = !ed; v.edStyle = ed ? 'dashed' : 'solid'; v.edBd = ed ? '#474747' : '#262626';
    v.startEdit = () => this.setState({{ editing: true }}); v.stopEdit = () => {{ this.setState({{ editing: false }}); this.say('Layout saved.'); }};
    const gone = st.gone || {{}};
    ['kpi', 'usd', 'rem', 'tb', 'auc', 'cpi', 'debt'].forEach(k => v['w_' + k] = {{ show: !gone[k], remove: () => this.setState({{ gone: Object.assign({{}}, (this.state || {{}}).gone, {{ [k]: true }}) }}) }});
    v.addWidget = () => this.say('Pick a table, then Fumbo suggests a chart for it.');
    const rg = st.rg ?? 3;
    for (let i = 0; i < 5; i++) {{ const on = i === rg; v['r' + i] = {{ on: on ? 'true' : 'false', bg: on ? '#262626' : 'transparent', fg: on ? '#EFEFEF' : '#8A8A8A', pick: () => this.setState({{ rg: i }}) }}; }}
    const shared = st.shared ?? true;
    v.sh = this.sw(shared); v.shLabel = shared ? 'Shared with everyone' : 'Only you';
    v.flipShare = () => {{ const s = !((this.state || {{}}).shared ?? true); this.setState({{ shared: s }}); this.say(s ? 'Published. Everyone sees it, limited to the tables they can access.' : 'Unpublished. Only you can see it now.'); }};
    ['du', 'dt', 'dr', 'dc'].forEach(k => v[k] = this.chart(k));
    v.k0 = '129.24'; v.k1 = '7.84%'; v.k2 = '4.4%'; v.k3 = 'US$ 498M';'''
    page('Dashboard.dc.html', 'Fumbo · Macro weekly', shell('dash', [('Dashboards', 'Dashboards.dc.html'), 'Macro weekly'], body), js_vals=vals,
         js_methods=CHART_JS + chart_data_js({'du': du, 'dt': dt, 'dr': dr, 'dc': dc}), props=ROLE_PROP, role_expr=ROLE_EXPR,
         preview_h=1150, extra_css=REVEAL_CSS)

# ---------------------------------------------------------------- Ask
ANSWERS = [
    dict(q='What was inflation in November?', look=['Looking at Consumer price index', 'Reading 12 months of figures', 'Comparing with October'],
         text='Inflation was 4.4% in November 2026, down from 4.6% in October. It has stayed between 4% and 5% for eleven of the last twelve months. Food prices rose less than in October, which pulled the overall rate down.',
         part='cpi'),
    dict(q='Which month had the highest remittances this year?', look=['Looking at Diaspora remittances', 'Adding up each month of 2026'],
         text='November 2026 had the highest remittances this year, at US$ 498 million. That’s 3.1% more than October and 9% more than November 2025. Most of the increase came from North America.',
         part='rem'),
    dict(q='Show fuel prices in Nairobi since June', look=['Looking at Fuel pump prices', 'Picking Nairobi, super petrol', 'Lining up June to December'],
         text='Super petrol in Nairobi has moved between KES 182 and KES 189 a litre since June. EPRA’s December review set it at KES 186.40, about KES 1.20 lower than in November.',
         part='fuel'),
]

def ask():
    cu, du = line_chart('au', WEEK_LABELS, [('KES per US dollar', BLUE, USD)], H=170, dp=2, area=True, xlabels=[0, 13, 26, 39, 51])
    c_cpi, d_cpi = bar_chart('ac', [f'{MONTHS[i % 12]} {25 + i // 12}' for i in range(12, 24)], [round(v, 1) for v in CPI[-12:]], BLUE, H=130, dp=1, unit='%', xlabels=[0, 5, 11], highlight_last=True)
    c_rem, d_rem = bar_chart('ar', [f'{MONTHS[i % 12]} 26' for i in range(12)], REMIT[-12:], BLUE, H=130, unit=' US$ M', xlabels=[0, 5, 11], highlight_last=True)
    c_fuel, d_fuel = line_chart('af', ['Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'], [('Super petrol, Nairobi', BLUE, [184.2, 182.6, 185.1, 188.9, 187.3, 187.6, 186.4])], H=130, dp=2, unit=' KES', xlabels=[0, 2, 4, 6])

    def pin_row(label):
        return f'<div style="display: flex; gap: 6px; margin-top: 8px">{btn("Pin to dashboard", "ghost", icon="pin", on="openPin", size="s")}{btn("", "ghost", icon="link", size="s", aria="Copy a link")}</div>'
    def part(title, sub, inner, pin=True):
        return f'''<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px 16px; margin-top: 10px">
<div style="display: flex; justify-content: space-between; gap: 10px; margin-bottom: 10px"><div><div style="font-weight: 500; font-size: 13px">{title}</div><div style="font-size: 12px; color: #8A8A8A">{sub}</div></div></div>{inner}</div>{pin_row(title) if pin else ''}'''
    def metric(label, value, note):
        return f'<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 10px 12px; min-width: 0"><div style="font-size: 12px; color: #8A8A8A">{label}</div><div class="num" style="font-size: 20px; font-weight: 500">{value}</div><div style="font-size: 11px; color: #8A8A8A">{note}</div></div>'
    def user(text):
        return f'<div style="display: flex; justify-content: flex-end"><div style="background: #1f1f1f; border: 1px solid #2a2a2a; border-radius: 4px; padding: 9px 13px; max-width: 70%">{text}</div></div>'
    def asst(inner):
        return f'<div style="display: flex; gap: 12px"><span style="width: 26px; height: 26px; border-radius: 4px; background: #0B0B0B; box-shadow: inset 0 0 0 1px #262626; display: grid; place-items: center; flex: none">{mark(14)}</span><div style="flex: 1; min-width: 0">{inner}</div></div>'
    def sources(t):
        return f'<div style="display: flex; gap: 6px; align-items: center; flex-wrap: wrap; margin-top: 10px; font-size: 12px; color: #8A8A8A">{ic("db", 12)}Used: {t}</div>'

    a1 = asst(f'''<p style="margin: 0 0 4px">The shilling has been very steady against the dollar this year. It started 2026 at <span class="num">129.42</span> and was at <span class="num">129.24</span> on 11 December — <span style="color: #EFEFEF">0.14% stronger</span>. The weekly rate never moved more than <span class="num">0.35</span> shillings from its average.</p>
<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 10px">{metric('Start of 2026', '129.42', '2 Jan')}{metric('Latest', '129.24', '11 Dec')}{metric('Change', '−0.14%', 'shilling stronger')}</div>
{part('KES per US dollar, 2026', 'Weekly mean rate · Exchange rates', cu)}
{sources('<a href="Table.dc.html" class="lnk" style="color: #B4B4B4">Exchange rates</a> · 52 weekly values · latest 11 Dec')}''')
    comp_rows = ''.join(f'<div style="display: grid; grid-template-columns: 90px minmax(0, 1fr) minmax(0, 1fr) 70px; gap: 10px; padding: 8px 0; border-top: 1px solid #262626; align-items: center; font-size: 13px"><span>{n}</span><span class="num" style="color: #8A8A8A">{a}%</span><span class="num">{b}%</span><span class="num" style="text-align: right; color: {"#338ced" if d > 0 else "#eb6263"}">{"+" if d > 0 else "−"}{abs(d):.2f}</span></div>' for n, a, b, d in [('91-day', '7.62', '7.84', 0.22), ('182-day', '7.80', '8.12', 0.32), ('364-day', '9.17', '9.51', 0.34)])
    a2 = asst(f'''<p style="margin: 0">All three are higher than a year ago. The 364-day bill rose most, by <span class="num">0.34</span> percentage points, and the gap between short and long bills has widened a little.</p>
{part('Treasury bill rates: now vs a year ago', 'Treasury bill auctions · 18 Dec 2025 and 17 Dec 2026', f'<div style="display: grid; grid-template-columns: 90px minmax(0, 1fr) minmax(0, 1fr) 70px; gap: 10px; font-size: 11px; color: #8A8A8A; padding-bottom: 6px" class="num"><span>BILL</span><span>A YEAR AGO</span><span>NOW</span><span style="text-align: right">CHANGE, PP</span></div>{comp_rows}')}
{sources('<a href="Table.dc.html" class="lnk" style="color: #B4B4B4">Treasury bill auctions</a> · 2 auctions')}''')

    dyn_parts = {
        'cpi': f'<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 10px">{metric("November 2026", "4.4%", "year on year")}{metric("October 2026", "4.6%", "year on year")}</div>' + part('Inflation by month', 'Consumer price index · year on year', c_cpi) + sources('Consumer price index · 12 monthly values'),
        'rem': f'<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 10px">{metric("Highest month", "US$ 498M", "November 2026")}{metric("Lowest month", "US$ 431M", "February 2026")}</div>' + part('Remittances by month, 2026', 'Diaspora remittances · US$ millions', c_rem) + sources('Diaspora remittances · 11 monthly values'),
        'fuel': part('Super petrol in Nairobi', 'Fuel pump prices · KES a litre, monthly review', c_fuel) + sources('Fuel pump prices · 7 monthly values for Nairobi'),
    }
    dyn = f'''<sc-for list="{{{{extra}}}}" as="m" hint-placeholder-count="0">
<div style="display: flex; flex-direction: column; gap: 14px">
<div class="fade">{user('{{m.q}}')}</div>
{asst(f"""<sc-if value="{{{{m.thinking}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="display: flex; flex-direction: column; gap: 6px; padding-top: 3px">
<sc-for list="{{{{m.steps}}}}" as="s" hint-placeholder-count="2"><div class="fade" style="display: flex; gap: 8px; align-items: center; font-size: 13px; color: {{{{s.col}}}}"><span style="width: 14px; display: grid; place-items: center">{{{{s.icon}}}}</span>{{{{s.t}}}}</div></sc-for>
</div></sc-if>
<sc-if value="{{{{m.talking}}}}" hint-placeholder-val="{{{{ false }}}}"><p style="margin: 0">{{{{m.shown}}}}<sc-if value="{{{{m.typing}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="caret"></span></sc-if></p></sc-if>
<sc-if value="{{{{m.p_cpi}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fu">{dyn_parts['cpi']}</div></sc-if>
<sc-if value="{{{{m.p_rem}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fu">{dyn_parts['rem']}</div></sc-if>
<sc-if value="{{{{m.p_fuel}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fu">{dyn_parts['fuel']}</div></sc-if>""")}
</div>
</sc-for>'''
    convs = [('Today', [('Shilling vs dollar this year', True), ('Inflation and fuel', False)]), ('This week', [('Remittances by region', False), ('T-bill auction sizes', False)]), ('Earlier', [('Bond yields since 2020', False), ('NSE vs exchange rate', False)])]
    clist = ''
    for g, items in convs:
        clist += f'<div class="num" style="font-size: 10px; color: #8A8A8A; padding: 12px 10px 4px; letter-spacing: .08em">{g.upper()}</div>'
        for n, on in items:
            clist += f'<a href="Ask.dc.html" class="nav-a" style="display: block; padding: 6px 10px; border-radius: 2px; font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; {"background: #171717; color: #EFEFEF" if on else "color: #B4B4B4"}">{n}</a>'
    sugg = ''.join(f'<button type="button" onClick="{{{{sg{i}}}}}" class="btn-s" style="font-size: 12px; padding: 5px 10px; border-radius: 2px; background: #171717; border: 1px solid #262626; color: #B4B4B4; white-space: nowrap">{a["q"]}</button>' for i, a in enumerate(ANSWERS))
    pin_body = f'''<p style="margin: 0 0 12px; color: #B4B4B4">The chart keeps updating as new data arrives.</p>
<div style="display: flex; flex-direction: column; gap: 8px">
<sc-for list="{{{{pinOpts}}}}" as="o" hint-placeholder-count="2"><button type="button" onClick="{{{{o.pick}}}}" aria-pressed="{{{{o.on}}}}" style="text-align: left; display: flex; gap: 10px; align-items: center; padding: 10px 12px; border-radius: 4px; border: 1px solid {{{{o.bd}}}}; background: {{{{o.bg}}}}; color: #EFEFEF"><span style="width: 14px; height: 14px; border-radius: 50%; box-shadow: inset 0 0 0 {{{{o.ring}}}} #338ced; flex: none"></span><span style="flex: 1"><span style="display: block">{{{{o.n}}}}</span><span style="display: block; font-size: 12px; color: #8A8A8A">{{{{o.s}}}}</span></span></button></sc-for>
</div>'''
    pin_dlg = dialog('pinOpen', 'closePin', 'Pin to a dashboard', pin_body, btn('Cancel', 'secondary', on='closePin') + btn('Pin', 'primary', icon='pin', on='doPin'), width=440)
    body = f'''<div style="display: grid; grid-template-columns: 230px minmax(0, 1fr); gap: 20px; align-items: start; margin: -22px -28px -56px">
<aside aria-label="Conversations" style="border-right: 1px solid #1c1c1c; padding: 16px 10px; align-self: stretch">
{btn('New question', 'secondary', icon='plus', extra='; width: 100%')}
{clist}
</aside>
<div style="padding: 22px 28px 24px 0; display: flex; flex-direction: column; gap: 18px; max-width: 860px; width: 100%; min-width: 0; box-sizing: border-box">
<div class="fu"><h1 style="margin: 0; font-size: 22px; letter-spacing: -0.02em; font-weight: 600">Shilling vs dollar this year</h1><div style="font-size: 12px; color: #8A8A8A; margin-top: 2px">Answers use only the tables you can see. Fumbo reads data; it never changes it.</div></div>
{user('How has the shilling moved against the dollar this year?')}
{a1}
{user('Compare Treasury bill rates now with a year ago')}
{a2}
{dyn}
<div style="position: sticky; bottom: 0; padding: 14px 0 6px; background: linear-gradient(rgba(11,11,11,0), #0B0B0B 22%)">
<div style="display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px">{sugg}</div>
<div style="background: #121212; border: 1px solid #2e2e2e; border-radius: 4px; padding: 10px 10px 10px 14px; display: flex; gap: 10px; align-items: flex-end">
<textarea rows="2" value="{{{{qq.v}}}}" onChange="{{{{qq.set}}}}" aria-label="Ask a question about the data" placeholder="Ask about the data in plain words…" style="flex: 1; background: transparent; border: 0; outline: 0; resize: none; color: #EFEFEF; line-height: 1.5; padding: 2px 0"></textarea>
<button type="button" onClick="{{{{send}}}}" aria-label="Send" disabled="{{{{busy}}}}" style="width: 34px; height: 34px; border-radius: 2px; border: 0; background: {{{{sendBg}}}}; color: #0B0B0B; display: grid; place-items: center; flex: none">{ic('up', 16, sw=2.4)}</button>
</div>
<div style="font-size: 11px; color: #8A8A8A; margin-top: 6px; display: flex; gap: 6px; align-items: center">{ic('lock', 11)}Read only — answers can’t change stored data, and never include tables you don’t have access to.</div>
</div>
</div>
</div>
{pin_dlg}'''
    A = json.dumps(ANSWERS, ensure_ascii=False)
    methods = CHART_JS + chart_data_js({'au': du, 'ac': d_cpi, 'ar': d_rem, 'af': d_fuel}) + f'''
  get A() {{ return {A}; }}
  ask(q, idx) {{
    if ((this.state || {{}}).busy) return;
    const A = this.A;
    if (idx == null) {{ const s = q.toLowerCase(); idx = /remit/.test(s) ? 1 : /(fuel|petrol|diesel|pump)/.test(s) ? 2 : 0; }}
    const id = Date.now();
    const item = {{ id, q, a: idx, phase: 'think', step: 0, chars: 0 }};
    const list = ((this.state || {{}}).extra || []).concat([item]);
    this.setState({{ extra: list, busy: true }});
    this.fld('qq', '').set('');
    const fast = !this.motion();
    const upd = (fn) => this.setState({{ extra: ((this.state || {{}}).extra || []).map(m => m.id === id ? Object.assign({{}}, m, fn(m)) : m) }});
    if (fast) {{ upd(() => ({{ phase: 'done', step: 9, chars: 9999 }})); this.setState({{ busy: false }}); return; }}
    let k = 0;
    clearInterval(this._ai);
    this._ai = setInterval(() => {{
      k++;
      const steps = A[idx].look.length;
      if (k <= steps * 9) {{ if (k % 9 === 0) upd(m => ({{ step: m.step + 1 }})); return; }}
      const m = ((this.state || {{}}).extra || []).find(x => x.id === id);
      const total = A[idx].text.length;
      if (m.chars < total) {{ upd(m => ({{ phase: 'talk', chars: Math.min(total, m.chars + 3) }})); return; }}
      upd(() => ({{ phase: 'done' }})); clearInterval(this._ai); this.setState({{ busy: false }});
    }}, 70);
  }}'''
    vals = f'''    const ex = ({ROLE_EXPR}) === 'Explorer';
    ['au', 'ac', 'ar', 'af'].forEach(k => v[k] = this.chart(k));
    v.qq = this.fld('qq', '');
    v.busy = !!st.busy; v.sendBg = st.busy ? '#474747' : '#EFEFEF';
    v.send = () => {{ const q = (this.fld('qq', '').v || '').trim(); if (q) this.ask(q); }};
    this.A.forEach((a, i) => v['sg' + i] = () => this.ask(a.q, i));
    const A = this.A;
    v.extra = (st.extra || []).map(m => {{
      const a = A[m.a];
      const think = m.phase === 'think';
      return {{ q: m.q, thinking: think, talking: !think, typing: m.phase === 'talk', shown: a.text.slice(0, m.chars),
        steps: a.look.slice(0, Math.min(a.look.length, m.step + 1)).map((t, i) => ({{ t: t + (i === m.step ? '…' : ''), col: i === m.step ? '#EFEFEF' : '#8A8A8A', icon: i === m.step ? '◌' : '✓' }})),
        p_cpi: m.phase === 'done' && a.part === 'cpi', p_rem: m.phase === 'done' && a.part === 'rem', p_fuel: m.phase === 'done' && a.part === 'fuel' }};
    }});
    const opts = [['My dashboard', 'Personal · 5 widgets'], ['FX desk', 'Personal · 4 widgets']].concat(ex ? [] : [['Macro weekly', 'Shared with everyone · you can edit it as an admin']]);
    const po = st.po || 0;
    v.pinOpts = opts.map((o, i) => ({{ n: o[0], s: o[1], on: i === po ? 'true' : 'false', bd: i === po ? '#338ced' : '#262626', bg: i === po ? 'rgba(51,140,237,.08)' : '#121212', ring: i === po ? '4px' : '1.5px', pick: () => this.setState({{ po: i }}) }}));
    v.pinOpen = !!st.pinOpen; v.openPin = () => this.setState({{ pinOpen: true }}); v.closePin = () => this.setState({{ pinOpen: false }});
    v.doPin = () => {{ this.setState({{ pinOpen: false }}); this.say('Pinned to ' + opts[po][0] + '.'); }};'''
    page('Ask.dc.html', 'Fumbo · Ask', shell('ask', ['Ask', 'Shilling vs dollar this year'], body), js_vals=vals, js_methods=methods,
         props=ROLE_PROP, role_expr=ROLE_EXPR, preview_h=1450, extra_css=REVEAL_CSS, will_unmount=' clearInterval(this._ai);')

def build():
    dashboards(); dashboard(); ask()
