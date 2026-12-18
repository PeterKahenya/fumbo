"""Fills Logo.tpl.html with canvas_data.json and writes the board to design/canvas/Logo.dc.html.
Run gen_canvas_data.py first. From anywhere: python3 design/brand/board/build_canvas.py"""
import json, os
here = os.path.dirname(os.path.abspath(__file__))
d = json.load(open(os.path.join(here, 'canvas_data.json')))
t = open(os.path.join(here, 'Logo.tpl.html')).read()
f = lambda v: f"{v:.2f}".rstrip('0').rstrip('.')
L = d['lines']
rep = {
 '__LW__': f(d['LW']), '__LH__': f(d['LH']), '__MW__': f(d['MW']), '__MH__': f(d['MH']), '__NW__': f(d['NW']), '__NH__': f(d['NH']),
 '__ST0X__': f(d['stem'][0]), '__ST0Y__': f(d['stem'][1]), '__ST1X__': f(d['stem'][2]), '__ST1Y__': f(d['stem'][3]),
 '__SLX__': f(d['stem'][2] - 6), '__SLANT__': f(d['slantDeg']),
 '__B0X__': f(d['balls'][0][0]), '__B0Y__': f(d['balls'][0][1]), '__B1X__': f(d['balls'][1][0]), '__B1Y__': f(d['balls'][1][1]), '__BR__': f(d['balls'][0][2] + 0.8),
 '__PMX__': f(d['pmBox'][0]), '__PMY__': f(d['pmBox'][1]), '__PMW__': f(d['pmBox'][2]), '__PMH__': f(d['pmBox'][3]), '__PMLY__': f(d['pmBox'][1] + d['pmBox'][3] + 5),
 '__BART__': f(d['barTop']), '__BARB__': f(d['barBot']), '__MINT__': f(d['minusTop']), '__MINB__': f(d['minusBot']),
 '__WLY__': f((d['barBot'] + d['minusTop'])/2 - 0.5), '__WLY2__': f((d['barBot'] + d['minusTop'])/2 + 3.6), '__BARU__': f(d['barUnits']),
 '__LWG__': f(d['LW'] + 78), '__LWE__': f(d['LW'] + 8),
 '__ASC__': f(L['asc']), '__XH__': f(L['xh']), '__BASE__': f(L['base']),
 '__ASC_T__': f(L['asc'] - 1.2), '__XH_T__': f(L['xh'] - 1.2), '__BASE_T__': f(L['base'] - 1.2),
 '__MR__': f(d['markRight']), '__NL__': f(d['nameLeft']), '__GAPX__': f((d['markRight'] + d['nameLeft'])/2), '__GAPY__': f(d['LH'] + 7),
 '__GAPLY__': f(d['LH'] + 13), '__NT__': f(d['nameTop']), '__MT__': f(d['markTop']), '__MB__': f(d['markBot']),
 '__CSW__': f(d['MW'] + 68), '__CSH__': f(d['MH'] + 68), '__CSRW__': f(d['MW'] + 62), '__CSRH__': f(d['MH'] + 62),
 '__H__': '4140',
}
for k, v in rep.items(): t = t.replace(k, v)
keep = {k: d[k] for k in ('mark', 'logo', 'name', 'intD', 'pmD', 's32', 's24', 's16', 'px16')}
t = t.replace('__DATA__', json.dumps(keep, separators=(',', ':')))
assert '__' not in t.replace('__init__', ''), [l for l in t.split('\n') if '__' in l][:3]
out = os.path.join(here, '..', '..', 'canvas', 'Logo.dc.html')
open(out, 'w').write(t)
print(len(t), os.path.normpath(out))
