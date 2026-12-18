#!/usr/bin/env python3
"""Writes every prototype artboard into design/canvas/.

First it refreshes brand.json (the logo and mark outlines the screens draw) from
design/brand/build_brand.py, so the screens always carry the current logo.
Run from anywhere: python3 design/prototype/build.py
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'brand'))
sys.path.insert(0, HERE)

import build_brand as B
B.TOL = 0.08   # lighter outlines; plenty at the sizes the screens use

def tight(sh):
    x0, y0, x1, y1 = sh.bbox()
    return B.path_d(sh, -x0, -y0, 1), round(x1 - x0, 2), round(y1 - y0, 2)

mk, mkw, mkh = tight(B.mark())
lg, lgw, lgh = tight(B.logo())
json.dump(dict(mk=mk, mkw=mkw, mkh=mkh, lg=lg, lgw=lgw, lgh=lgh,
               s16=B.path_d(B.snapped_mark(16, .82)), s32=B.path_d(B.snapped_mark(32, .78))),
          open(os.path.join(HERE, 'brand.json'), 'w'))

import s_auth, s_home, s_live, s_runs, s_appr, s_tasks, s_data, s_dash, s_admin
for m in (s_auth, s_home, s_live, s_runs, s_appr, s_tasks, s_data, s_dash, s_admin):
    m.build()
canvas = os.path.join(HERE, '..', 'canvas')
print('built', len([f for f in os.listdir(canvas) if f.endswith('.dc.html')]), 'artboards in design/canvas')
