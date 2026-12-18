# Chart pieces: responsive SVG lines with an HTML hover layer, HTML bars, sparklines, and sample series.
import json, math, random

def nice(lo, hi, n=4):
    span = hi - lo or abs(hi) or 1
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=10 * mag)
    a = math.floor(lo / step) * step
    b = math.ceil(hi / step) * step
    if a == lo: a -= step * 0.5
    if b == hi: b += step * 0.5
    return a, b, step

def fmtn(v, dp):
    return f'{v:,.{dp}f}'

def _pts(vals, lo, hi, W, H):
    n = len(vals)
    return [(i / (n - 1) * W if n > 1 else W / 2, (1 - (v - lo) / (hi - lo)) * H) for i, v in enumerate(vals)]

def _d(pts):
    return 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in pts)

def line_chart(cid, labels, series, H=220, dp=2, unit='', area=False, xlabels=None, ymin=None, ymax=None, legend=True, yfmt_dp=None):
    """series: [(name, color, values)]. Returns (markup, js-data dict). Hover: this.chart(cid) in JS -> {{cid.*}}."""
    allv = [v for _, _, vs in series for v in vs]
    lo, hi, step = nice(min(allv) if ymin is None else ymin, max(allv) if ymax is None else ymax)
    if ymin is not None: lo = ymin
    W = 1000
    ydp = dp if yfmt_dp is None else yfmt_dp
    grid = ''
    t = lo
    k = 0
    while t <= hi + 1e-9 and k < 12:
        top = (1 - (t - lo) / (hi - lo)) * 100
        grid += (f'<div style="position: absolute; left: 0; right: 0; top: {top:.2f}%; border-top: 1px {"solid #2a2a2a" if k == 0 else "dashed #222222"}"></div>'
                 f'<span class="num" style="position: absolute; right: calc(100% + 8px); top: {top:.2f}%; transform: translateY(-50%); font-size: 10px; color: #8A8A8A; white-space: nowrap">{fmtn(t, ydp)}</span>')
        t += step; k += 1
    paths = ''
    for i, (name, color, vals) in enumerate(series):
        pts = _pts(vals, lo, hi, W, H)
        if area and i == 0:
            paths += f'<path d="{_d(pts)} L{W} {H} L0 {H} Z" fill="{color}" fill-opacity="0.12" stroke="none"></path>'
        paths += f'<path d="{_d(pts)}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"></path>'
    n = len(labels)
    xl = ''
    idxs = xlabels if xlabels is not None else [round(i * (n - 1) / 5) for i in range(6)]
    for i in idxs:
        left = i / (n - 1) * 100 if n > 1 else 50
        tr = '0' if i == 0 else ('-100%' if i == n - 1 else '-50%')
        xl += f'<span class="num" style="position: absolute; left: {left:.2f}%; transform: translateX({tr}); font-size: 10px; color: #8A8A8A; white-space: nowrap">{labels[i]}</span>'
    leg = ''
    if legend and len(series) > 1:
        leg = '<div style="display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: #B4B4B4; margin-bottom: 10px">' + ''.join(
            f'<span style="display: inline-flex; align-items: center; gap: 6px"><span style="width: 10px; height: 2px; background: {c}"></span>{nm}</span>' for nm, c, _ in series) + '</div>'
    m = f'''{leg}<div style="position: relative; height: {H}px; margin-left: 44px">
{grid}
<svg class="reveal" viewBox="0 0 {W} {H}" preserveAspectRatio="none" aria-hidden="true" style="position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible">{paths}</svg>
<sc-if value="{{{{{cid}.on}}}}" hint-placeholder-val="{{{{ false }}}}">
<div style="position: absolute; top: 0; bottom: 0; left: {{{{{cid}.x}}}}%; width: 1px; background: #474747; pointer-events: none"></div>
<sc-for list="{{{{{cid}.rows}}}}" as="p" hint-placeholder-count="1"><span style="position: absolute; left: {{{{{cid}.x}}}}%; top: {{{{p.y}}}}%; width: 8px; height: 8px; margin: -4px 0 0 -4px; border-radius: 50%; background: {{{{p.color}}}}; box-shadow: 0 0 0 2px #171717; pointer-events: none"></span></sc-for>
<div style="position: absolute; top: 4px; left: {{{{{cid}.x}}}}%; transform: translateX({{{{{cid}.tx}}}}); background: #0B0B0B; border: 1px solid #333333; border-radius: 4px; padding: 7px 9px; font-size: 12px; pointer-events: none; white-space: nowrap; z-index: 3; box-shadow: 0 8px 24px rgba(0,0,0,.5)">
<div class="num" style="color: #8A8A8A; font-size: 11px; margin-bottom: 3px">{{{{{cid}.label}}}}</div>
<sc-for list="{{{{{cid}.rows}}}}" as="p" hint-placeholder-count="1"><div style="display: flex; align-items: center; gap: 8px"><span style="width: 8px; height: 8px; border-radius: 2px; background: {{{{p.color}}}}"></span><span style="color: #B4B4B4; flex: 1">{{{{p.name}}}}</span><span class="num" style="color: #EFEFEF; margin-left: 12px">{{{{p.val}}}}</span></div></sc-for>
</div>
</sc-if>
<div onMouseLeave="{{{{{cid}.leave}}}}" style="position: absolute; inset: 0; display: flex; z-index: 2"><sc-for list="{{{{{cid}.cols}}}}" as="c" hint-placeholder-count="12"><span onMouseEnter="{{{{c.enter}}}}" style="flex: 1; height: 100%"></span></sc-for></div>
</div>
<div style="position: relative; height: 16px; margin: 6px 0 0 44px">{xl}</div>'''
    data = {'labels': labels, 'min': lo, 'max': hi, 'dp': dp, 'unit': unit, 'kind': 'line',
            'series': [{'name': nm, 'color': c, 'v': [round(v, 4) for v in vs]} for nm, c, vs in series]}
    return m, data

def bar_chart(cid, labels, values, color, H=160, dp=0, unit='', xlabels=None, highlight_last=False):
    lo, hi, step = nice(0, max(values))
    lo = 0
    grid = ''
    t = 0; k = 0
    while t <= hi + 1e-9 and k < 10:
        top = (1 - t / hi) * 100
        grid += (f'<div style="position: absolute; left: 0; right: 0; top: {top:.2f}%; border-top: 1px {"solid #2a2a2a" if k == 0 else "dashed #222222"}"></div>'
                 f'<span class="num" style="position: absolute; right: calc(100% + 8px); top: {top:.2f}%; transform: translateY(-50%); font-size: 10px; color: #8A8A8A">{fmtn(t, 0)}</span>')
        t += step; k += 1
    n = len(values)
    bw = '56%' if n <= 14 else 'calc(100% - 2px)'
    bars = ''
    for i, v in enumerate(values):
        h = v / hi * 100
        c = color if (not highlight_last or i == n - 1) else color + '99'
        bars += f'<span style="flex: 1; display: flex; align-items: flex-end; justify-content: center; height: 100%"><span class="grow" style="display: block; width: {bw}; height: {h:.2f}%; background: {c}; border-radius: 2px 2px 0 0; animation-delay: {i * 0.02:.2f}s"></span></span>'
    xl = ''
    idxs = xlabels if xlabels is not None else list(range(0, n, max(1, n // 6)))
    for i in idxs:
        left = (i + 0.5) / n * 100
        xl += f'<span class="num" style="position: absolute; left: {left:.2f}%; transform: translateX(-50%); font-size: 10px; color: #8A8A8A; white-space: nowrap">{labels[i]}</span>'
    m = f'''<div style="position: relative; height: {H}px; margin-left: 40px">
{grid}
<div aria-hidden="true" style="position: absolute; inset: 0; display: flex; align-items: flex-end">{bars}</div>
<sc-if value="{{{{{cid}.on}}}}" hint-placeholder-val="{{{{ false }}}}">
<div style="position: absolute; top: 4px; left: {{{{{cid}.x}}}}%; transform: translateX({{{{{cid}.tx}}}}); background: #0B0B0B; border: 1px solid #333333; border-radius: 4px; padding: 7px 9px; font-size: 12px; pointer-events: none; white-space: nowrap; z-index: 3; box-shadow: 0 8px 24px rgba(0,0,0,.5)">
<div class="num" style="color: #8A8A8A; font-size: 11px; margin-bottom: 3px">{{{{{cid}.label}}}}</div>
<sc-for list="{{{{{cid}.rows}}}}" as="p" hint-placeholder-count="1"><div style="display: flex; align-items: center; gap: 8px"><span style="width: 8px; height: 8px; border-radius: 2px; background: {{{{p.color}}}}"></span><span style="color: #B4B4B4">{{{{p.name}}}}</span><span class="num" style="color: #EFEFEF; margin-left: 12px">{{{{p.val}}}}</span></div></sc-for>
</div>
</sc-if>
<div onMouseLeave="{{{{{cid}.leave}}}}" style="position: absolute; inset: 0; display: flex; z-index: 2"><sc-for list="{{{{{cid}.cols}}}}" as="c" hint-placeholder-count="12"><span onMouseEnter="{{{{c.enter}}}}" style="flex: 1; height: 100%"></span></sc-for></div>
</div>
<div style="position: relative; height: 16px; margin: 6px 0 0 40px">{xl}</div>'''
    data = {'labels': labels, 'min': 0, 'max': hi, 'dp': dp, 'unit': unit, 'kind': 'bar',
            'series': [{'name': '', 'color': color, 'v': values}]}
    return m, data

def spark(vals, color='#338ced', w=120, h=32, area=True):
    lo, hi = min(vals), max(vals)
    if hi == lo: hi = lo + 1
    pad = 2
    pts = [(i / (len(vals) - 1) * w, pad + (1 - (v - lo) / (hi - lo)) * (h - 2 * pad)) for i, v in enumerate(vals)]
    d = _d(pts)
    a = f'<path d="{d} L{w} {h} L0 {h} Z" fill="{color}" fill-opacity="0.12"></path>' if area else ''
    return f'<svg viewBox="0 0 {w} {h}" preserveAspectRatio="none" aria-hidden="true" style="width: 100%; height: {h}px; display: block; overflow: visible">{a}<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5" vector-effect="non-scaling-stroke"></path></svg>'

CHART_JS = '''
  nf(v, dp) { return Number(v).toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp }); }
  chart(cid) {
    const D = this.CH[cid]; const st = this.state || {}; const h = st['h_' + cid];
    if (!this._cc) this._cc = {};
    if (!this._cc[cid]) this._cc[cid] = {
      cols: D.labels.map((l, i) => ({ enter: () => this.setState({ ['h_' + cid]: i }) })),
      leave: () => this.setState({ ['h_' + cid]: null })
    };
    const c = this._cc[cid];
    if (h == null) return { on: false, cols: c.cols, leave: c.leave, x: 0, rows: [], label: '', tx: '-50%' };
    const n = D.labels.length;
    const x = D.kind === 'bar' ? (h + 0.5) / n * 100 : (n > 1 ? h / (n - 1) * 100 : 50);
    const rows = D.series.map(s => ({ name: s.name, color: s.color, val: this.nf(s.v[h], D.dp) + D.unit, y: ((1 - (s.v[h] - D.min) / (D.max - D.min)) * 100).toFixed(2) }));
    return { on: true, cols: c.cols, leave: c.leave, x: x.toFixed(2), rows, label: D.labels[h], tx: x > 62 ? 'calc(-100% - 10px)' : '10px' };
  }'''

def chart_data_js(d):
    return f'''
  get CH() {{ return this._CH || (this._CH = {json.dumps(d, separators=(",", ":"))}); }}'''

REVEAL_CSS = '''
.reveal{animation:reveal 1.2s cubic-bezier(.3,.6,.2,1) backwards}
@keyframes reveal{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}
@media (prefers-reduced-motion: reduce){.reveal{animation:none}}
'''

# ---------------------------------------------------------------- sample series (deterministic)
def walk(seed, n, start, sd, drift=0.0, lo=None, hi=None, rev=0.0):
    r = random.Random(seed)
    v = start; out = []
    for i in range(n):
        v += r.gauss(drift, sd) + (start - v) * rev
        if lo is not None: v = max(lo, v)
        if hi is not None: v = min(hi, v)
        out.append(v)
    return out

import datetime as _dt
FRIDAYS = [(_dt.date(2025, 12, 26) + _dt.timedelta(weeks=i)) for i in range(52)]
WEEK_LABELS = [d.strftime('%-d %b') for d in FRIDAYS]
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
M24 = [f'{MONTHS[(i) % 12]} {25 + (i // 12)}' for i in range(24)]   # Jan 25 .. Dec 26

USD = walk(11, 52, 129.42, 0.045, -0.002, rev=0.04)
USD[-1] = 129.24; USD[-2] = 129.31
T91 = walk(21, 52, 7.62, 0.035, 0.005, rev=0.02)
T182 = [v + 0.18 + d for v, d in zip(T91, walk(22, 52, 0, 0.02, rev=0.2))]
T364 = [v + 1.55 + d for v, d in zip(T91, walk(23, 52, 0, 0.03, rev=0.2))]
CPI = walk(31, 24, 4.3, 0.12, 0.0, rev=0.15)
REMIT = [round(v) for v in walk(41, 24, 452, 16, 1.2, rev=0.1)]
NASI = walk(51, 52, 151, 1.4, 0.32, rev=0.0)
FUEL = walk(61, 24, 184.5, 1.2, 0.05, rev=0.08)
