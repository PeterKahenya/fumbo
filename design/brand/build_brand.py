#!/usr/bin/env python3
"""Fumbo brand geometry and exports.

Builds the mark (an integral sign beside a plus-minus), the name "fumbo" in custom
geometric lettering, the logo (the mark with the name beside it) and the app icons.
Every shape is a filled outline, so the SVGs need no fonts or strokes.

Usage:  python3 design/brand/build_brand.py design/brand
        (needs Pillow for the PNG and ICO files)
"""
import math, os, sys

# ---------------------------------------------------------------- geometry

def cubic(p0, p1, p2, p3, n=120):
    out = []
    for i in range(n + 1):
        t = i / n; a = (1-t)**3; b = 3*(1-t)**2*t; c = 3*(1-t)*t**2; d = t**3
        out.append((a*p0[0]+b*p1[0]+c*p2[0]+d*p3[0], a*p0[1]+b*p1[1]+c*p2[1]+d*p3[1]))
    return out

def seg(p0, p1, n=60):
    return [(p0[0]+(p1[0]-p0[0])*i/n, p0[1]+(p1[1]-p0[1])*i/n) for i in range(n+1)]

def ell(cx, cy, rx, ry, a0, a1, n=120):
    return [(cx + rx*math.cos(math.radians(a0+(a1-a0)*i/n)), cy + ry*math.sin(math.radians(a0+(a1-a0)*i/n))) for i in range(n+1)]

def area(p):
    return sum(p[i][0]*p[(i+1) % len(p)][1] - p[(i+1) % len(p)][0]*p[i][1] for i in range(len(p))) / 2

class Shape:
    """Filled parts: polys (solid), rings (outer, hole), rects (x, y, w, h), circles (cx, cy, r)."""
    def __init__(self):
        self.polys, self.rings, self.rects, self.circles = [], [], [], []
    def parts(self):
        return self.polys + [o for o, _ in self.rings]
    def bbox(self):
        xs, ys = [], []
        for p in self.parts():
            xs += [q[0] for q in p]; ys += [q[1] for q in p]
        for x, y, w, h in self.rects: xs += [x, x+w]; ys += [y, y+h]
        for cx, cy, r in self.circles: xs += [cx-r, cx+r]; ys += [cy-r, cy+r]
        return min(xs), min(ys), max(xs), max(ys)
    def add(self, o, dx=0, dy=0, k=1, flip=False):
        f = (lambda x, y: (x*k+dx, (-y if flip else y)*k+dy))
        for p in o.polys: self.polys.append([f(x, y) for x, y in p])
        for a, b in o.rings: self.rings.append(([f(x, y) for x, y in a], [f(x, y) for x, y in b]))
        for x, y, w, h in o.rects:
            X, Y = f(x, y + h if flip else y); self.rects.append((X, Y, w*k, h*k))
        for cx, cy, r in o.circles:
            X, Y = f(cx, cy); self.circles.append((X, Y, r*k))
        return self
    def transformed(self, dx, dy, k):
        return Shape().add(self, dx, dy, k)

def outline(pts, wfun):
    L = [0.0]
    for i in range(1, len(pts)): L.append(L[-1] + math.dist(pts[i-1], pts[i]))
    tot = L[-1]; left, right = [], []
    for i, p in enumerate(pts):
        a = pts[max(i-1, 0)]; b = pts[min(i+1, len(pts)-1)]
        dx, dy = b[0]-a[0], b[1]-a[1]; n = math.hypot(dx, dy) or 1
        nx, ny = -dy/n, dx/n; w = wfun(L[i]/tot)/2
        left.append((p[0]+nx*w, p[1]+ny*w)); right.append((p[0]-nx*w, p[1]-ny*w))
    return left + right[::-1]

def integral(height=84, slant=9, hook=20, dip=13, rise=3, wmin=6, wmax=13.5, power=1.3, ball=7.2):
    """Contrast integral sign: thick in the middle, thinnest in the hooks, swelling into ball terminals.
    Stem centred on x=0, y from 0 to height."""
    yt, yb = dip + 1, height - dip - 1
    S0 = (-slant/2, yb); S1 = (slant/2, yt)
    ux, uy = S1[0]-S0[0], S1[1]-S0[1]; n = math.hypot(ux, uy); ux, uy = ux/n, uy/n
    T1 = (S1[0] + hook, yt + rise); T0 = (S0[0] - hook, yb - rise)
    top = cubic(S1, (S1[0]+ux*dip*1.05, S1[1]+uy*dip*1.05), (T1[0]+1, 0), T1)
    bot = cubic(T0, (T0[0]-1, height), (S0[0]-ux*dip*1.05, S0[1]-uy*dip*1.05), S0)
    pts = bot + seg(S0, S1)[1:] + top[1:]
    wf = lambda s: wmin + (wmax-wmin) * (math.sin(math.pi*s) ** power)
    sh = Shape(); sh.polys.append(outline(pts, wf))
    if ball:
        # Ball terminals: each ball's outer edge runs flush with the hook's outer contour,
        # so the ball hangs into the curl (the usual construction for a lachrymal terminal).
        for end, a, b in ((pts[0], pts[6], pts[12]), (pts[-1], pts[-7], pts[-13])):
            ax, ay = end; bx, by = a; cx_, cy_ = b
            d = 2*(ax*(by-cy_) + bx*(cy_-ay) + cx_*(ay-by))
            ux_ = ((ax*ax+ay*ay)*(by-cy_) + (bx*bx+by*by)*(cy_-ay) + (cx_*cx_+cy_*cy_)*(ay-by)) / d
            uy_ = ((ax*ax+ay*ay)*(cx_-bx) + (bx*bx+by*by)*(ax-cx_) + (cx_*cx_+cy_*cy_)*(bx-ax)) / d
            tx, ty = ax - bx, ay - by; tn = math.hypot(tx, ty); tx, ty = tx/tn, ty/tn
            nx, ny = -ty, tx
            if (ux_-ax)*nx + (uy_-ay)*ny < 0: nx, ny = -nx, -ny
            off = ball - wmin/2
            sh.circles.append((ax + nx*off + tx*ball*0.15, ay + ny*off + ty*ball*0.15, ball))
    sh.stem = (S0, S1)
    return sh

def stem_x(stem, y):
    S0, S1 = stem; t = (y - S0[1]) / (S1[1] - S0[1])
    return S0[0] + (S1[0]-S0[0]) * t

# ---------------------------------------------------------------- the mark

MARK = dict(bar=11.5, pm=31, gap=6.5, tuck=2, drop=2)

def mark(p=MARK, weight=1.0):
    """The integral sign and the plus-minus. weight > 1 thickens the integral for small sizes."""
    I = integral(wmin=6*weight, wmax=13.5*weight, ball=7.2*min(weight, 1.15))
    out = Shape().add(I)
    ib = I.bbox(); w = p['bar']; s = p['pm']
    ph = s + p['gap'] + w
    px = ib[2] + p['tuck']
    py = (ib[1] + ib[3]) / 2 - ph/2 + p['drop']
    c = s / 2
    out.rects += [(px, py + c - w/2, s, w), (px + c - w/2, py, w, s), (px, py + s + p['gap'], s, w)]
    return out

# ---------------------------------------------------------------- the name (y up, baseline 0, then flipped)

WM = dict(xh=50, asc=73, W=10.5, ov=1.2, hw=0.88, rw=1.04, gaps=(10, 12.5, 12.5, 8),
          f_r=19, f_left=8, f_bar=11, f_end=35)

def g_o(p):
    R = p['xh']/2 + p['ov']; g = Shape(); cx, cy = R, p['xh']/2
    g.rings.append((ell(cx, cy, R, R, 0, 360), ell(cx, cy, R - p['W']*p['rw'], R - p['W']*p['hw'], 360, 0)))
    return g

def g_b(p):
    g = g_o(p); g.rects.append((0, 0, p['W'], p['asc'])); return g

def band(cx, cy, ro, rix, riy, a0, a1):
    return ell(cx, cy, ro, ro, a0, a1) + ell(cx, cy, rix, riy, a1, a0)

def g_u(p):
    W, xh = p['W'], p['xh']; R = xh/2 + p['ov']*0.6; cy = R - p['ov']
    g = Shape()
    g.polys.append(band(R, cy, R, R - W, R - W*p['hw'], 180, 360))
    g.rects += [(0, cy, W, xh - cy), (2*R - W, 0, W, xh)]
    return g

def g_m(p):
    W, xh = p['W'], p['xh']; r = xh/2 - 3; cy = xh + p['ov'] - r
    g = Shape()
    g.rects.append((0, 0, W, xh))
    g.polys.append(band(r, cy, r, r - W, r - W*p['hw'], 0, 180)); g.rects.append((2*r - W, 0, W, cy))
    g.polys.append(band(3*r - W, cy, r, r - W, r - W*p['hw'], 0, 180)); g.rects.append((4*r - 2*W, 0, W, cy))
    return g

def g_f(p):
    # a geometric f: a straight stem that bends right into a hook, and a crossbar under the x-height
    W, xh = p['W'], p['xh']
    R, s0 = p['f_r'], p['f_left']
    cx, cy = s0 + R, p['asc'] + p['ov']*0.5 - R
    g = Shape()
    g.rects.append((s0, 0, W, cy))
    g.polys.append(band(cx, cy, R, R - W, R - W*p['hw'], 180, p['f_end']))
    bt = W * 0.86
    g.rects.append((s0 - p['f_left'], xh - bt, p['f_left'] + W + p['f_bar'], bt))
    g.bar_end = s0 + W + p['f_bar']
    return g

def name(p=WM):
    """The word fumbo. It is only ever shown beside the mark, as the logo."""
    out = Shape(); x = 0
    for i, g in enumerate([g_f(p), g_u(p), g_m(p), g_b(p), g_o(p)]):
        bx0, _, bx1, _ = g.bbox(); dx = x - bx0
        out.add(g, dx, 0, 1, flip=True)
        right = (g.bar_end if i == 0 else bx1) + dx
        x = right + (p['gaps'][i] if i < len(p['gaps']) else 0)
    return out

LOGO = dict(mark_h=1.25, gap=0.4)

def logo(p=LOGO):
    """The mark with the name to its right. The mark is mark_h times the name's ascender tall,
    centred on the band between the baseline and the ascender; gap is in mark widths."""
    m, n = mark(), name()
    mx0, my0, mx1, my1 = m.bbox(); nx0, ny0, nx1, ny1 = n.bbox()
    k = WM['asc'] * p['mark_h'] / (my1 - my0)
    mid = -WM['asc'] / 2                      # the name is drawn with y down, baseline at 0
    dy = mid - (my0 + my1) / 2 * k
    out = Shape().add(m, -mx0*k, dy, k)
    out.add(n, (mx1 - mx0)*k * (1 + p['gap']) - nx0, 0, 1)
    return out

# ---------------------------------------------------------------- SVG output

def simplify(p, tol):
    """Ramer-Douglas-Peucker on a closed ring; tol is in the shape's own units."""
    if len(p) < 4: return p
    def rdp(pts):
        a, b = pts[0], pts[-1]; dx, dy = b[0]-a[0], b[1]-a[1]; n = math.hypot(dx, dy) or 1e-9
        i_max, d_max = 0, -1
        for i in range(1, len(pts)-1):
            d = abs(dy*pts[i][0] - dx*pts[i][1] + b[0]*a[1] - b[1]*a[0]) / n
            if d > d_max: i_max, d_max = i, d
        if d_max > tol:
            return rdp(pts[:i_max+1])[:-1] + rdp(pts[i_max:])
        return [a, b]
    half = len(p)//2
    return rdp(p[:half+1])[:-1] + rdp(p[half:] + [p[0]])[:-1]

TOL = 0.012

def _ring_d(p, k, dx, dy):
    p = simplify(p, TOL)
    return "M" + "L".join(f"{x*k+dx:.2f} {y*k+dy:.2f}" for x, y in p) + "Z"

def path_d(sh, dx=0, dy=0, k=1):
    out = []
    for p in sh.polys:
        if area(p) < 0: p = p[::-1]
        out.append(_ring_d(p, k, dx, dy))
    for o, h in sh.rings:
        if area(o) < 0: o = o[::-1]
        if area(h) > 0: h = h[::-1]
        out += [_ring_d(o, k, dx, dy), _ring_d(h, k, dx, dy)]
    for x, y, w, hh in sh.rects:
        X, Y, Wd, H = x*k+dx, y*k+dy, w*k, hh*k
        out.append(f"M{X:.2f} {Y:.2f}H{X+Wd:.2f}V{Y+H:.2f}H{X:.2f}Z")
    for cx, cy, r in sh.circles:
        X, Y, R = cx*k+dx, cy*k+dy, r*k
        out.append(f"M{X-R:.2f} {Y:.2f}a{R:.2f} {R:.2f} 0 1 1 {2*R:.2f} 0a{R:.2f} {R:.2f} 0 1 1 {-2*R:.2f} 0Z")
    return "".join(out)

def fit(sh, box_w, box_h, pad_x, pad_y=None):
    """Scale and centre a shape in a box; returns (dx, dy, k)."""
    pad_y = pad_x if pad_y is None else pad_y
    x0, y0, x1, y1 = sh.bbox(); w, h = x1-x0, y1-y0
    k = min((box_w-2*pad_x)/w, (box_h-2*pad_y)/h)
    return (box_w - w*k)/2 - x0*k, (box_h - h*k)/2 - y0*k, k

# ---------------------------------------------------------------- PNG output (Pillow)

def mask(sh, size_w, size_h, dx, dy, k, ss=8):
    from PIL import Image, ImageDraw, ImageChops
    W, H = size_w*ss, size_h*ss
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    S = lambda x, y: ((x*k+dx)*ss, (y*k+dy)*ss)
    for p in sh.polys: d.polygon([S(x, y) for x, y in p], fill=255)
    for x, y, w, h in sh.rects:
        d.polygon([S(x, y), S(x+w, y), S(x+w, y+h), S(x, y+h)], fill=255)
    for cx, cy, r in sh.circles:
        X, Y = S(cx, cy); R = r*k*ss; d.ellipse([X-R, Y-R, X+R, Y+R], fill=255)
    for o, h in sh.rings:
        t = Image.new("L", (W, H), 0); td = ImageDraw.Draw(t)
        td.polygon([S(x, y) for x, y in o], fill=255); td.polygon([S(x, y) for x, y in h], fill=0)
        m = ImageChops.lighter(m, t); d = ImageDraw.Draw(m)
    return m.resize((size_w, size_h), Image.BOX)

def hex_rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def tile_mask(size, radius, ss=8):
    from PIL import Image, ImageDraw
    m = Image.new("L", (size*ss, size*ss), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size*ss-1, size*ss-1], radius=radius*ss, fill=255)
    return m.resize((size, size), Image.BOX)

def snapped_mark(size, scale):
    """The mark placed in a size x size square. Below 64px the bars are snapped to whole pixels
    (at least 2px thick, symmetric plus) so the plus-minus stays crisp in a browser tab."""
    weight = 1.0 if size >= 64 else 1.12 if size > 24 else 1.25
    sh = mark(weight=weight)
    x0, y0, x1, y1 = sh.bbox(); w, h = x1-x0, y1-y0
    k = size*scale / max(w, h)
    dx = (size - w*k)/2 - x0*k; dy = (size - h*k)/2 - y0*k
    placed = sh.transformed(dx, dy, k)
    if size >= 64:
        return placed
    p = MARK
    plus_h, plus_v, minus = placed.rects
    t = max(2, round(p['bar']*k))
    s = max(t + 4, round(p['pm']*k))
    if (s - t) % 2: s += 1
    g = max(1, round(p['gap']*k))
    px = round(plus_h[0] + (plus_h[2] - s)/2)
    mid = (plus_v[1] + minus[1] + minus[3]) / 2
    py = round(mid - (s + g + t)/2)
    c = (s - t)//2
    placed.rects = [(px, py + c, s, t), (px + c, py, t, s), (px, py + s + g, s, t)]
    return placed

def icon_png(size, fg="#EFEFEF", bg="#0B0B0B", radius_frac=0.125, scale=0.70, ss=None):
    """Square icon: the mark centred on a tile. bg=None gives a transparent background; radius_frac=0 gives a full-bleed square."""
    from PIL import Image
    ss = ss or (16 if size <= 64 else 4)
    sh = snapped_mark(size, scale)
    m = mask(sh, size, size, 0, 0, 1, ss)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if bg:
        img.paste(hex_rgb(bg) + (255,), (0, 0, size, size), tile_mask(size, size*radius_frac) if radius_frac else None)
    img.paste(Image.new("RGBA", (size, size), hex_rgb(fg) + (255,)), (0, 0), m)
    return img


# ---------------------------------------------------------------- files

INK, PAPER, TILE = "#0B0B0B", "#EFEFEF", "#0B0B0B"

def tight_svg(sh, fill, pad=0):
    x0, y0, x1, y1 = sh.bbox()
    w, h = x1 - x0 + 2*pad, y1 - y0 + 2*pad
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.2f} {h:.2f}" fill="{fill}">'
            f'<path d="{path_d(sh, pad - x0, pad - y0, 1)}"/></svg>\n')

def favicon_svg():
    """16-unit icon drawn on the pixel grid, so it is sharp at 16, 32 and 48 px."""
    sh = snapped_mark(16, 0.82)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
            f'<rect width="16" height="16" rx="2" fill="{TILE}"/>'
            f'<path fill="{PAPER}" d="{path_d(sh)}"/></svg>\n')

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f: f.write(text)

def build(out):
    from PIL import Image
    m, lg = mark(), logo()
    for nm, sh in (("fumbo-mark", m), ("fumbo-logo", lg)):
        write(os.path.join(out, "logo", f"{nm}.svg"), tight_svg(sh, "currentColor"))
        write(os.path.join(out, "logo", f"{nm}-black.svg"), tight_svg(sh, INK))
        write(os.path.join(out, "logo", f"{nm}-white.svg"), tight_svg(sh, PAPER))
    # transparent PNGs of the logo for documents and slides
    for nm, sh, width in (("fumbo-mark", m, 1024), ("fumbo-logo", lg, 2048)):
        x0, y0, x1, y1 = sh.bbox(); k = width / (x1 - x0); h = round((y1 - y0) * k)
        msk = mask(sh, width, h, -x0*k, -y0*k, k, ss=4)
        for tone, colour in (("black", INK), ("white", PAPER)):
            img = Image.new("RGBA", (width, h), hex_rgb(colour) + (0,)); img.putalpha(msk)
            os.makedirs(os.path.join(out, "logo", "png"), exist_ok=True)
            img.save(os.path.join(out, "logo", "png", f"{nm}-{tone}.png"), optimize=True)
    icons = os.path.join(out, "icons"); os.makedirs(icons, exist_ok=True)
    # browser tab: 16/32/48 drawn on the pixel grid, in one .ico, plus an SVG for sharp high-DPI tabs
    sizes = ((16, .82), (32, .78), (48, .74))
    frames = [icon_png(s, scale=sc) for s, sc in sizes]
    frames[-1].save(os.path.join(icons, "favicon.ico"), sizes=[(s, s) for s, _ in sizes], append_images=frames[:-1])
    write(os.path.join(icons, "icon.svg"), favicon_svg())
    # home screens: iOS masks its own corners, so the Apple icon is full-bleed
    icon_png(180, radius_frac=0, scale=0.62).save(os.path.join(icons, "apple-icon.png"), optimize=True)
    icon_png(192, scale=0.66).save(os.path.join(icons, "icon-192.png"), optimize=True)
    icon_png(512, scale=0.66).save(os.path.join(icons, "icon-512.png"), optimize=True)
    # maskable: the mark stays inside the 80% safe circle whatever shape the launcher cuts
    icon_png(512, radius_frac=0, scale=0.52).save(os.path.join(icons, "icon-maskable-512.png"), optimize=True)
    # avatars (GitHub, Slack, Google Workspace) are often cut to a circle, so the same safe zone applies
    icon_png(1024, radius_frac=0, scale=0.56).save(os.path.join(icons, "avatar-1024.png"), optimize=True)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    build(sys.argv[1])
    print("wrote", sys.argv[1])
