"""Measures the brand geometry for the "Logo and icon" board and writes canvas_data.json beside this file.
Run from anywhere: python3 design/brand/board/gen_canvas_data.py"""
import json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
from build_brand import *
import build_brand
build_brand.TOL = 0.05   # a lighter outline is plenty at board sizes

out = {}
r2 = lambda v: round(v, 2)

# the mark, translated so its box starts at 0,0
m = mark()
x0, y0, x1, y1 = m.bbox()
out['MW'], out['MH'] = r2(x1 - x0), r2(y1 - y0)
T = lambda sh: path_d(sh, -x0, -y0, 1)
out['mark'] = T(m)
I = integral(); out['intD'] = T(I)
pm = Shape(); pm.rects = m.rects[:3]; out['pmD'] = T(pm)
# construction numbers, in the translated box
hx, hy, hw, hh = m.rects[0]                       # the plus's horizontal bar
mx, my, mw_, mh_ = m.rects[2]                     # the minus
px, py, pw, ph = m.rects[1]                       # the plus's upright
out['barTop'], out['barBot'] = r2(hy - y0), r2(hy + hh - y0)
out['minusTop'], out['minusBot'] = r2(my - y0), r2(my + mh_ - y0)
out['pmBox'] = [r2(hx - x0), r2(py - y0), r2(hw), r2(my + mh_ - py)]
out['balls'] = [[r2(cx - x0), r2(cy - y0), r2(r)] for cx, cy, r in I.circles]
S0, S1 = I.stem
dx, dy = S1[0] - S0[0], S1[1] - S0[1]; n = math.hypot(dx, dy); ux, uy = dx / n, dy / n
out['stem'] = [r2(S0[0] - ux*14 - x0), r2(S0[1] - uy*14 - y0), r2(S1[0] + ux*14 - x0), r2(S1[1] + uy*14 - y0)]
out['slantDeg'] = round(math.degrees(math.atan2(abs(dx), abs(dy))), 1)
out['barUnits'] = MARK['bar']

# the name alone (only shown crossed out, under Don't) and the logo
nm = name(); a0, b0, a1, b1 = nm.bbox()
out['NW'], out['NH'] = r2(a1 - a0), r2(b1 - b0)
out['name'] = path_d(nm, -a0, -b0, 1)
lg = logo(); l0, t0, l1, t1 = lg.bbox()
out['LW'], out['LH'] = r2(l1 - l0), r2(t1 - t0)
out['logo'] = path_d(lg, -l0, -t0, 1)
# guides for the logo, in its translated box (the name's baseline is y = 0 before translation)
out['lines'] = {k: r2(v - t0) for k, v in (('asc', -WM['asc']), ('xh', -WM['xh']), ('base', 0))}
k = WM['asc'] * LOGO['mark_h'] / (y1 - y0)
mark_w = (x1 - x0) * k
out['markRight'] = r2(mark_w - l0)
out['nameLeft'] = r2(mark_w * (1 + LOGO['gap']) - l0)
out['logoMarkH'] = r2((y1 - y0) * k)
out['nameTop'] = r2(b0 - t0)
out['markTop'] = r2(-WM['asc']/2 - (y1 - y0)*k/2 - t0)
out['markBot'] = r2(-WM['asc']/2 + (y1 - y0)*k/2 - t0)

# small, pixel-snapped sizes
for s, sc in ((32, .78), (24, .82), (16, .82)):
    out[f's{s}'] = path_d(snapped_mark(s, sc))
im = icon_png(16, scale=.82)
cells = []
for yy in range(16):
    for xx in range(16):
        r, g, b, a = im.getpixel((xx, yy))
        bg = (23, 23, 23)
        cells.append('#%02x%02x%02x' % tuple(round(c*a/255 + bg[i]*(1 - a/255)) for i, c in enumerate((r, g, b))))
out['px16'] = cells
json.dump(out, open(os.path.join(HERE, 'canvas_data.json'), 'w'))
print({k: (v if not isinstance(v, (str, list)) else len(v)) for k, v in out.items()})
