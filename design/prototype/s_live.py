# The live run monitor: CBK weekly bulletin, run #148.
import json
from lib import *

LIVE_CSS = '''
.dot{width:7px;height:7px;border-radius:50%;transition:background .25s,box-shadow .25s}
.logline{animation:login .35s cubic-bezier(.2,.7,.2,1) backwards}
@keyframes login{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.bump{animation:bump .9s ease-out backwards}
@keyframes bump{0%{opacity:0;transform:translateY(4px)}20%{opacity:1;transform:none}80%{opacity:1}100%{opacity:0;transform:translateY(-6px)}}
.flash td,.flash th{animation:flash 1.6s ease-out backwards}
@keyframes flash{from{background:rgba(51,140,237,.22)}to{background:transparent}}
.scanhead{animation:scanhead 1.1s ease-in-out infinite alternate}
@keyframes scanhead{from{transform:translateY(0)}to{transform:translateY(-3px)}}
.skim{position:absolute;top:0;bottom:0;width:18%;background:linear-gradient(90deg,transparent,rgba(51,140,237,.18),transparent);animation:skim 1.1s linear infinite}
@keyframes skim{from{left:-18%}to{left:100%}}
.breath{animation:breath 2.6s ease-in-out infinite}
@keyframes breath{0%,100%{opacity:.45}50%{opacity:1}}

.band{display:grid;grid-template-columns:repeat(44,minmax(0,1fr));gap:5px 0;justify-items:center}
.wd{width:4px;height:4px;border-radius:50%;background:#338ced;opacity:.14}
.band.run .wd{animation:wave 1.6s ease-in-out infinite}
.band.wait .wd{background:#fbb315;animation:breath 2.6s ease-in-out infinite}
.band.stop .wd{background:#8A8A8A;opacity:.2}
.w0{animation-delay:0.00s!important}.w1{animation-delay:0.08s!important}.w2{animation-delay:0.16s!important}.w3{animation-delay:0.24s!important}.w4{animation-delay:0.32s!important}.w5{animation-delay:0.40s!important}.w6{animation-delay:0.48s!important}.w7{animation-delay:0.56s!important}.w8{animation-delay:0.64s!important}.w9{animation-delay:0.72s!important}.w10{animation-delay:0.80s!important}.w11{animation-delay:0.88s!important}.w12{animation-delay:0.96s!important}.w13{animation-delay:1.04s!important}.w14{animation-delay:1.12s!important}.w15{animation-delay:1.20s!important}.w16{animation-delay:1.28s!important}.w17{animation-delay:1.36s!important}.w18{animation-delay:1.44s!important}.w19{animation-delay:1.52s!important}
@media (prefers-reduced-motion: reduce){.band .wd{opacity:.5}.logline,.bump,.flash td,.flash th,.scanhead,.skim,.breath{animation:none!important}}
'''

PLAN = [
    ('Get the bulletin', 'centralbank.go.ke'),
    ('Skim all pages and plan', '12 pages'),
    ('Exchange rates', 'page 2'),
    ('Interbank rates', 'page 3'),
    ('Treasury bills', 'page 4'),
    ('Foreign exchange reserves', 'page 5 · new table'),
    ('Domestic debt', 'page 6'),
    ('Equities, remittances, mobile money', 'pages 7–9'),
    ('Ask for approval', '3 changes'),
    ('Write the run summary', 'after approval'),
]
RESULTS = ['18 Dec bulletin · PDF · 12 pages', '6 sections · 5 tables, 1 new', '+62 rows · 4 already stored · 4 revised', '+5 rows',
           '+3 rows · 1 change needs approval', 'New table proposed', '+1 row · 2 already stored', '+14 rows · 6 already stored', '', '']

# at (s), step, page, kind, text, now-line (what the agent is doing), adds {rows,dup,rev,appr}, table bump, stored rows preview
E = []
def ev(at, step, kind, text, now=None, page=0, rows=0, dup=0, rev=0, appr=0, table=None, preview=None):
    E.append(dict(at=at, step=step, kind=kind, text=text, now=now or text, page=page, rows=rows, dup=dup, rev=rev, appr=appr, table=table, preview=preview or []))

S = 1.25
ev(0.0*S, 0, 'info', 'Run started by the schedule — Fridays at 15:30', 'Starting the run')
ev(0.9*S, 0, 'read', 'Opening centralbank.go.ke/weekly-bulletin', 'Opening the CBK weekly bulletin page')
ev(2.1*S, 0, 'found', 'Found the newest bulletin: 18 December 2026 (PDF, 12 pages, 1.4 MB)', 'Downloading the 18 December bulletin')
ev(3.3*S, 1, 'read', 'Skimming all 12 pages to see what they hold', 'Skimming all 12 pages')
ev(5.6*S, 1, 'found', 'Pages 2–9 hold tables. Pages 1 and 10–12 are commentary', 'Matching sections to tables')
ev(6.6*S, 1, 'info', 'Plan: 6 sections, matched to 5 existing tables and 1 new one', 'Making a plan')
ev(7.6*S, 2, 'read', 'Reading page 2 — indicative exchange rates, 14 currencies over 5 days', 'Reading exchange rates for 14 currencies', page=2)
ev(10.0*S, 2, 'found', 'This matches the Exchange rates table: date, currency, buying, selling, mean', 'Comparing with Exchange rates', page=2)
ev(12.0*S, 2, 'skip', '4 values for 10 December are already stored — skipping them', 'Checking what is already stored', page=2, dup=4)
ev(13.2*S, 2, 'warn', '4 values for 11 December differ from what is stored. CBK revised them, so this needs approval', 'Holding 4 revised figures for approval', page=2, rev=4, appr=1)
ev(14.6*S, 2, 'store', 'Added 62 rows to Exchange rates', 'Storing 62 new rows', page=2, rows=62, table='Exchange rates',
   preview=[('Exchange rates', 'US dollar · 18 Dec', '129.2412'), ('Exchange rates', 'Sterling pound · 18 Dec', '172.8805'), ('Exchange rates', 'Euro · 18 Dec', '151.3366')])
ev(15.6*S, 3, 'read', 'Reading page 3 — interbank and repo rates', 'Reading interbank rates', page=3)
ev(18.0*S, 3, 'store', 'Added 5 rows to Interbank rates', 'Storing 5 new rows', page=3, rows=5, table='Interbank rates',
   preview=[('Interbank rates', 'Interbank rate · 17 Dec', '9.21%')])
ev(19.0*S, 4, 'read', 'Reading page 4 — Treasury bill auction results', 'Reading Treasury bill auction results', page=4)
ev(21.0*S, 4, 'found', 'Found the 91, 182 and 364-day bills from the auction of 17 December', 'Matching auction results', page=4)
ev(23.0*S, 4, 'warn', '“Amount accepted” is stored as text, but these are numbers. Changing it needs approval', 'Holding a column change for approval', page=4, appr=1)
ev(24.6*S, 4, 'store', 'Added 3 rows to Treasury bill auctions. Their amounts wait for the column change', 'Storing 3 new rows', page=4, rows=3, table='Treasury bill auctions',
   preview=[('Treasury bill auctions', '91-day · 17 Dec', '7.84%'), ('Treasury bill auctions', '364-day · 17 Dec', '9.51%')])
ev(25.6*S, 5, 'read', 'Reading page 5 — foreign exchange reserves', 'Reading foreign exchange reserves', page=5)
ev(27.6*S, 5, 'warn', 'No table holds foreign exchange reserves yet. Proposing a new one with 3 columns', 'Proposing a new table', page=5, appr=1)
ev(28.6*S, 5, 'info', 'Its first row is ready and will be stored if the table is approved', 'Preparing the first row', page=5)
ev(29.6*S, 6, 'read', 'Reading page 6 — government domestic debt', 'Reading domestic debt', page=6)
ev(31.6*S, 6, 'store', 'Added 1 row to Domestic debt', 'Storing 1 new row', page=6, rows=1, table='Domestic debt',
   preview=[('Domestic debt', 'Total stock · 11 Dec', 'KES 6.41 tn')])
ev(32.6*S, 6, 'skip', '2 figures are already stored — skipping them', 'Checking what is already stored', page=6, dup=2)
ev(33.6*S, 7, 'read', 'Reading pages 7–9 — equities, remittances and mobile payments', 'Reading equities', page=7)
ev(36.0*S, 7, 'store', 'Added 10 rows to NSE daily prices', 'Storing 10 new rows', page=7, rows=10, table='NSE daily prices',
   preview=[('NSE daily prices', 'All Share Index · 17 Dec', '168.24')])
ev(37.2*S, 7, 'skip', '6 months of remittances are already stored — skipping them', 'Reading remittances', page=8, dup=6)
ev(38.4*S, 7, 'store', 'Added 4 rows to Mobile money transactions', 'Reading mobile payments', page=9, rows=4, table='Mobile money transactions',
   preview=[('Mobile money transactions', 'Value · November', 'KES 742.1 bn')])
ev(39.4*S, 7, 'info', 'Pages 10–12 are commentary — nothing to store', 'Finishing the read')
ev(40.4*S, 8, 'ask', '3 changes need an admin’s decision. Asking now', 'Asking for approval')
ev(41.6*S, 8, 'wait', 'Paused. The run carries on once all 3 are decided, or treats them as rejected in 1 hour', 'Waiting for approval')
END = E[-1]['at']

# pages: value dots and their kinds: n=new, d=already stored, r=revised, h=held for approval
def page_kinds():
    import random
    r = random.Random(7)
    p2 = ['n'] * 70
    for i in r.sample(range(70), 8):
        p2[i] = 'd'
    for i in [j for j in range(3, 70, 5) if p2[j] == 'n'][:4]:
        p2[i] = 'r'
    return {1: [], 2: p2, 3: ['n'] * 5, 4: ['n', 'n', 'n', 'h'], 5: ['h', 'h', 'h'], 6: ['n', 'd', 'd'], 7: ['n'] * 10, 8: ['d'] * 6, 9: ['n'] * 4, 10: [], 11: [], 12: []}
PAGES = page_kinds()
# when each page is read: from its first event to the next page's start
READ = {}
for e in E:
    if e['page'] and e['page'] not in READ:
        READ[e['page']] = e['at']
READ_DUR = {2: 6.6 * S, 3: 2.2 * S, 4: 5.4 * S, 5: 2.6 * S, 6: 2.6 * S, 7: 2.2 * S, 8: 1.1 * S, 9: 1.0 * S}

KIND = {
    'info': ('#8A8A8A', 'circle'), 'read': ('#338ced', 'circle'), 'found': ('#EFEFEF', 'circle'), 'skip': ('#8A8A8A', 'dash'),
    'store': ('#0aac23', 'plus'), 'warn': ('#fbb315', 'pm'), 'ask': ('#fbb315', 'square'), 'wait': ('#fbb315', 'square'),
}

def build():
    band = ''.join(f'<i class="wd w{(c + r * 2) % 20}"></i>' for r in range(3) for c in range(44))
    plan = ''
    for i, (name, sub) in enumerate(PLAN):
        last = i == len(PLAN) - 1
        plan += f'''<li style="display: flex; gap: 12px; position: relative; padding-bottom: {0 if last else 14}px">
{'' if last else f'<span aria-hidden="true" style="position: absolute; left: 8px; top: 20px; bottom: 0; width: 1px; background: #262626"><span style="position: absolute; inset: 0; background: #338ced; transform-origin: 50% 0; transform: scaleY({{{{p{i}.line}}}}); transition: transform .5s"></span></span>'}
<span style="width: 17px; height: 17px; flex: none; display: grid; place-items: center; position: relative; margin-top: 1px">
<sc-if value="{{{{p{i}.isDone}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="pop" style="width: 17px; height: 17px; border-radius: 50%; background: #338ced; color: #0B0B0B; display: grid; place-items: center">{ic('check', 11, sw=3)}</span></sc-if>
<sc-if value="{{{{p{i}.isCur}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="ring" style="width: 17px; height: 17px; border-radius: 50%; background: rgba(51,140,237,.15); box-shadow: inset 0 0 0 1.5px #338ced; display: grid; place-items: center"><span class="live" style="width: 7px; height: 7px; border-radius: 50%; background: #338ced"></span></span></sc-if>
<sc-if value="{{{{p{i}.isWait}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="breath" style="width: 17px; height: 17px; border-radius: 50%; background: rgba(251,179,21,.15); box-shadow: inset 0 0 0 1.5px #fbb315; display: grid; place-items: center"><span style="width: 7px; height: 7px; border-radius: 1px; background: #fbb315"></span></span></sc-if>
<sc-if value="{{{{p{i}.isTodo}}}}" hint-placeholder-val="{{{{ true }}}}"><span style="width: 15px; height: 15px; border-radius: 50%; box-shadow: inset 0 0 0 1.5px #3a3a3a"></span></sc-if>
</span>
<span style="min-width: 0; flex: 1">
<span style="display: flex; justify-content: space-between; gap: 8px"><span style="font-size: 13px; color: {{{{p{i}.tc}}}}; font-weight: {{{{p{i}.fw}}}}">{name}</span><span class="num" style="font-size: 11px; color: #8A8A8A; white-space: nowrap">{{{{p{i}.dur}}}}</span></span>
<span style="display: block; font-size: 12px; color: {{{{p{i}.sc}}}}">{{{{p{i}.sub}}}}</span>
</span></li>'''

    pages = ''
    for p in range(1, 13):
        n = len(PAGES[p])
        if n == 0:
            col = f'<span style="width: 47px; height: 22px; border-radius: 2px; box-shadow: inset 0 0 0 1px {{{{pg{p}.ring}}}}; display: grid; place-items: center; font-size: 9px; color: #8A8A8A; letter-spacing: .04em" class="num">TEXT</span>'
        else:
            col = f'<span style="display: grid; grid-template-columns: repeat(5, 7px); gap: 3px; direction: ltr"><sc-for list="{{{{pg{p}.dots}}}}" as="d" hint-placeholder-count="{n}"><span class="dot" style="background: {{{{d.bg}}}}; box-shadow: {{{{d.sh}}}}"></span></sc-for></span>'
        pages += f'''<div style="display: flex; flex-direction: column; align-items: center; justify-content: flex-end; gap: 8px; padding: 8px 6px 6px; border-radius: 2px; background: {{{{pg{p}.bg}}}}; transition: background .3s; position: relative">
{col}
<span class="num" style="font-size: 10px; color: {{{{pg{p}.lc}}}}">p{p}</span>
<sc-if value="{{{{pg{p}.cur}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="scanhead" aria-hidden="true" style="position: absolute; bottom: -12px; left: 50%; margin-left: -4px; width: 0; height: 0; border-left: 4px solid transparent; border-right: 4px solid transparent; border-bottom: 5px solid #338ced"></span></sc-if>
</div>'''

    kind_mark = ''
    for k, (col, shape) in KIND.items():
        if shape == 'circle':
            m = f'<span style="width: 6px; height: 6px; border-radius: 50%; background: {col}"></span>'
        elif shape == 'dash':
            m = f'<span style="width: 7px; height: 1.5px; background: {col}"></span>'
        elif shape == 'plus':
            m = f'<span class="num" style="font-size: 12px; line-height: 1; color: {col}; font-weight: 600">+</span>'
        elif shape == 'pm':
            m = f'<span class="num" style="font-size: 12px; line-height: 1; color: {col}; font-weight: 600">±</span>'
        else:
            m = f'<span style="width: 6px; height: 6px; border-radius: 1px; background: {col}"></span>'
        kind_mark += f'<sc-if value="{{{{l.k_{k}}}}}" hint-placeholder-val="{{{{ false }}}}">{m}</sc-if>'

    counters = ''
    for key, label, hint in [('rows', 'Rows added', 'across 6 tables'), ('dup', 'Already stored', 'skipped, not stored twice'),
                             ('rev', 'Revised figures', 'held for approval'), ('appr', 'Need approval', 'changes waiting')]:
        counters += f'''<div style="background: #121212; border: 1px solid #262626; border-radius: 4px; padding: 10px 12px; position: relative; min-width: 0">
<div style="font-size: 12px; color: #8A8A8A">{label}</div>
<div style="display: flex; align-items: baseline; gap: 6px"><span class="num" style="font-size: 24px; font-weight: 500; color: {{{{c_{key}.col}}}}">{{{{c_{key}.v}}}}</span>
<sc-if value="{{{{c_{key}.bump}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="num bump" style="font-size: 12px; color: {{{{c_{key}.col}}}}">+{{{{c_{key}.d}}}}</span></sc-if></div>
<div style="font-size: 11px; color: #8A8A8A">{hint}</div></div>'''

    approval_banner = f'''<sc-if value="{{{{waiting}}}}" hint-placeholder-val="{{{{ false }}}}">
<div class="pop" style="background: #171717; border: 1px solid #4a3a12; border-radius: 4px; padding: 14px 16px; display: flex; align-items: center; gap: 14px; flex-wrap: wrap">
<span class="breath" style="width: 34px; height: 34px; border-radius: 50%; background: rgba(251,179,21,.14); display: grid; place-items: center; flex: none"><span style="width: 10px; height: 10px; border-radius: 2px; background: #fbb315"></span></span>
<div style="flex: 1; min-width: 260px"><div style="font-weight: 600">3 changes need your decision</div>
<div style="font-size: 13px; color: #B4B4B4">The run is paused. It carries on once they're decided — or treats them as rejected in <span class="num" style="color: #EFEFEF">{{{{left}}}}</span>.</div></div>
<a href="Approval.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 8px 14px; font-weight: 500">Review 3 changes {ic('arrow', 14)}</a>
</div>
</sc-if>'''

    cancel_dlg = dialog('cancelOpen', 'closeCancel', 'Cancel this run?',
        '<p style="margin: 0 0 10px; color: #B4B4B4">Fumbo stops after the step it is on. Rows already stored stay in place — <span class="num" style="color: #EFEFEF">{{c_rows.v}}</span> rows so far. You can roll the run back afterwards to remove them.</p><p style="margin: 0; color: #8A8A8A; font-size: 13px">The 3 changes waiting for approval are dropped.</p>',
        btn('Keep running', 'secondary', on='closeCancel') + btn('Cancel run', 'danger', on='doCancel'))

    body = f'''<div class="fu" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 18px 20px 16px; position: relative; overflow: hidden">
<sc-if value="{{{{running}}}}" hint-placeholder-val="{{{{ true }}}}"><span class="sweep" aria-hidden="true" style="height: 2px; top: auto; bottom: 0"></span></sc-if>
<div style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-start">
<div style="min-width: 0">
{eyebrow('Run <span style="color: #EFEFEF">#148</span> · Scheduled · Fri 18 Dec 2026, 15:30 EAT')}
<div style="display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-top: 6px">
<h1 style="margin: 0; font-size: 30px; letter-spacing: -0.025em; font-weight: 600; line-height: 1.15">CBK weekly bulletin</h1>
<span style="display: inline-flex; align-items: center; gap: 8px; border: 1px solid #262626; border-radius: 2px; padding: 3px 10px; font-size: 13px; background: #121212">
<sc-if value="{{{{running}}}}" hint-placeholder-val="{{{{ true }}}}">{status('running')}</sc-if>
<sc-if value="{{{{waiting}}}}" hint-placeholder-val="{{{{ false }}}}">{status('approval')}</sc-if>
<sc-if value="{{{{cancelled}}}}" hint-placeholder-val="{{{{ false }}}}">{status('cancelled')}</sc-if>
</span>
</div>
<div style="display: flex; gap: 18px; flex-wrap: wrap; margin-top: 10px; font-size: 13px; color: #8A8A8A">
<span style="display: inline-flex; gap: 6px; align-items: center">{ic('clock', 14)}<span class="num" style="color: #EFEFEF">{{{{elapsed}}}}</span> elapsed</span>
<span style="display: inline-flex; gap: 6px; align-items: center">{ic('doc', 14)}CBK Weekly Bulletin — 18 December 2026.pdf</span>
<span style="display: inline-flex; gap: 6px; align-items: center">{ic('calendar', 14)}Next run Fri 25 Dec, 15:30 — waits for this one</span>
</div>
</div>
<div style="display: flex; gap: 8px; flex-wrap: wrap">
<sc-if value="{{{{canReplay}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Replay run', 'ghost', icon='rerun', on='replay')}</sc-if>
<a href="Task.dc.html" class="btn-s" style="display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; font-size: 13px; border-radius: 2px; background: #171717; border: 1px solid #262626">{ic('tasks', 14)}Open task</a>
<sc-if value="{{{{canCancel}}}}" hint-placeholder-val="{{{{ true }}}}">{btn('Cancel run', 'secondary', icon='stop', on='openCancel')}</sc-if>
</div>
</div>
</div>
{approval_banner}
<div class="fu d1" style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr); gap: 12px">
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 18px 20px; display: flex; flex-direction: column; gap: 14px; min-width: 0">
{eyebrow('Now')}
<div style="display: flex; gap: 12px; align-items: flex-start; min-height: 62px">
<span class="num" aria-hidden="true" style="font-size: 26px; line-height: 1.1; color: {{{{nowCol}}}}; width: 22px; flex: none">{{{{spin}}}}</span>
<div style="min-width: 0">
<div style="font-size: 22px; line-height: 1.25; letter-spacing: -0.015em; font-weight: 500" aria-live="polite">{{{{nowTyped}}}}<sc-if value="{{{{running}}}}" hint-placeholder-val="{{{{ true }}}}"><span class="caret" style="height: 20px; width: 9px; vertical-align: -3px; background: #338ced"></span></sc-if></div>
<div style="font-size: 13px; color: #8A8A8A; margin-top: 6px">{{{{nowSub}}}}</div>
</div>
</div>
<div class="{{{{bandCls}}}}" aria-hidden="true" style="margin-top: auto; padding: 4px 0 2px">{band}</div>
<div>
<div style="display: flex; justify-content: space-between; font-size: 12px; color: #8A8A8A; margin-bottom: 6px"><span>Step <span class="num" style="color: #EFEFEF">{{{{stepNo}}}}</span> of 10</span><span class="num">{{{{pct}}}}%</span></div>
<div style="height: 4px; background: #262626; border-radius: 2px; overflow: hidden; position: relative"><span style="position: absolute; left: 0; top: 0; bottom: 0; width: {{{{pct}}}}%; background: {{{{barCol}}}}; border-radius: 2px; transition: width .4s"></span></div>
</div>
</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 16px 18px; min-width: 0">
<div style="display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px">
<div><div style="font-weight: 500">The bulletin, value by value</div><div style="font-size: 12px; color: #8A8A8A">Each dot is a figure found on that page</div></div>
<div style="display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; color: #B4B4B4">
<span style="display: inline-flex; gap: 5px; align-items: center"><span class="dot" style="background: #338ced"></span>New</span>
<span style="display: inline-flex; gap: 5px; align-items: center"><span class="dot" style="background: #5a5a5a"></span>Already stored</span>
<span style="display: inline-flex; gap: 5px; align-items: center"><span class="dot" style="background: #fbb315"></span>Revised</span>
<span style="display: inline-flex; gap: 5px; align-items: center"><span class="dot" style="box-shadow: inset 0 0 0 1.5px #fbb315"></span>Needs approval</span>
</div></div>
<div style="position: relative; overflow: hidden; padding-bottom: 14px">
<sc-if value="{{{{skimming}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="skim" aria-hidden="true"></span></sc-if>
<div role="img" aria-label="{{{{docLabel}}}}" style="display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 4px; align-items: end; min-height: 172px">{pages}</div>
</div>
</div>
</div>
<div class="fu d2" style="display: grid; grid-template-columns: 290px minmax(0, 1fr) 300px; gap: 12px; align-items: start">
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 16px; min-width: 0">
<div style="display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 14px"><span style="font-weight: 500">Plan</span><span style="font-size: 12px; color: #8A8A8A">made by the agent</span></div>
<ol style="list-style: none; margin: 0; padding: 0">{plan}</ol>
</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; min-width: 0; display: flex; flex-direction: column">
<div style="display: flex; justify-content: space-between; align-items: center; padding: 12px 14px; border-bottom: 1px solid #262626; gap: 8px; flex-wrap: wrap">
<span style="font-weight: 500">Live log <span class="num" style="color: #8A8A8A; font-weight: 400; font-size: 12px; margin-left: 6px">{{{{logCount}}}} entries</span></span>
<button type="button" onClick="{{{{toggleFull}}}}" class="btn-g" style="background: transparent; border: 0; color: #B4B4B4; font-size: 12px; padding: 3px 6px; border-radius: 2px">{{{{fullLabel}}}}</button>
</div>
<div style="position: relative; padding: 10px 0 12px; min-height: 420px; display: flex; flex-direction: column; justify-content: flex-end" aria-live="polite">
<sc-if value="{{{{clipped}}}}" hint-placeholder-val="{{{{ false }}}}"><div aria-hidden="true" style="position: absolute; left: 0; right: 0; top: 0; height: 70px; background: linear-gradient(#171717, rgba(23,23,23,0)); z-index: 1; pointer-events: none"></div></sc-if>
<sc-for list="{{{{log}}}}" as="l" hint-placeholder-count="8">
<div class="logline" style="display: grid; grid-template-columns: 62px 14px minmax(0, 1fr); gap: 8px; padding: 3px 14px; align-items: baseline; opacity: {{{{l.op}}}}; background: {{{{l.bg}}}}">
<span class="num" style="font-size: 11px; color: #8A8A8A">{{{{l.time}}}}</span>
<span style="display: grid; place-items: center; height: 14px">{kind_mark}</span>
<span style="font-size: 13px; color: {{{{l.tc}}}}">{{{{l.text}}}}<sc-if value="{{{{l.typing}}}}" hint-placeholder-val="{{{{ false }}}}"><span class="caret"></span></sc-if></span>
</div>
</sc-for>
</div>
</div>
<div style="display: flex; flex-direction: column; gap: 12px; min-width: 0">
<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px">{counters}</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden">
<div style="padding: 12px 14px 8px; font-weight: 500">Latest rows stored</div>
<sc-if value="{{{{noRows}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="padding: 6px 14px 14px; font-size: 13px; color: #8A8A8A">Nothing stored yet.</div></sc-if>
<sc-for list="{{{{recent}}}}" as="r" hint-placeholder-count="4">
<div class="{{{{r.cls}}}}" style="padding: 7px 14px; border-top: 1px solid #262626; display: flex; justify-content: space-between; gap: 10px; animation: {{{{r.anim}}}}">
<span style="min-width: 0"><span style="display: block; font-size: 12px; color: #8A8A8A; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{{{{r.table}}}}</span><span style="display: block; font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{{{{r.what}}}}</span></span>
<span class="num" style="font-size: 13px; white-space: nowrap; align-self: flex-end">{{{{r.val}}}}</span>
</div>
</sc-for>
</div>
<sc-if value="{{{{reduced}}}}" hint-placeholder-val="{{{{ false }}}}">{card('<div style="font-size: 13px; color: #B4B4B4; margin-bottom: 10px">Motion is reduced on this device, so the run is shown paused part-way through.</div>' + btn('Play the run', 'secondary', icon='play', on='replay'), '14px')}</sc-if>
</div>
</div>
{cancel_dlg}'''

    data = json.dumps(dict(E=E, END=END, PAGES={str(k): v for k, v in PAGES.items()}, READ={str(k): v for k, v in READ.items()},
                           DUR={str(k): v for k, v in READ_DUR.items()}, PLAN=[p[0] for p in PLAN], RES=RESULTS), separators=(',', ':'), ensure_ascii=False)
    methods = f'''
  get D() {{ return this._D || (this._D = {data}); }}
  play(from) {{
    clearInterval(this._iv);
    this._t0 = Date.now() - from * 1000;
    this.setState({{ now: from, cancelled: false }});
    this._iv = setInterval(() => {{
      const now = (Date.now() - this._t0) / 1000;
      this.setState({{ now }});
      if (now > this.D.END + 4) {{ clearInterval(this._iv); this._iv = setInterval(() => this.setState({{ now: (Date.now() - this._t0) / 1000 }}), 1000); }}
    }}, 60);
  }}
  onMotion() {{
    if (this.motion()) {{ if (!this._iv) this.play(0); }}
    else {{ clearInterval(this._iv); this._iv = null; this.setState({{ now: 25.2 * 1.25 }}); }}
  }}
  clock(s) {{ s = Math.max(0, Math.floor(s)); return String(Math.floor(s / 3600)).padStart(2, '0') + ':' + String(Math.floor(s / 60) % 60).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); }}'''

    mount = '''
    this._mq = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
    this._mqh = () => this.onMotion();
    if (this._mq && this._mq.addEventListener) this._mq.addEventListener('change', this._mqh);
    this.onMotion();'''
    unmount = ' clearInterval(this._iv); if (this._mq && this._mq.removeEventListener) this._mq.removeEventListener("change", this._mqh);'

    vals = r'''    const D = this.D;
    const reduced = !this.motion();
    const cancelled = !!st.cancelled;
    const now = st.now == null ? 25.2 * 1.25 : (cancelled ? st.cancelAt : st.now);
    const evs = D.E.filter(e => e.at <= now);
    const last = evs[evs.length - 1] || D.E[0];
    const waiting = !cancelled && now >= D.E[D.E.length - 1].at;
    const running = !cancelled && !waiting;
    v.running = running; v.waiting = waiting; v.cancelled = cancelled; v.reduced = reduced && !st.played;
    v.canCancel = running; v.canReplay = (waiting || cancelled);
    const base = 15 * 3600 + 30 * 60;
    v.elapsed = this.clock(now);
    v.left = (() => { const s = Math.max(0, 3600 - Math.floor(now - D.END)); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); })();
    // typing
    const typed = (txt, at) => reduced ? txt : txt.slice(0, Math.max(0, Math.floor((now - at) * 75)));
    const frames = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏';
    v.spin = cancelled ? '■' : waiting ? '‖' : (reduced ? '⠿' : frames[Math.floor(now * 12) % 10]);
    v.nowCol = waiting ? '#fbb315' : cancelled ? '#8A8A8A' : '#338ced';
    v.nowTyped = cancelled ? 'Run cancelled' : typed(last.now, last.at);
    const stepName = D.PLAN[last.step];
    v.nowSub = cancelled ? 'Stopped by Amina Wanjiru. Rows already stored are kept until the run is rolled back.' : waiting ? '3 changes are waiting in Approvals' : (stepName + (last.page ? ' · page ' + last.page + ' of 12' : ''));
    v.stepNo = Math.min(10, last.step + 1);
    v.pct = waiting ? 90 : Math.round(Math.min(1, now / D.END) * 88);
    v.barCol = waiting ? '#fbb315' : cancelled ? '#8A8A8A' : '#338ced';
    v.skimming = running && last.step === 1;
    v.bandCls = 'band ' + (cancelled ? 'stop' : waiting ? 'wait' : 'run');
    // plan
    const firstAt = {}; D.E.forEach(e => { if (firstAt[e.step] == null) firstAt[e.step] = e.at; });
    for (let i = 0; i < 10; i++) {
      const started = firstAt[i] != null && now >= firstAt[i];
      const nextAt = firstAt[i + 1];
      const done = started && nextAt != null && now >= nextAt;
      const cur = started && !done;
      const isWait = cur && i === 8 && waiting;
      const p = {};
      p.isDone = done; p.isCur = cur && !isWait && !cancelled; p.isWait = isWait; p.isTodo = !done && !(cur && !cancelled) && !isWait;
      if (cancelled && cur) p.isTodo = true;
      p.line = done ? 1 : 0;
      p.tc = done || cur ? '#EFEFEF' : '#8A8A8A';
      p.fw = cur ? 600 : 400;
      p.sc = isWait ? '#fbb315' : cur ? '#338ced' : '#8A8A8A';
      const subs = ['centralbank.go.ke', '12 pages', 'page 2', 'page 3', 'page 4', 'page 5 · new table', 'page 6', 'pages 7–9', '3 changes', 'after approval'];
      p.sub = done ? D.RES[i] : isWait ? 'Waiting for an admin · ' + v.left + ' left' : cur ? (reduced ? last.now : last.now + '…') : subs[i];
      p.dur = done ? Math.max(1, Math.round(nextAt - firstAt[i])) + 's' : cur && !isWait ? this.clock(now - firstAt[i]).slice(3) : '';
      v['p' + i] = p;
    }
    // pages
    const fill = (p) => { const r = D.READ[p]; if (r == null || now < r) return 0; return Math.min(1, (now - r) / D.DUR[p]); };
    const kindStyle = { n: ['#338ced', 'none'], d: ['#5a5a5a', 'none'], r: ['#fbb315', 'none'], h: ['transparent', 'inset 0 0 0 1.5px #fbb315'] };
    let curPage = running ? last.page : 0;
    let docN = 0, docRead = 0;
    for (let p = 1; p <= 12; p++) {
      const ks = D.PAGES[p] || [];
      const f = (p === 1 || p >= 10) ? (now >= 5.6 * 1.25 ? 1 : 0) : fill(p);
      const nShow = Math.round(f * ks.length);
      docN += ks.length; docRead += nShow;
      const dots = ks.map((k, j) => j < nShow ? { bg: kindStyle[k][0], sh: kindStyle[k][1] } : { bg: 'transparent', sh: 'inset 0 0 0 1px #333333' });
      const isCur = p === curPage;
      v['pg' + p] = { dots, cur: isCur, bg: isCur ? 'rgba(51,140,237,.10)' : 'transparent', lc: isCur ? '#EFEFEF' : f > 0 ? '#B4B4B4' : '#8A8A8A', ring: f > 0 ? '#3a3a3a' : '#262626' };
    }
    v.docLabel = docRead + ' of ' + docN + ' figures read across 12 pages';
    // counters
    const sum = (k) => evs.reduce((a, e) => a + e[k], 0);
    const col = { rows: '#EFEFEF', dup: '#B4B4B4', rev: '#fbb315', appr: '#fbb315' };
    ['rows', 'dup', 'rev', 'appr'].forEach(k => {
      const lastAdd = [...evs].reverse().find(e => e[k] > 0);
      v['c_' + k] = { v: sum(k), col: sum(k) ? col[k] : '#8A8A8A', bump: !reduced && !!lastAdd && now - lastAdd.at < 1.2, d: lastAdd ? lastAdd[k] : 0 };
    });
    // log
    const full = !!st.full;
    const all = evs.map((e, i) => {
      const isLast = i === evs.length - 1 && running;
      const t = base + Math.floor(e.at);
      const time = String(Math.floor(t / 3600)).padStart(2, '0') + ':' + String(Math.floor(t / 60) % 60).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0');
      const o = { time, text: isLast ? typed(e.text, e.at) : e.text, typing: isLast && !reduced, tc: e.kind === 'warn' || e.kind === 'ask' || e.kind === 'wait' ? '#EFEFEF' : (e.kind === 'info' || e.kind === 'skip') ? '#B4B4B4' : '#EFEFEF', bg: (e.kind === 'warn' || e.kind === 'wait') ? 'rgba(251,179,21,.06)' : 'transparent' };
      ['info', 'read', 'found', 'skip', 'store', 'warn', 'ask', 'wait'].forEach(k => o['k_' + k] = e.kind === k);
      return o;
    });
    if (cancelled) { const t = base + Math.floor(now); all.push({ time: String(Math.floor(t / 3600)).padStart(2, '0') + ':' + String(Math.floor(t / 60) % 60).padStart(2, '0') + ':' + String(t % 60).padStart(2, '0'), text: 'Cancelled by Amina Wanjiru. Stopped after the current step', typing: false, tc: '#EFEFEF', bg: 'transparent', k_info: true }); }
    const N = 17;
    const shown = full ? all : all.slice(-N);
    shown.forEach((o, i) => { o.op = full ? 1 : Math.min(1, 0.35 + (i + (N - shown.length)) / 6); });
    v.log = shown; v.clipped = !full && all.length > N; v.logCount = all.length;
    v.fullLabel = full ? 'Show latest' : 'Show full log';
    v.toggleFull = () => this.setState({ full: !(this.state || {}).full });
    // recent rows
    const rec = [];
    evs.forEach(e => e.preview.forEach(r => rec.push({ table: r[0], what: r[1], val: r[2], at: e.at })));
    v.recent = rec.reverse().slice(0, 6).map(r => ({ table: r.table, what: r.what, val: r.val, cls: (!reduced && now - r.at < 1.6) ? 'flash' : '', anim: (!reduced && now - r.at < 1.6) ? 'flash 1.6s ease-out' : 'none' }));
    v.noRows = rec.length === 0;
    // actions
    v.replay = () => { this.setState({ played: true, cancelled: false }); this.play(0); };
    v.openCancel = () => this.setState({ cancelOpen: true });
    v.cancelOpen = !!st.cancelOpen;
    v.closeCancel = () => this.setState({ cancelOpen: false });
    v.doCancel = () => { clearInterval(this._iv); this._iv = null; this.setState({ cancelOpen: false, cancelled: true, cancelAt: (this.state || {}).now || now }); this.say('Run #148 cancelled. ' + v.c_rows.v + ' stored rows are kept until you roll it back.'); };'''
    page('RunLive.dc.html', 'Fumbo · Run #148 live', shell('runs', [('Runs', 'Runs.dc.html'), 'CBK weekly bulletin', '#148'], body),
         js_vals=vals, js_methods=methods, preview_h=1300, extra_css=LIVE_CSS, did_mount=mount, will_unmount=unmount)
