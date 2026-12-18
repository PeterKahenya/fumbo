# Approvals list and the CBK weekly approval, written for people, not databases.
from lib import *

TIMER_JS = '''
  mmss(s) { s = Math.max(0, s); return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0'); }'''
TIMER_MOUNT = '''
    if (this.motion()) this._tick = setInterval(() => this.setState({ el: ((this.state || {}).el || 0) + 1 }), 1000);'''

KIND_CHIP = {
    'rev': ('Revised figures', '#fbb315'),
    'col': ('Change a column', '#9887ef'),
    'new': ('New table', '#338ced'),
    'del': ('Delete rows', '#eb6263'),
}

def kchip(k):
    t, c = KIND_CHIP[k]
    return f'<span style="display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: #B4B4B4; border: 1px solid #262626; border-radius: 2px; padding: 1px 7px; white-space: nowrap"><span style="width: 6px; height: 6px; border-radius: 1px; background: {c}"></span>{t}</span>'

def approvals():
    def pend(task, run, n, changes, left_hole, frac_hole, href):
        lines = ''.join(f'<li style="display: flex; gap: 10px; align-items: center; padding: 8px 0; border-top: 1px solid #262626">{kchip(k)}<span style="font-size: 13px">{t}</span></li>' for k, t in changes)
        return f'''<div class="fu d1" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 16px 18px; display: flex; flex-direction: column; gap: 12px; min-width: 0">
<div style="display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; flex-wrap: wrap">
<div><div style="display: flex; align-items: center; gap: 8px"><span style="width: 8px; height: 8px; border-radius: 2px; background: #fbb315"></span><span style="font-weight: 600; font-size: 16px">{task}</span><span class="num" style="color: #8A8A8A; font-size: 13px">#{run}</span></div>
<div style="font-size: 13px; color: #8A8A8A; margin-top: 2px">{n} — the run is paused until they're decided</div></div>
<div style="text-align: right"><div class="num" style="font-size: 20px">{{{{{left_hole}}}}}</div><div style="font-size: 11px; color: #8A8A8A">left, then treated as rejected</div></div>
</div>
<div style="height: 3px; background: #262626; border-radius: 2px; overflow: hidden"><span style="display: block; height: 100%; width: {{{{{frac_hole}}}}}%; background: #fbb315; transition: width 1s linear"></span></div>
<ul style="list-style: none; margin: 0; padding: 0">{lines}</ul>
<div style="display: flex; justify-content: flex-end"><a href="{href}" class="btn-p" style="display: inline-flex; align-items: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 7px 14px; font-weight: 500; font-size: 13px">Review {ic('arrow', 14)}</a></div>
</div>'''
    decided = [
        ('Correct 4 exchange rates for 4 December', 'rev', 'CBK weekly bulletin', '147', 'approved', 'Brian Otieno', '11 Dec, 15:41', ''),
        ('Remove the Notes column from Domestic debt', 'col', 'CBK weekly bulletin', '147', 'rejected', 'Brian Otieno', '11 Dec, 15:42', '“Keep it — we use it for footnotes.”'),
        ('Show “Coupon rate” as a percentage', 'col', 'Treasury bond auctions', '3', 'timedout', '—', '16 Dec, 10:52', 'Nobody decided within 1 hour'),
        ('Create a table: Treasury bond auctions', 'new', 'Treasury bond auctions', '3', 'approved', 'Amina Wanjiru', '16 Dec, 09:46', ''),
        ('Delete 24 rows of remittances', 'del', 'Diaspora remittances', '19', 'feedback', 'Brian Otieno', '17 Dec, 10:20', '“Only delete the October duplicates.”'),
        ('Correct 2 remittance figures for September', 'rev', 'Diaspora remittances', '18', 'approved', 'Kevin Mwangi', '17 Nov, 10:12', ''),
    ]
    dmark = {'approved': ('<span style="width: 7px; height: 7px; border-radius: 2px; background: #0aac23"></span>', 'Approved'),
             'rejected': ('<span style="width: 7px; height: 7px; border-radius: 2px; box-shadow: inset 0 0 0 1.5px #B4B4B4"></span>', 'Rejected'),
             'timedout': ('<span style="width: 7px; height: 7px; border-radius: 2px; box-shadow: inset 0 0 0 1.5px #f18a59"></span>', 'Timed out — rejected'),
             'feedback': ('<span style="width: 7px; height: 7px; border-radius: 50%; background: #338ced"></span>', 'Feedback sent')}
    rows = ''
    for t, k, task, run, d, who, when, note in decided:
        m, w = dmark[d]
        n = f'<div style="font-size: 12px; color: #8A8A8A; white-space: normal">{note}</div>' if note else ''
        rows += f'<tr><th scope="row" style="white-space: normal"><div style="font-weight: 500">{t}</div>{n}</th><td>{kchip(k)}</td><td style="color: #B4B4B4">{task} <span class="num" style="color: #8A8A8A">#{run}</span></td><td><span style="display: inline-flex; align-items: center; gap: 7px">{m}{w}</span></td><td style="color: #B4B4B4">{who}</td><td class="num" style="color: #8A8A8A; text-align: right">{when}</td></tr>'
    body = f'''{h1('Approvals', 'Changes the agent wants to make that need a person. If nobody decides within 1 hour, the change is treated as rejected and the run carries on without it.')}
<div style="display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 12px; align-items: start">
{pend('CBK weekly bulletin', '148', '3 changes', [('rev', 'Correct 4 exchange rates for 11 December'), ('col', 'Store “Amount accepted” as a number instead of text'), ('new', 'Create a table: Foreign exchange reserves')], 'l1', 'f1', 'Approval.dc.html')}
{pend('EPRA pump prices', '88', '1 change', [('del', 'Delete 12 rows of pump prices the source withdrew')], 'l2', 'f2', 'Approval.dc.html')}
</div>
<div class="fu d3" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden">
<div style="padding: 12px 14px; font-weight: 500">Decided</div>
<div style="overflow-x: auto"><table class="t" style="min-width: 960px"><thead><tr><th scope="col" style="width: 31%">Change</th><th scope="col" style="width: 14%">Kind</th><th scope="col" style="width: 19%">Task and run</th><th scope="col" style="width: 15%">Decision</th><th scope="col" style="width: 11%">By</th><th scope="col" style="width: 10%; text-align: right">When</th></tr></thead><tbody>{rows}</tbody></table></div>
</div>'''
    vals = '''    const el = st.el || 0;
    v.l1 = this.mmss(2832 - el); v.f1 = ((2832 - el) / 3600 * 100).toFixed(2);
    v.l2 = this.mmss(760 - el); v.f2 = ((760 - el) / 3600 * 100).toFixed(2);'''
    page('Approvals.dc.html', 'Fumbo · Approvals', shell('approvals', ['Approvals'], body), js_vals=vals, js_methods=TIMER_JS,
         preview_h=1000, did_mount=TIMER_MOUNT, will_unmount=' clearInterval(this._tick);')

# ---------------------------------------------------------------- one approval, three changes
def why(text):
    return f'''<div style="display: flex; gap: 10px; background: #121212; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px">
<span style="flex: none; margin-top: 1px">{mark(15, '#B4B4B4')}</span>
<div><div style="font-size: 11px; color: #8A8A8A; letter-spacing: .06em; text-transform: uppercase" class="num">Why the agent asks</div><div style="margin-top: 3px; color: #EFEFEF">{text}</div></div></div>'''

def outcomes(yes, no):
    return f'''<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px">
<div style="border: 1px solid #262626; border-radius: 4px; padding: 12px 14px"><div style="display: flex; gap: 8px; align-items: center; font-weight: 500; margin-bottom: 4px"><span style="width: 7px; height: 7px; border-radius: 2px; background: #0aac23"></span>If you approve</div><div style="font-size: 13px; color: #B4B4B4">{yes}</div></div>
<div style="border: 1px solid #262626; border-radius: 4px; padding: 12px 14px"><div style="display: flex; gap: 8px; align-items: center; font-weight: 500; margin-bottom: 4px"><span style="width: 7px; height: 7px; border-radius: 2px; box-shadow: inset 0 0 0 1.5px #B4B4B4"></span>If you reject</div><div style="font-size: 13px; color: #B4B4B4">{no}</div></div>
</div>'''

def change1():
    rows = [('US dollar', '129.3100', '129.2875', -0.0225), ('Sterling pound', '172.9644', '172.9012', -0.0632),
            ('Euro', '151.4022', '151.3740', -0.0282), ('Japanese yen, per 100', '83.0911', '83.1145', 0.0234)]
    trs = ''
    for c, a, b, d in rows:
        col = '#338ced' if d > 0 else '#eb6263'
        trs += f'<tr><th scope="row">{c}</th><td class="num" style="text-align: right; color: #8A8A8A; text-decoration: line-through; text-decoration-color: #5a5a5a">{a}</td><td class="num" style="text-align: right; color: #8A8A8A">→</td><td class="num" style="text-align: right; font-weight: 500">{b}</td><td class="num" style="text-align: right; color: {col}">{"+" if d > 0 else "−"}{abs(d):.4f}</td></tr>'
    table = f'''<table class="t" style="min-width: 560px"><thead><tr><th scope="col" style="width: 34%">Currency, mean rate on 11 Dec</th><th scope="col" style="width: 18%; text-align: right">Stored now</th><th scope="col" style="width: 6%; text-align: right"><br></th><th scope="col" style="width: 20%; text-align: right">New value</th><th scope="col" style="width: 22%; text-align: right">Difference</th></tr></thead><tbody>{trs}</tbody></table>'''
    # a crop of the source page with the revised column highlighted
    cur = ['US dollar', 'Sterling pound', 'Euro', 'Japanese yen', 'S. African rand', 'Uganda shilling']
    vals = [['129.3312', '129.3205', '129.3150', '129.2875', '129.2412'], ['172.7801', '172.8114', '172.8320', '172.9012', '172.8805'],
            ['151.2950', '151.3104', '151.3288', '151.3740', '151.3366'], ['83.0412', '83.0700', '83.0954', '83.1145', '83.1290'],
            ['7.1288', '7.1301', '7.1355', '7.1402', '7.1376'], ['28.4410', '28.4502', '28.4391', '28.4455', '28.4473']]
    hdr = ''.join(f'<span style="text-align: right; {"color: #EFEFEF" if i == 3 else ""}">{d}-Dec</span>' for i, d in enumerate(['8', '9', '10', '11', '12']))
    body = ''
    for i, c in enumerate(cur):
        cells = ''
        for j, x in enumerate(vals[i]):
            hl = 'background: rgba(251,179,21,.18); color: #EFEFEF; box-shadow: inset 0 0 0 1px rgba(251,179,21,.5)' if (j == 3 and i < 4) else ('background: rgba(251,179,21,.06)' if j == 3 else '')
            cells += f'<span style="text-align: right; padding: 1px 4px; border-radius: 2px; {hl}">{x}</span>'
        body += f'<span style="color: #B4B4B4">{c}</span>{cells}'
    crop = f'''<div style="border: 1px solid #262626; border-radius: 4px; overflow: hidden">
<div style="display: flex; justify-content: space-between; gap: 10px; padding: 8px 12px; background: #121212; border-bottom: 1px solid #262626; font-size: 12px; color: #8A8A8A; flex-wrap: wrap"><span style="display: inline-flex; gap: 6px; align-items: center">{ic('doc', 13)}CBK Weekly Bulletin, 18 Dec 2026 · page 2 · Indicative exchange rates</span><span>Highlighted: the 4 revised figures</span></div>
<div class="num" style="padding: 12px; display: grid; grid-template-columns: minmax(0, 1.4fr) repeat(5, minmax(0, 1fr)); gap: 5px 8px; font-size: 11px; color: #8A8A8A; background: #0f0f0f"><span>KES per unit</span>{hdr}{body}</div>
</div>'''
    return f'''<div style="display: flex; flex-direction: column; gap: 16px">
{why('The 18 December bulletin reports different values for 11 December than the ones stored from last week’s bulletin. CBK often revises recent figures, and the newer bulletin is normally the correct one.')}
<div><div style="font-weight: 500; margin-bottom: 8px">What would change in <a href="Table.dc.html" class="lnk">Exchange rates</a></div>
<div style="border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="overflow-x: auto">{table}</div></div>
<div style="font-size: 12px; color: #8A8A8A; margin-top: 6px">4 of the 70 figures on the page. The other 66 were new or already stored and needed no approval.</div></div>
<div><div style="font-weight: 500; margin-bottom: 8px">Where the new values come from</div>{crop}</div>
{outcomes('The 4 stored values are replaced. The earlier values are kept in the run’s history and come back if the run is rolled back.', 'The stored values stay as they are and the new ones are not stored. The rest of the run is not affected.')}
</div>'''

def change2():
    ex = [('“24,013.5”', '24,013.50'), ('“9,870”', '9,870.00'), ('“12,441.25”', '12,441.25')]
    exr = ''.join(f'<div style="display: grid; grid-template-columns: minmax(0, 1fr) 24px minmax(0, 1fr); gap: 8px; padding: 6px 12px; border-top: 1px solid #262626; align-items: center"><span class="num" style="color: #B4B4B4">{a}</span><span style="color: #8A8A8A; text-align: center">→</span><span class="num">{b}</span></div>' for a, b in ex)
    return f'''<div style="display: flex; flex-direction: column; gap: 16px">
{why('Amounts in Treasury bill auctions are stored as text, like “24,013.5”, so they can’t be added up, compared or charted. The new bulletin gives them as numbers, so the column should hold numbers.')}
<div style="display: grid; grid-template-columns: minmax(0, 1fr) 40px minmax(0, 1fr); gap: 0; align-items: stretch">
<div style="border: 1px solid #262626; border-radius: 4px; padding: 14px"><div style="font-size: 11px; color: #8A8A8A; letter-spacing: .06em" class="num">NOW</div><div style="font-weight: 600; margin: 4px 0 2px">Amount accepted</div><div style="font-size: 13px; color: #B4B4B4">Text — words and numbers mixed</div></div>
<div style="display: grid; place-items: center; color: #8A8A8A">{ic('arrow', 18)}</div>
<div style="border: 1px solid #3a3366; border-radius: 4px; padding: 14px; background: rgba(152,135,239,.06)"><div style="font-size: 11px; color: #8A8A8A; letter-spacing: .06em" class="num">AFTER</div><div style="font-weight: 600; margin: 4px 0 2px">Amount accepted</div><div style="font-size: 13px; color: #B4B4B4">A number, in KES millions, with 2 decimals</div></div>
</div>
<div style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px">
<div style="border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="padding: 10px 12px; font-weight: 500">How values convert</div>{exr}</div>
<div style="border: 1px solid #262626; border-radius: 4px; padding: 12px 14px">
<div style="font-weight: 500">1,246 of 1,248 values convert cleanly</div>
<div style="height: 6px; border-radius: 2px; background: #262626; margin: 10px 0; overflow: hidden; display: flex"><span class="growx" style="width: 99.84%; background: #9887ef"></span><span style="width: 0.16%; min-width: 3px; background: #f18a59"></span></div>
<div style="font-size: 13px; color: #B4B4B4">2 can’t be read as numbers and will be left empty:</div>
<ul style="margin: 6px 0 0; padding-left: 18px; font-size: 13px; color: #B4B4B4"><li><span class="num" style="color: #EFEFEF">“n/a”</span> — 91-day bill, 3 Jan 2025</li><li><span class="num" style="color: #EFEFEF">“—”</span> — 364-day bill, 14 Mar 2025</li></ul>
</div>
</div>
<div style="display: flex; gap: 10px; align-items: flex-start; font-size: 13px; color: #B4B4B4">{ic('info', 15, '#8A8A8A')}<span>The table is rebuilt to make this change. It stays readable while that happens, which takes a few seconds. Charts that use this column start working once it’s a number.</span></div>
{outcomes('The column holds numbers from now on. The 2 unreadable values are kept in the run’s history and come back if the run is rolled back.', 'The column stays as text. This week’s 3 auction rows are stored with their amounts as text, like the rest.')}
</div>'''

def change3():
    cols = [('Week ending', 'Date', 'The Friday the figures are for'), ('Usable reserves', 'Number · US$ millions', 'Foreign exchange the Central Bank can use'), ('Months of import cover', 'Number · 1 decimal', 'How many months of imports the reserves would pay for')]
    crs = ''.join(f'<tr><th scope="row" style="font-weight: 500">{a}</th><td style="color: #B4B4B4">{b}</td><td style="color: #8A8A8A; white-space: normal">{c}</td></tr>' for a, b, c in cols)
    return f'''<div style="display: flex; flex-direction: column; gap: 16px">
{why('Page 5 has weekly figures for the country’s usable foreign exchange reserves. None of the existing tables is about reserves, so they need a table of their own.')}
<div style="border: 1px solid #1f3a5c; border-radius: 4px; overflow: hidden; background: rgba(51,140,237,.04)">
<div style="padding: 14px 16px; display: flex; gap: 12px; align-items: flex-start">{ic('table', 18, '#338ced')}<div><div style="font-weight: 600; font-size: 16px">Foreign exchange reserves</div><div style="font-size: 13px; color: #B4B4B4">Usable foreign exchange reserves held by the Central Bank of Kenya, reported weekly in the CBK bulletin.</div></div></div>
<div style="overflow-x: auto"><table class="t" style="min-width: 560px"><thead><tr><th scope="col" style="width: 28%">Column</th><th scope="col" style="width: 28%">Holds</th><th scope="col" style="width: 44%">Meaning</th></tr></thead><tbody>{crs}</tbody></table></div>
</div>
<div style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px">
<div style="border: 1px solid #262626; border-radius: 4px; padding: 12px 14px"><div style="font-weight: 500; margin-bottom: 8px">First row it would store</div>
<div class="num" style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; font-size: 13px"><span style="color: #8A8A8A">18 Dec 2026</span><span>12,341</span><span>5.4</span></div>
<div style="font-size: 12px; color: #8A8A8A; margin-top: 8px">Earlier weeks can be filled by re-reading past bulletins.</div></div>
<div style="border: 1px solid #262626; border-radius: 4px; padding: 12px 14px"><div style="font-weight: 500; margin-bottom: 4px; display: flex; gap: 8px; align-items: center">{ic('eyeoff', 15, '#B4B4B4')}Who will see it</div>
<div style="font-size: 13px; color: #B4B4B4">Hidden from explorers until you grant access — that’s your setting for new tables. Admins see it straight away.</div>
<a href="Access.dc.html" class="lnk" style="font-size: 13px; display: inline-block; margin-top: 6px">Manage access</a></div>
</div>
{outcomes('The table is created and its first row stored. Next week’s run keeps it up to date.', 'No table is created and the reserves figures on page 5 are not stored. The agent will ask again next week if the page still has them.')}
</div>'''

def approval():
    titles = [('rev', 'Correct 4 exchange rates for 11 December', 'Exchange rates · 4 stored rows'),
              ('col', 'Store “Amount accepted” as a number', 'Treasury bill auctions · 1 column'),
              ('new', 'Create a table: Foreign exchange reserves', 'New table · 3 columns')]
    items = ''
    for i, (k, t, sub) in enumerate(titles):
        items += f'''<button type="button" onClick="{{{{c{i}.pick}}}}" aria-pressed="{{{{c{i}.sel}}}}" style="text-align: left; width: 100%; background: {{{{c{i}.bg}}}}; border: 1px solid {{{{c{i}.bd}}}}; border-radius: 4px; padding: 12px; color: #EFEFEF; display: flex; flex-direction: column; gap: 6px; transition: background .15s, border-color .15s">
<span style="display: flex; justify-content: space-between; gap: 8px; align-items: center"><span class="num" style="font-size: 11px; color: #8A8A8A">{i + 1} of 3</span>
<span style="display: inline-flex; align-items: center; gap: 6px; font-size: 11px; color: {{{{c{i}.dc}}}}"><span style="width: 7px; height: 7px; border-radius: {{{{c{i}.dr}}}}; background: {{{{c{i}.dbg}}}}; box-shadow: {{{{c{i}.dsh}}}}"></span>{{{{c{i}.dl}}}}</span></span>
<span style="font-weight: 500; font-size: 14px; line-height: 1.35">{t}</span>
<span style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap">{kchip(k)}<span style="font-size: 12px; color: #8A8A8A">{sub}</span></span>
</button>'''
    details = ''
    for i, (fn, (k, t, sub)) in enumerate(zip([change1, change2, change3], titles)):
        details += f'''<sc-if value="{{{{show{i}}}}}" hint-placeholder-val="{{{{ {"true" if i == 0 else "false"} }}}}"><div class="fade">
<div style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 4px">{kchip(k)}<span style="font-size: 12px; color: #8A8A8A">{sub}</span></div>
<h2 style="margin: 0 0 16px; font-size: 20px; font-weight: 600; letter-spacing: -0.015em">{t}</h2>
{fn()}
</div></sc-if>'''
    decision = f'''<div style="border-top: 1px solid #262626; padding-top: 16px; margin-top: 18px">
<sc-if value="{{{{undecided}}}}" hint-placeholder-val="{{{{ true }}}}">
<div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center">
{btn('Approve change', 'primary', icon='check', on='approve', size='l')}
{btn('Reject', 'secondary', icon='x', on='reject', size='l')}
{btn('Give feedback', 'ghost', icon='chat', on='openFb', size='l')}
<span style="margin-left: auto; font-size: 12px; color: #8A8A8A">Closes in <span class="num" style="color: #EFEFEF">{{{{left}}}}</span></span>
</div>
<sc-if value="{{{{fbOpen}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="margin-top: 12px; display: flex; flex-direction: column; gap: 8px">
<label for="fb" style="font-size: 13px; color: #B4B4B4">Tell the agent what to do instead. It will rethink this change and ask again.</label>
<textarea id="fb" rows="3" value="{{{{fb.v}}}}" onChange="{{{{fb.set}}}}" placeholder="For example: only correct the US dollar rate — the others look like a typing error in the bulletin." style="{INPUT}; resize: vertical; line-height: 1.5"></textarea>
<div style="display: flex; gap: 8px; justify-content: flex-end">{btn('Cancel', 'ghost', on='closeFb')}{btn('Send feedback', 'blue', icon='arrow', on='sendFb')}</div>
</div></sc-if>
</sc-if>
<sc-if value="{{{{decided}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap">
<span style="width: 8px; height: 8px; border-radius: {{{{cur.dr}}}}; background: {{{{cur.dbg}}}}; box-shadow: {{{{cur.dsh}}}}"></span><span style="font-weight: 500">{{{{cur.dl}}}}</span><span style="color: #8A8A8A; font-size: 13px">by Amina Wanjiru, just now</span>
<span style="flex: 1"></span>{btn('Undo', 'ghost', icon='undo', on='undo', size='s')}</div></sc-if>
</div>'''
    all_done = f'''<sc-if value="{{{{allDone}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="background: #171717; border: 1px solid #1d3d22; border-radius: 4px; padding: 14px 16px; display: flex; gap: 14px; align-items: center; flex-wrap: wrap">
<span style="width: 34px; height: 34px; border-radius: 50%; background: rgba(10,172,35,.15); color: #0aac23; display: grid; place-items: center; flex: none">{ic('check', 17)}</span>
<div style="flex: 1; min-width: 240px"><div style="font-weight: 600">All 3 decided — run #148 is carrying on</div><div style="font-size: 13px; color: #B4B4B4">{{{{summaryLine}}}}</div></div>
<a href="RunLive.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 8px 14px; font-weight: 500">Watch the run {ic('arrow', 14)}</a></div></sc-if>'''
    body = f'''<div class="fu" style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-end">
<div style="min-width: 0">{eyebrow('Approval · run <span style="color: #EFEFEF">#148</span> · asked at 15:30:41')}
<h1 style="margin: 6px 0 0; font-size: 28px; letter-spacing: -0.025em; font-weight: 600; line-height: 1.2">CBK weekly bulletin wants to make 3 changes</h1>
<div style="font-size: 13px; color: #8A8A8A; margin-top: 4px">The run is paused while you decide. Each change is decided on its own.</div></div>
<div style="min-width: 240px">
<div style="display: flex; justify-content: space-between; font-size: 12px; color: #8A8A8A; margin-bottom: 6px"><span>Treated as rejected in</span><span class="num" style="color: #EFEFEF; font-size: 14px">{{{{left}}}}</span></div>
<div style="height: 3px; background: #262626; border-radius: 2px; overflow: hidden"><span style="display: block; height: 100%; width: {{{{frac}}}}%; background: #fbb315; transition: width 1s linear"></span></div>
</div>
</div>
{all_done}
<div class="fu d1" style="display: grid; grid-template-columns: 320px minmax(0, 1fr); gap: 14px; align-items: start">
<div style="display: flex; flex-direction: column; gap: 8px">
{items}
<div style="display: flex; justify-content: space-between; font-size: 12px; color: #8A8A8A; padding: 4px 2px"><span><span class="num" style="color: #EFEFEF">{{{{nDone}}}}</span> of 3 decided</span><a href="RunLive.dc.html" class="lnk" style="color: #B4B4B4">Open the live run</a></div>
</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 20px 22px; min-width: 0">
{details}
{decision}
</div>
</div>'''
    vals = '''    const el = st.el || 0;
    const L = 2832 - el;
    v.left = this.mmss(L); v.frac = (L / 3600 * 100).toFixed(2);
    const sel = st.sel || 0;
    const dec = st.dec || {};
    const look = (d) => d === 'approved' ? { dl: 'Approved', dc: '#EFEFEF', dbg: '#0aac23', dsh: 'none', dr: '2px' }
      : d === 'rejected' ? { dl: 'Rejected', dc: '#EFEFEF', dbg: 'transparent', dsh: 'inset 0 0 0 1.5px #B4B4B4', dr: '2px' }
      : d === 'feedback' ? { dl: 'Feedback sent', dc: '#EFEFEF', dbg: '#338ced', dsh: 'none', dr: '50%' }
      : { dl: 'Waiting', dc: '#fbb315', dbg: '#fbb315', dsh: 'none', dr: '2px' };
    for (let i = 0; i < 3; i++) {
      const on = i === sel;
      v['c' + i] = Object.assign({ sel: on ? 'true' : 'false', bg: on ? '#1c1c1c' : '#171717', bd: on ? '#474747' : '#262626', pick: () => this.setState({ sel: i, fbOpen: false }) }, look(dec[i]));
      v['show' + i] = on;
    }
    v.cur = look(dec[sel]);
    v.undecided = !dec[sel]; v.decided = !!dec[sel];
    const n = Object.keys(dec).length; v.nDone = n; v.allDone = n === 3;
    const a = Object.values(dec).filter(x => x === 'approved').length, r = Object.values(dec).filter(x => x === 'rejected').length, f = n - a - r;
    v.summaryLine = a + ' approved, ' + r + ' rejected' + (f ? ', ' + f + ' sent back with feedback' : '') + '. The run will finish and write its summary.';
    const decide = (d, msg) => () => {
      const s = this.state || {}; const cur = s.sel || 0;
      const nd = Object.assign({}, s.dec || {}, { [cur]: d });
      let next = cur; for (let k = 1; k <= 3; k++) { const j = (cur + k) % 3; if (!nd[j]) { next = j; break; } }
      this.setState({ dec: nd, fbOpen: false });
      this.say(msg[cur]);
      clearTimeout(this._adv); if (next !== cur) this._adv = setTimeout(() => this.setState({ sel: next }), 900);
    };
    v.approve = decide('approved', ['Approved — 4 exchange rates will be corrected.', 'Approved — Amount accepted will hold numbers.', 'Approved — Foreign exchange reserves will be created.']);
    v.reject = decide('rejected', ['Rejected — the stored exchange rates stay as they are.', 'Rejected — Amount accepted stays as text.', 'Rejected — no new table will be created.']);
    v.sendFb = decide('feedback', ['Feedback sent — the agent will rethink the exchange rate corrections.', 'Feedback sent — the agent will rethink the column change.', 'Feedback sent — the agent will rethink the new table.']);
    v.fbOpen = !!st.fbOpen; v.openFb = () => this.setState({ fbOpen: true }); v.closeFb = () => this.setState({ fbOpen: false });
    v.fb = this.fld('fb', '');
    v.undo = () => { const s = this.state || {}; const nd = Object.assign({}, s.dec || {}); delete nd[s.sel || 0]; this.setState({ dec: nd }); };'''
    page('Approval.dc.html', 'Fumbo · Approval for run #148', shell('approvals', [('Approvals', 'Approvals.dc.html'), 'CBK weekly bulletin', '#148'], body),
         js_vals=vals, js_methods=TIMER_JS, preview_h=1300, did_mount=TIMER_MOUNT, will_unmount=' clearInterval(this._tick); clearTimeout(this._adv);')

def build():
    approvals(); approval()
