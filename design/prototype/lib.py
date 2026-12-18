# Shared pieces for the Fumbo prototype artboards: page shell, icons, badges, buttons, helmet CSS.
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
BRAND = json.load(open(os.path.join(HERE, 'brand.json')))
OUT = os.path.join(HERE, '..', 'canvas')

# ---------------------------------------------------------------- tokens
BG, PANEL, CARD, INSET, LINE = '#0B0B0B', '#111111', '#171717', '#121212', '#262626'
TEXT, MUTED, SUBTLE, AXIS = '#EFEFEF', '#B4B4B4', '#8A8A8A', '#474747'
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = '#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'
GOOD, WARN, SERIOUS, CRIT = '#0aac23', '#fbb315', '#f18a59', '#dc3c3d'
SERIES = [BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED]
VARS = ('--bg:#0B0B0B;--panel:#111111;--card:#171717;--inset:#121212;--line:#262626;--muted:#B4B4B4;'
        '--subtle:#8A8A8A;--text:#EFEFEF;--blue:#338ced;--up:#338ced;--down:#eb6263;--r:4px;--r-sm:2px')

FONT_LINK = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&amp;family=Geist+Mono:wght@400;500;600&amp;display=swap">'

CSS = r'''
body{margin:0;background:#0B0B0B}
a{color:inherit;text-decoration:none}
.num{font-family:'Geist Mono',ui-monospace,monospace;font-variant-numeric:tabular-nums slashed-zero;font-feature-settings:"zero" 1,"tnum" 1}
button,input,select,textarea{font-family:inherit;font-size:inherit;color:inherit}
button{cursor:pointer}
input::placeholder,textarea::placeholder{color:#8A8A8A}
.t{width:100%;border-collapse:separate;border-spacing:0;overflow:clip;font-size:13px}
.t th,.t td{border-bottom:1px solid #262626;padding:8px 12px;text-align:left;font-weight:400;white-space:nowrap;vertical-align:middle}
.t thead th{color:#8A8A8A;font-weight:500;font-size:11px;text-transform:uppercase;letter-spacing:.04em;background:#121212;padding-top:7px;padding-bottom:7px}
.t tbody tr:last-child td,.t tbody tr:last-child th{border-bottom:0}
.t.d th,.t.d td{padding:6px 12px;font-size:12px}
.t tbody tr:hover td,.t tbody tr:hover th{background:#141414}
.nav-a:hover{background:#171717;color:#EFEFEF}
.btn-s:hover{background:#1d1d1d}
.btn-p:hover{background:#FFFFFF}
.btn-g:hover{color:#EFEFEF;background:#171717}
.card-a:hover{border-color:#3a3a3a;background:#1a1a1a}
.lnk:hover{color:#FFFFFF;text-decoration:underline;text-underline-offset:3px}
.fu{animation:fu .5s cubic-bezier(.2,.7,.2,1) backwards}
.d1{animation-delay:.05s}.d2{animation-delay:.1s}.d3{animation-delay:.15s}.d4{animation-delay:.2s}.d5{animation-delay:.25s}.d6{animation-delay:.3s}
.pop{animation:pop .18s ease-out backwards}
.fade{animation:fadein .2s ease-out backwards}
@keyframes fadein{from{opacity:0}to{opacity:1}}
.live{animation:pulse 1.6s ease-in-out infinite}
.ring{animation:ring 1.6s ease-out infinite}
.spin{animation:spin .9s linear infinite}
.draw{stroke-dasharray:1;animation:draw 1.4s cubic-bezier(.3,.6,.2,1) backwards}
.grow{transform-origin:50% 100%;animation:grow .6s cubic-bezier(.2,.7,.2,1) backwards}
.growx{transform-origin:0 50%;animation:growx .7s cubic-bezier(.2,.7,.2,1) backwards}
.caret{display:inline-block;width:7px;height:14px;background:#EFEFEF;vertical-align:-2px;margin-left:2px;animation:blink 1s steps(1) infinite}
.b1,.b2,.b3{display:inline-block;width:3px;height:3px;border-radius:50%;background:currentColor;margin-left:2px;animation:bounce 1.2s ease-in-out infinite}
.b2{animation-delay:.15s}.b3{animation-delay:.3s}
.sweep{position:absolute;top:0;bottom:0;width:40%;background:linear-gradient(90deg,transparent,rgba(51,140,237,.55),transparent);animation:sweep 1.8s ease-in-out infinite}
.wv{animation:wave 1.4s ease-in-out infinite}
.shim{background:linear-gradient(90deg,#171717 0%,#222 50%,#171717 100%);background-size:200% 100%;animation:shim 1.4s linear infinite}
@keyframes fu{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes pop{from{opacity:0;transform:translateY(-4px) scale(.98)}to{opacity:1;transform:none}}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
@keyframes ring{0%{box-shadow:0 0 0 0 rgba(51,140,237,.6)}100%{box-shadow:0 0 0 7px rgba(51,140,237,0)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}
@keyframes growx{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes blink{50%{opacity:0}}
@keyframes bounce{0%,70%,100%{opacity:.3;transform:none}35%{opacity:1;transform:translateY(-2px)}}
@keyframes sweep{from{left:-40%}to{left:100%}}
@keyframes wave{0%,100%{opacity:.14}50%{opacity:1}}
@keyframes shim{from{background-position:200% 0}to{background-position:0 0}}
@media (prefers-reduced-motion: reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
'''

# ---------------------------------------------------------------- icons (24px stroke)
ICONS = {
 'home': '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"></path>',
 'db': '<ellipse cx="12" cy="5" rx="9" ry="3"></ellipse><path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5"></path><path d="M3 12c0 1.7 4 3 9 3s9-1.3 9-3"></path>',
 'grid': '<rect x="3" y="3" width="7" height="7" rx="1"></rect><rect x="14" y="3" width="7" height="7" rx="1"></rect><rect x="14" y="14" width="7" height="7" rx="1"></rect><rect x="3" y="14" width="7" height="7" rx="1"></rect>',
 'chat': '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2z"></path>',
 'tasks': '<path d="m3 17 2 2 4-4"></path><path d="m3 7 2 2 4-4"></path><path d="M13 6h8M13 12h8M13 18h8"></path>',
 'runs': '<path d="M22 12h-4l-3 9L9 3l-3 9H2"></path>',
 'shield': '<path d="M20 13c0 5-3.5 7.5-7.7 9a1 1 0 0 1-.6 0C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.2-2.7a1.2 1.2 0 0 1 1.6 0C14.5 3.8 17 5 19 5a1 1 0 0 1 1 1z"></path><path d="m9 12 2 2 4-4"></path>',
 'key': '<circle cx="7.5" cy="15.5" r="5.5"></circle><path d="m21 2-9.6 9.6"></path><path d="m15.5 7.5 3 3L22 7l-3-3"></path>',
 'sliders': '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"></path>',
 'users': '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"></path>',
 'bell': '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"></path><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"></path>',
 'search': '<circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path>',
 'plus': '<path d="M12 5v14M5 12h14"></path>',
 'right': '<path d="m9 18 6-6-6-6"></path>',
 'left': '<path d="m15 18-6-6 6-6"></path>',
 'down': '<path d="m6 9 6 6 6-6"></path>',
 'x': '<path d="M18 6 6 18M6 6l12 12"></path>',
 'check': '<path d="M20 6 9 17l-5-5"></path>',
 'pause': '<rect x="6" y="4" width="4" height="16" rx="1"></rect><rect x="14" y="4" width="4" height="16" rx="1"></rect>',
 'play': '<path d="m6 3 14 9-14 9z"></path>',
 'rerun': '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"></path><path d="M21 3v5h-5"></path>',
 'undo': '<path d="M9 14 4 9l5-5"></path><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"></path>',
 'file': '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7z"></path><path d="M14 2v5h6"></path>',
 'globe': '<circle cx="12" cy="12" r="10"></circle><path d="M2 12h20M12 2a15 15 0 0 1 4 10 15 15 0 0 1-4 10 15 15 0 0 1-4-10 15 15 0 0 1 4-10z"></path>',
 'folder': '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.7-.9l-.8-1.2A2 2 0 0 0 7.9 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"></path>',
 'clock': '<circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path>',
 'calendar': '<rect x="3" y="4" width="18" height="18" rx="2"></rect><path d="M16 2v4M8 2v4M3 10h18"></path>',
 'upload': '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><path d="m17 8-5-5-5 5M12 3v12"></path>',
 'pin': '<path d="M12 17v5M9 10.8V4h6v6.8l3 3.2H6z"></path>',
 'up': '<path d="M12 19V5M5 12l7-7 7 7"></path>',
 'arrow': '<path d="M5 12h14M12 5l7 7-7 7"></path>',
 'alert': '<path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3"></path><path d="M12 9v4M12 17h.01"></path>',
 'info': '<circle cx="12" cy="12" r="10"></circle><path d="M12 16v-4M12 8h.01"></path>',
 'eye': '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12"></path><circle cx="12" cy="12" r="3"></circle>',
 'eyeoff': '<path d="M9.9 4.2A9 9 0 0 1 12 4c6.4 0 10 8 10 8a17 17 0 0 1-2.2 3.2M6.6 6.6C3.8 8.4 2 12 2 12s3.6 8 10 8a9.6 9.6 0 0 0 5.4-1.6M2 2l20 20"></path>',
 'drag': '<circle cx="9" cy="6" r="1"></circle><circle cx="15" cy="6" r="1"></circle><circle cx="9" cy="12" r="1"></circle><circle cx="15" cy="12" r="1"></circle><circle cx="9" cy="18" r="1"></circle><circle cx="15" cy="18" r="1"></circle>',
 'trash': '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>',
 'pencil': '<path d="M21.2 6.8a2.8 2.8 0 0 0-4-4L4 16v4h4z"></path>',
 'logout': '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"></path>',
 'table': '<rect x="3" y="3" width="18" height="18" rx="2"></rect><path d="M3 9h18M3 15h18M9 3v18"></path>',
 'mail': '<rect x="2" y="4" width="20" height="16" rx="2"></rect><path d="m22 7-10 6L2 7"></path>',
 'lock': '<rect x="4" y="11" width="16" height="10" rx="2"></rect><path d="M8 11V7a4 4 0 0 1 8 0v4"></path>',
 'more': '<circle cx="5" cy="12" r="1"></circle><circle cx="12" cy="12" r="1"></circle><circle cx="19" cy="12" r="1"></circle>',
 'download': '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><path d="m7 10 5 5 5-5M12 15V3"></path>',
 'link': '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"></path><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"></path>',
 'layers': '<path d="m12 2 10 5-10 5L2 7z"></path><path d="m2 17 10 5 10-5M2 12l10 5 10-5"></path>',
 'filter': '<path d="M22 3H2l8 9.5V19l4 2v-8.5z"></path>',
 'expand': '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"></path>',
 'columns': '<rect x="3" y="3" width="18" height="18" rx="2"></rect><path d="M12 3v18"></path>',
 'cpu': '<rect x="5" y="5" width="14" height="14" rx="2"></rect><path d="M9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"></path>',
 'doc': '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7z"></path><path d="M14 2v5h6M8 13h8M8 17h5"></path>',
 'stop': '<rect x="5" y="5" width="14" height="14" rx="1"></rect>',
}

def ic(name, size=15, color='currentColor', sw=2, style=''):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="flex: none; display: block{(";" + style) if style else ""}">{ICONS[name]}</svg>')

# ---------------------------------------------------------------- logo
def logo(h=18, color=TEXT, label=True):
    """The mark with the name beside it; h is the drawing's full height."""
    a = 'role="img" aria-label="Fumbo"' if label else 'aria-hidden="true"'
    return f'<svg viewBox="0 0 {BRAND["lgw"]} {BRAND["lgh"]}" style="height: {h}px; display: block" {a}><path d="{BRAND["lg"]}" fill="{color}"></path></svg>'

def mark(h=18, color=TEXT):
    return f'<svg viewBox="0 0 {BRAND["mkw"]} {BRAND["mkh"]}" style="height: {h}px; display: block" aria-hidden="true"><path d="{BRAND["mk"]}" fill="{color}"></path></svg>'

def mark_tile(size=28):
    return (f'<span style="width: {size}px; height: {size}px; border-radius: 4px; background: #0B0B0B; box-shadow: inset 0 0 0 1px #262626; '
            f'display: grid; place-items: center; flex: none">{mark(round(size*0.56))}</span>')

# ---------------------------------------------------------------- small parts
def status(kind, extra=''):
    """A run status: a coloured mark plus a word, never colour alone."""
    mk = {
     'running': '<span class="live ring" style="width: 7px; height: 7px; border-radius: 50%; background: #338ced; flex: none"></span>',
     'approval': '<span style="width: 7px; height: 7px; border-radius: 2px; background: #fbb315; flex: none"></span>',
     'queued': '<span style="width: 7px; height: 7px; border-radius: 50%; box-shadow: inset 0 0 0 1px #8A8A8A; flex: none"></span>',
     'completed': '<span style="width: 7px; height: 7px; border-radius: 2px; background: #0aac23; flex: none"></span>',
     'failed': '<span style="width: 7px; height: 7px; border-radius: 2px; background: #dc3c3d; flex: none"></span>',
     'rolled': '<span class="num" style="font-size: 11px; line-height: 1; color: #B4B4B4">↺</span>',
     'cancelled': '<span style="width: 7px; height: 1px; background: #8A8A8A; flex: none"></span>',
     'timedout': '<span style="width: 7px; height: 7px; border-radius: 2px; box-shadow: inset 0 0 0 1px #f18a59; flex: none"></span>',
    }[kind]
    word = {'running': 'Running', 'approval': 'Waiting for approval', 'queued': 'Waiting to start', 'completed': 'Completed',
            'failed': 'Failed', 'rolled': 'Rolled back', 'cancelled': 'Cancelled', 'timedout': 'Timed out'}[kind]
    dots = '<span aria-hidden="true" style="display: inline-flex; align-items: center"><span class="b1"></span><span class="b2"></span><span class="b3"></span></span>' if kind == 'running' else ''
    col = '#EFEFEF' if kind == 'running' else '#B4B4B4'
    return f'<span style="display: inline-flex; align-items: center; gap: 7px; color: {col}; white-space: nowrap">{mk}{word}{dots}{extra}</span>'

def chip(text, mono=False, color=MUTED):
    return f'<span class="{"num" if mono else ""}" style="display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: {color}; border: 1px solid #262626; border-radius: 2px; padding: 1px 7px; white-space: nowrap">{text}</span>'

def btn(label, kind='secondary', href=None, icon=None, on=None, size='m', extra='', aria=None, disabled=None):
    pad = {'s': '4px 9px', 'm': '6px 12px', 'l': '9px 16px'}[size]
    fs = {'s': '12px', 'm': '13px', 'l': '14px'}[size]
    st = {
      'primary': ('btn-p', 'background: #EFEFEF; color: #0B0B0B; border: 0; font-weight: 500'),
      'secondary': ('btn-s', 'background: #171717; color: #EFEFEF; border: 1px solid #262626'),
      'ghost': ('btn-g', 'background: transparent; color: #B4B4B4; border: 0'),
      'danger': ('', 'background: #dc3c3d; color: #FFFFFF; border: 0; font-weight: 600'),
      'blue': ('', 'background: #338ced; color: #0B0B0B; border: 0; font-weight: 600'),
    }[kind]
    inner = (ic(icon, 14) if icon else '') + (f'<span>{label}</span>' if label else '')
    base = f'display: inline-flex; align-items: center; justify-content: center; gap: 7px; padding: {pad}; font-size: {fs}; border-radius: 2px; white-space: nowrap; {st[1]}'
    al = f' aria-label="{aria}"' if aria else ''
    if href:
        return f'<a href="{href}" class="{st[0]}" style="{base}{extra}"{al}>{inner}</a>'
    o = f' onClick="{{{{{on}}}}}"' if on else ''
    d = f' disabled="{{{{{disabled}}}}}"' if disabled else ''
    return f'<button type="button" class="{st[0]}" style="{base}{extra}"{o}{al}{d}>{inner}</button>'

def card(body, pad='16px', extra='', cls=''):
    return f'<div class="{cls}" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: {pad}; min-width: 0{extra}">{body}</div>'

def eyebrow(t):
    return f'<div class="num" style="font-size: 11px; color: #8A8A8A; letter-spacing: .08em; text-transform: uppercase">{t}</div>'

def h1(t, sub=None, right=''):
    s = f'<div style="color: #8A8A8A; font-size: 13px; margin-top: 2px">{sub}</div>' if sub else ''
    return (f'<div class="fu" style="display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap">'
            f'<div style="min-width: 0"><h1 style="margin: 0; font-size: 24px; letter-spacing: -0.025em; font-weight: 600; line-height: 1.2">{t}</h1>{s}</div>'
            f'<div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap">{right}</div></div>')

def avatar(initials, size=24, bg='#262626'):
    return f'<span style="width: {size}px; height: {size}px; border-radius: 50%; background: {bg}; display: grid; place-items: center; font-size: {round(size*0.42)}px; font-weight: 600; color: #EFEFEF; flex: none">{initials}</span>'

def field(label, control, hint=None, id_=None):
    h = f'<span style="font-size: 12px; color: #8A8A8A">{hint}</span>' if hint else ''
    return f'<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px; min-width: 0"><span style="color: #B4B4B4; font-weight: 500">{label}</span>{control}{h}</label>'

INPUT = 'background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 8px 10px; color: #EFEFEF; outline: none; width: 100%; box-sizing: border-box'

def inp(value='', placeholder='', type_='text', extra='', attrs=''):
    v = f' value="{value}"' if value != '' else ''
    return f'<input type="{type_}"{v} placeholder="{placeholder}" style="{INPUT}{extra}"{attrs}>'

def select(options, selected=None, attrs='', extra=''):
    o = ''.join(f'<option{" selected" if x == selected else ""}>{x}</option>' for x in options)
    return f'<select style="{INPUT}; appearance: auto{extra}"{attrs}>{o}</select>'

def toggle(on_hole, click_hole, label, sub=None):
    """A switch built on a real button with aria-pressed."""
    s = f'<div style="font-size: 12px; color: #8A8A8A">{sub}</div>' if sub else ''
    return (f'<div style="display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; padding: 10px 0">'
            f'<div style="min-width: 0"><div style="font-size: 13px">{label}</div>{s}</div>'
            f'<button type="button" aria-pressed="{{{{{on_hole}.on}}}}" aria-label="{label}" onClick="{{{{{click_hole}}}}}" '
            f'style="flex: none; width: 34px; height: 20px; border-radius: 10px; border: 0; padding: 2px; background: {{{{{on_hole}.bg}}}}; display: flex; justify-content: {{{{{on_hole}.just}}}}; transition: background .15s">'
            f'<span style="width: 16px; height: 16px; border-radius: 50%; background: {{{{{on_hole}.knob}}}}"></span></button></div>')

TOGGLE_JS = '''
  sw(on) { return { on: on ? 'true' : 'false', bg: on ? '#338ced' : '#333333', just: on ? 'flex-end' : 'flex-start', knob: on ? '#0B0B0B' : '#8A8A8A' }; }'''

# ---------------------------------------------------------------- shell
NAV = [
  ('explore', [('home', 'Home', 'Home.dc.html', 'home'), ('db', 'Data tables', 'Catalogue.dc.html', 'data'),
               ('grid', 'Dashboards', 'Dashboards.dc.html', 'dash'), ('chat', 'Ask', 'Ask.dc.html', 'ask')]),
  ('admin', [('tasks', 'Tasks', 'Tasks.dc.html', 'tasks'), ('runs', 'Runs', 'Runs.dc.html', 'runs'),
             ('shield', 'Approvals', 'Approvals.dc.html', 'approvals'), ('key', 'Access', 'Access.dc.html', 'access'),
             ('sliders', 'Settings', 'Settings.dc.html', 'settings')]),
]

def nav_item(icon, label, href, key, active):
    on = key == active
    st = 'background: #171717; color: #EFEFEF' if on else 'color: #B4B4B4'
    extra = ''
    if key == 'runs':
        extra = '<span style="margin-left: auto; display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: #8A8A8A" class="num"><span class="live" style="width: 6px; height: 6px; border-radius: 50%; background: #338ced"></span>1 live</span>'
    if key == 'approvals':
        extra = '<span class="num" style="margin-left: auto; font-size: 11px; background: #fbb315; color: #0B0B0B; border-radius: 2px; padding: 0 6px; font-weight: 600">2</span>'
    cur = ' aria-current="page"' if on else ''
    return f'<a href="{href}" class="nav-a" style="display: flex; align-items: center; gap: 9px; padding: 6px 9px; border-radius: 2px; {st}"{cur}>{ic(icon, 15)}{label}{extra}</a>'

NOTIFS = [
  ('approval', 'CBK weekly bulletin needs your approval', '2 changes · run #148 · 42 min left', 'Approval.dc.html', '10:58'),
  ('failed', 'KNBS CPI release failed', 'The source page could not be reached', 'RunFailed.dc.html', '09:12'),
  ('file', 'A new file matches no task', 'watched/cbk/remittances_nov_2026.xlsx', 'Tasks.dc.html', '08:40'),
  ('timedout', 'An approval timed out', 'Treasury bond auctions · run #3 · treated as rejected', 'RunSummary.dc.html', 'Yesterday'),
]

def notif_popover():
    items = ''
    for kind, title, sub, href, when in NOTIFS:
        mk = {'approval': '<span style="width: 8px; height: 8px; border-radius: 2px; background: #fbb315; margin-top: 5px; flex: none"></span>',
              'failed': '<span style="width: 8px; height: 8px; border-radius: 2px; background: #dc3c3d; margin-top: 5px; flex: none"></span>',
              'file': f'<span style="margin-top: 2px; color: #B4B4B4">{ic("file", 13)}</span>',
              'timedout': '<span style="width: 8px; height: 8px; border-radius: 2px; box-shadow: inset 0 0 0 1px #f18a59; margin-top: 5px; flex: none"></span>'}[kind]
        items += (f'<a href="{href}" class="card-a" style="display: flex; gap: 10px; padding: 10px 12px; border-top: 1px solid #262626">{mk}'
                  f'<span style="min-width: 0; flex: 1"><span style="display: block; font-size: 13px">{title}</span>'
                  f'<span style="display: block; font-size: 12px; color: #8A8A8A">{sub}</span></span>'
                  f'<span class="num" style="font-size: 11px; color: #8A8A8A; white-space: nowrap">{when}</span></a>')
    return (f'<sc-if value="{{{{notifOpen}}}}" hint-placeholder-val="{{{{ false }}}}">'
            f'<div class="pop" role="dialog" aria-label="Notifications" style="position: absolute; right: 0; top: 42px; width: 380px; background: #111111; border: 1px solid #262626; border-radius: 4px; box-shadow: 0 16px 40px rgba(0,0,0,.6); z-index: 30; overflow: hidden">'
            f'<div style="display: flex; justify-content: space-between; align-items: center; padding: 10px 12px"><span style="font-weight: 600; font-size: 13px">Notifications</span>'
            f'<span style="font-size: 12px; color: #8A8A8A">Emails go out for the same events</span></div>'
            f'<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}">{items}</sc-if>'
            f'<sc-if value="{{{{isExplorer}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="border-top: 1px solid #262626; padding: 18px 12px; font-size: 13px; color: #8A8A8A">You\'re all caught up. Changes to shared dashboards you can see show up here.</div></sc-if></div></sc-if>')

def shell(active, crumbs, body, role_default='admin'):
    explore = ''.join(nav_item(*it, active) for it in NAV[0][1])
    admin = ''.join(nav_item(*it, active) for it in NAV[1][1])
    users = nav_item('users', 'Users', 'Users.dc.html', 'users', active)
    crumb_html = ''
    for i, c in enumerate(crumbs):
        if isinstance(c, tuple):
            crumb_html += f'<a href="{c[1]}" class="lnk" style="color: #8A8A8A">{c[0]}</a>'
        else:
            crumb_html += f'<span style="color: #EFEFEF">{c}</span>'
        if i < len(crumbs) - 1:
            crumb_html += f'<span style="color: #474747">/</span>'
    return f'''<div style="{VARS}; background: #0B0B0B; color: #EFEFEF; font-family: Geist, system-ui, sans-serif; font-size: 14px; line-height: 1.5; min-height: 100vh; display: flex; flex-wrap: wrap; position: relative">
<nav aria-label="Main" style="flex: 1 1 208px; max-width: 224px; box-sizing: border-box; padding: 14px 10px; display: flex; flex-direction: column; gap: 2px; font-size: 13px; border-right: 1px solid #1c1c1c">
<a href="Home.dc.html" style="padding: 4px 9px 16px; display: block" aria-label="Fumbo home">{logo(18, label=False)}</a>
{explore}
<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}">
<div class="num" style="font-size: 10px; color: #8A8A8A; padding: 14px 9px 4px; letter-spacing: .08em">ADMIN</div>
{admin}
<sc-if value="{{{{isSuper}}}}" hint-placeholder-val="{{{{ true }}}}">{users}</sc-if>
</sc-if>
<div style="flex: 1; min-height: 24px"></div>
<div style="border-top: 1px solid #1c1c1c; padding: 12px 9px 0; display: flex; align-items: center; gap: 9px">
{avatar('{{me.initials}}', 26)}
<div style="min-width: 0; flex: 1"><div style="font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{{{{me.name}}}}</div><div style="font-size: 11px; color: #8A8A8A">{{{{me.role}}}}</div></div>
<a href="SignIn.dc.html" class="btn-g" aria-label="Sign out" style="padding: 6px; border-radius: 2px; color: #8A8A8A">{ic('logout', 14)}</a>
</div>
</nav>
<div style="flex: 999 1 640px; min-width: 0; display: flex; flex-direction: column">
<header style="display: flex; align-items: center; gap: 12px; padding: 10px 24px; border-bottom: 1px solid #1c1c1c; flex-wrap: wrap; position: relative; z-index: 20">
<div style="display: flex; align-items: center; gap: 8px; font-size: 13px; min-width: 0; flex-wrap: wrap">{crumb_html}</div>
<label style="margin-left: auto; display: flex; align-items: center; gap: 8px; background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 5px 9px; color: #8A8A8A; font-size: 13px; width: 300px; max-width: 100%; box-sizing: border-box">{ic('search', 14)}<input aria-label="Search data tables, dashboards and runs" placeholder="Search tables, dashboards, runs" style="background: transparent; border: 0; outline: 0; color: #EFEFEF; width: 100%; padding: 0"><span class="num" style="font-size: 10px; border: 1px solid #262626; border-radius: 2px; padding: 0 4px; white-space: nowrap">⌘ K</span></label>
<div style="position: relative">
<button type="button" onClick="{{{{toggleNotif}}}}" aria-label="Notifications, 4 unread" class="btn-s" style="position: relative; width: 34px; height: 32px; display: grid; place-items: center; background: #171717; border: 1px solid #262626; border-radius: 2px; color: #EFEFEF">{ic('bell', 15)}<sc-if value="{{{{isAdmin}}}}" hint-placeholder-val="{{{{ true }}}}"><span class="num" style="position: absolute; top: -5px; right: -6px; min-width: 16px; height: 16px; border-radius: 8px; background: #338ced; color: #0B0B0B; font-size: 10px; font-weight: 600; display: grid; place-items: center; padding: 0 3px; box-sizing: border-box">4</span></sc-if></button>
{notif_popover()}
</div>
<a href="Ask.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 7px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 6px 11px; font-size: 13px; font-weight: 500">{ic('chat', 14)}Ask</a>
</header>
<main style="padding: 22px 28px 56px; display: flex; flex-direction: column; gap: 18px; min-width: 0">
{body}
</main>
</div>
<sc-if value="{{{{hasToast}}}}" hint-placeholder-val="{{{{ false }}}}">
<div class="pop" role="status" style="position: fixed; top: 64px; right: 24px; z-index: 50; display: flex; align-items: center; gap: 10px; background: #EFEFEF; color: #0B0B0B; border-radius: 4px; padding: 10px 12px 10px 14px; font-size: 13px; box-shadow: 0 16px 40px rgba(0,0,0,.6); max-width: 420px">{ic('check', 15)}<span>{{{{toast}}}}</span><button type="button" onClick="{{{{closeToast}}}}" aria-label="Dismiss" style="background: transparent; border: 0; color: #0B0B0B; padding: 2px; display: grid">{ic('x', 14)}</button></div>
</sc-if>
</div>'''

SHELL_JS = '''
  motion() { return !(typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }
  say(msg) { this.setState({ toast: msg }); clearTimeout(this._toastT); this._toastT = setTimeout(() => this.setState({ toast: '' }), 3800); }
  fld(key, init) {
    const st = this.state || {}; const f = st.f || {};
    const v = key in f ? f[key] : init;
    if (!this._fs) this._fs = {};
    if (!this._fs[key]) this._fs[key] = (e) => { const t = e && e.target; const val = t ? (t.type === 'checkbox' ? t.checked : t.value) : e; this.setState({ f: Object.assign({}, (this.state || {}).f, { [key]: val }) }); };
    return { v, set: this._fs[key] };
  }
  countUp(ms) {
    if (!this.motion()) { this.setState({ t: 1 }); return; }
    const t0 = Date.now();
    this.setState({ t: 0 });
    const step = () => { const p = Math.min(1, (Date.now() - t0) / ms); this.setState({ t: p }); if (p < 1) this._raf = requestAnimationFrame(step); };
    this._raf = requestAnimationFrame(step);
  }
  ease() { const t = (this.state || {}).t; return t == null ? 1 : 1 - Math.pow(1 - t, 3); }
  shell(role) {
    const st = this.state || {};
    const r = role || 'Superuser';
    const names = { Superuser: 'Amina Wanjiru', Admin: 'Brian Otieno', Explorer: 'Grace Njeri' };
    const ini = { Superuser: 'AW', Admin: 'BO', Explorer: 'GN' };
    return {
      isAdmin: r !== 'Explorer', isExplorer: r === 'Explorer', isSuper: r === 'Superuser',
      me: { name: names[r], first: names[r].split(' ')[0], initials: ini[r], role: r },
      notifOpen: !!st.notifOpen,
      toggleNotif: () => this.setState({ notifOpen: !(this.state || {}).notifOpen }),
      toast: st.toast || '', hasToast: !!st.toast,
      closeToast: () => this.setState({ toast: '' })
    };
  }'''

# Each artboard's height on the canvas: its content height at 1440 wide, at least 900.
BOARD_H = {'Access': 900, 'Approval': 1120, 'Approvals': 900, 'Ask': 1270, 'Catalogue': 1240, 'ChangePassword': 900,
           'Dashboard': 1240, 'Dashboards': 900, 'Home': 1200, 'RunFailed': 940, 'RunLive': 1270, 'RunSummary': 900,
           'Runs': 900, 'Settings': 970, 'Setup': 900, 'SignIn': 900, 'SignUp': 900, 'Table': 1000, 'Task': 900,
           'TaskNew': 1170, 'Tasks': 900, 'Users': 900}

def page(fname, title, body_markup, js_vals='', js_methods='', props=None, preview_h=1000, extra_css='', role_expr="'Superuser'", did_mount='', will_unmount=''):
    """Writes one artboard. body_markup is the whole thing inside <x-dc> after the helmet."""
    props = dict(props or {})
    props['$preview'] = {'width': 1440, 'height': BOARD_H.get(fname[:-len('.dc.html')], preview_h)}
    dp = json.dumps(props, ensure_ascii=False).replace('&', '&amp;').replace("'", '&#39;')
    mount = f'''
  componentDidMount() {{{did_mount}
  }}
  componentWillUnmount() {{ clearTimeout(this._toastT); cancelAnimationFrame(this._raf);{will_unmount}
  }}'''
    html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
{FONT_LINK}
<style>{CSS}{extra_css}</style>
</helmet>
{body_markup}
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{dp}'>
class Component extends DCLogic {{{SHELL_JS}{TOGGLE_JS}{js_methods}{mount}
  renderVals() {{
    const st = this.state || {{}};
    const v = {{}};
{js_vals}
    return Object.assign(this.shell({role_expr}), v);
  }}
}}
</script>
</body>
</html>
'''
    with open(os.path.join(OUT, fname), 'w') as f:
        f.write(html)
    return fname


def dialog(open_hole, close_hole, title, body, actions, width=480):
    return f'''<sc-if value="{{{{{open_hole}}}}}" hint-placeholder-val="{{{{ false }}}}">
<div style="position: fixed; inset: 0; z-index: 60; display: grid; place-items: center; padding: 24px">
<div class="fade" aria-hidden="true" style="position: absolute; inset: 0; background: rgba(0,0,0,.7)"></div>
<div class="pop" role="dialog" aria-modal="true" aria-label="{title}" style="position: relative; width: 100%; max-width: {width}px; max-height: calc(100vh - 48px); overflow: auto; background: #111111; border: 1px solid #2e2e2e; border-radius: 4px; box-shadow: 0 24px 64px rgba(0,0,0,.7); text-align: left">
<div style="display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 14px 16px; border-bottom: 1px solid #262626"><h2 style="margin: 0; font-size: 16px; font-weight: 600; letter-spacing: -0.01em">{title}</h2><button type="button" onClick="{{{{{close_hole}}}}}" aria-label="Close" class="btn-g" style="background: transparent; border: 0; color: #8A8A8A; padding: 4px; border-radius: 2px; display: grid">{ic('x', 15)}</button></div>
<div style="padding: 16px; font-size: 14px">{body}</div>
<div style="display: flex; justify-content: flex-end; gap: 8px; padding: 12px 16px; border-top: 1px solid #262626; flex-wrap: wrap">{actions}</div>
</div></div></sc-if>'''
