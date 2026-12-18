# Access, Settings and Users.
import json
from lib import *

EXPLORERS = [('GN', 'Grace Njeri', 'Research'), ('DK', 'David Kamau', 'Markets desk'), ('FA', 'Faith Achieng', 'Policy'), ('LC', 'Lucy Chebet', 'Policy'), ('SM', 'Samuel Mutua', 'Interns')]
TABLES = ['Exchange rates', 'Interbank rates', 'Treasury bills', 'Treasury bonds', 'Consumer prices', 'Fuel prices', 'NSE prices', 'Remittances', 'Domestic debt', 'Mobile money']
DEFAULT = [
    [1, 1, 1, 1, 1, 1, 1, 1, 0, 0],
    [1, 1, 1, 1, 0, 0, 1, 0, 1, 0],
    [1, 0, 1, 0, 1, 1, 0, 1, 0, 0],
    [1, 0, 0, 0, 1, 1, 0, 1, 0, 0],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0],
]

def access():
    head = '<th scope="col" style="width: 18%">Explorer</th>' + ''.join(f'<th scope="col" style="width: 7.2%; text-align: center; white-space: normal; line-height: 1.25; vertical-align: bottom">{t}</th>' for t in TABLES) + '<th scope="col" style="width: 10%; text-align: right">Sees</th>'
    body_rows = ''
    for u, (ini, name, team) in enumerate(EXPLORERS):
        cells = ''
        for t, tn in enumerate(TABLES):
            k = f'g{u}_{t}'
            cells += f'''<td style="text-align: center"><button type="button" onClick="{{{{{k}.flip}}}}" aria-pressed="{{{{{k}.on}}}}" aria-label="{name} can see {tn}" style="width: 22px; height: 22px; border-radius: 2px; border: 1px solid {{{{{k}.bd}}}}; background: {{{{{k}.bg}}}}; color: #0B0B0B; display: inline-grid; place-items: center; padding: 0; transition: background .12s, border-color .12s; box-shadow: {{{{{k}.ring}}}}"><span style="opacity: {{{{{k}.op}}}}; display: grid">{ic('check', 13, sw=3)}</span></button></td>'''
        body_rows += f'''<tr><th scope="row"><span style="display: flex; align-items: center; gap: 10px">{avatar(ini, 26)}<span><span style="display: block; font-weight: 500">{name}</span><span style="display: block; font-size: 12px; color: #8A8A8A">{team}</span></span></span></th>{cells}<td style="text-align: right"><span class="num">{{{{n{u}}}}}</span><span style="color: #8A8A8A"> of 10</span></td></tr>'''
    bar = f'''<sc-if value="{{{{dirty}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="position: sticky; bottom: 16px; z-index: 5; display: flex; align-items: center; gap: 12px; background: #EFEFEF; color: #0B0B0B; border-radius: 4px; padding: 10px 12px 10px 16px; box-shadow: 0 16px 40px rgba(0,0,0,.6); flex-wrap: wrap">
<span style="font-weight: 500"><span class="num">{{{{nChanges}}}}</span> unsaved {{{{changeWord}}}}</span><span style="font-size: 13px; color: #474747">Explorers see the change on their next action.</span><span style="flex: 1"></span>
<button type="button" onClick="{{{{discard}}}}" style="background: transparent; border: 0; color: #0B0B0B; padding: 6px 10px; font-size: 13px">Discard</button><button type="button" onClick="{{{{save}}}}" style="background: #0B0B0B; color: #EFEFEF; border: 0; border-radius: 2px; padding: 7px 14px; font-size: 13px; font-weight: 500">Save access</button></div></sc-if>'''
    body = f'''{h1('Access', 'Choose which data tables each explorer can see — on dashboards, in search and in Ask. Admins and the superuser see everything.', f'<a href="Settings.dc.html" class="btn-s" style="display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; font-size: 13px; border-radius: 2px; background: #171717; border: 1px solid #262626">{ic("eyeoff", 14)}New tables: hidden until granted</a>')}
<div class="fu d1" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="overflow-x: auto">
<table class="t" style="min-width: 1080px"><thead><tr>{head}</tr></thead><tbody>{body_rows}</tbody></table>
</div></div>
<div class="fu d2" style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px">
{card(f'<div style="display: flex; gap: 10px">{ic("info", 16, "#B4B4B4")}<div style="font-size: 13px; color: #B4B4B4"><div style="color: #EFEFEF; font-weight: 500; margin-bottom: 2px">Shared dashboards follow these choices</div>An explorer who can’t see Domestic debt won’t see that chart on Macro weekly. Everything else on it still shows.</div></div>', '14px')}
{card(f'<div style="display: flex; gap: 10px">{ic("table", 16, "#B4B4B4")}<div style="font-size: 13px; color: #B4B4B4"><div style="color: #EFEFEF; font-weight: 500; margin-bottom: 2px">Waiting for approval: Foreign exchange reserves</div>If it’s approved it starts hidden, and shows up here as a new column.</div></div>', '14px')}
</div>
{bar}'''
    vals = f'''    const D = {json.dumps(DEFAULT)};
    const g = st.g || D;
    let changes = 0;
    for (let u = 0; u < 5; u++) {{
      let n = 0;
      for (let t = 0; t < 10; t++) {{
        const on = !!g[u][t]; if (on) n++;
        const changed = on !== !!D[u][t]; if (changed) changes++;
        v['g' + u + '_' + t] = {{ on: on ? 'true' : 'false', bg: on ? '#338ced' : 'transparent', bd: on ? '#338ced' : '#3a3a3a', op: on ? 1 : 0, ring: changed ? '0 0 0 2px rgba(251,179,21,.55)' : 'none',
          flip: () => {{ const cur = ((this.state || {{}}).g || D).map(r => r.slice()); cur[u][t] = cur[u][t] ? 0 : 1; this.setState({{ g: cur }}); }} }};
      }}
      v['n' + u] = n;
    }}
    v.dirty = changes > 0; v.nChanges = changes; v.changeWord = changes === 1 ? 'change' : 'changes';
    v.discard = () => this.setState({{ g: null }});
    v.save = () => {{ this.say('Access saved for ' + changes + (changes === 1 ? ' table.' : ' tables.')); this.setState({{ g: null }}); }};'''
    page('Access.dc.html', 'Fumbo · Access', shell('access', ['Access'], body), js_vals=vals, preview_h=900)

# ---------------------------------------------------------------- settings
def settings():
    def opt_group(key, options):
        return '<div style="display: flex; gap: 6px; flex-wrap: wrap">' + ''.join(f'<button type="button" onClick="{{{{{key}.o{j}.pick}}}}" aria-pressed="{{{{{key}.o{j}.on}}}}" style="padding: 7px 12px; border-radius: 2px; font-size: 13px; border: 1px solid {{{{{key}.o{j}.bd}}}}; background: {{{{{key}.o{j}.bg}}}}; color: {{{{{key}.o{j}.fg}}}}">{o}</button>' for j, o in enumerate(options)) + '</div>'
    def row(icon, title, sub, inner):
        return f'''<section style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr); gap: 24px; padding: 20px 0; border-top: 1px solid #262626">
<div style="display: flex; gap: 12px">{ic(icon, 17, '#B4B4B4', style='margin-top: 2px')}<div><h2 style="margin: 0; font-size: 15px; font-weight: 600">{title}</h2><div style="font-size: 13px; color: #8A8A8A; margin-top: 2px">{sub}</div></div></div>
<div style="min-width: 0">{inner}</div></section>'''
    emails = ''.join(toggle(f'e{i}', f'e{i}.flip', t, s) + ('<div style="border-top: 1px solid #262626"></div>' if i < 3 else '') for i, (t, s) in enumerate([
        ('A run needs approval', 'Sent as soon as the run pauses'), ('A run fails', 'With the reason and what changed before it stopped'),
        ('An approval times out', 'The change was treated as rejected'), ('A new file matches no task', 'So no file in the watched folder is ignored')]))
    vis = f'''<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px">
<button type="button" onClick="{{{{vis.o0.pick}}}}" aria-pressed="{{{{vis.o0.on}}}}" style="text-align: left; padding: 12px; border-radius: 4px; border: 1px solid {{{{vis.o0.bd}}}}; background: {{{{vis.o0.bg2}}}}; color: #EFEFEF; display: flex; gap: 10px">{ic('eye', 16)}<span><span style="display: block; font-weight: 500">Visible to all explorers</span><span style="display: block; font-size: 12px; color: #8A8A8A; margin-top: 2px">As soon as the agent creates them</span></span></button>
<button type="button" onClick="{{{{vis.o1.pick}}}}" aria-pressed="{{{{vis.o1.on}}}}" style="text-align: left; padding: 12px; border-radius: 4px; border: 1px solid {{{{vis.o1.bd}}}}; background: {{{{vis.o1.bg2}}}}; color: #EFEFEF; display: flex; gap: 10px">{ic('eyeoff', 16)}<span><span style="display: block; font-weight: 500">Hidden until access is granted</span><span style="display: block; font-size: 12px; color: #8A8A8A; margin-top: 2px">You choose who sees each one in Access</span></span></button></div>'''
    signup = f'''<sc-if value="{{{{isSuper}}}}" hint-placeholder-val="{{{{ true }}}}">{row('users', 'Sign-up', 'Only the superuser can change this.', toggle('su', 'su.flip', 'Let people create their own accounts', 'New accounts start as explorers with no tables until access is granted. When off, only you can add people in Users.'))}</sc-if>'''
    bar = f'''<sc-if value="{{{{dirty}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="position: sticky; bottom: 16px; z-index: 5; display: flex; align-items: center; gap: 12px; background: #EFEFEF; color: #0B0B0B; border-radius: 4px; padding: 10px 12px 10px 16px; box-shadow: 0 16px 40px rgba(0,0,0,.6); flex-wrap: wrap">
<span style="font-weight: 500">Unsaved changes</span><span style="font-size: 13px; color: #474747">They take effect from the next check, run or email.</span><span style="flex: 1"></span>
<button type="button" onClick="{{{{discard}}}}" style="background: transparent; border: 0; color: #0B0B0B; padding: 6px 10px; font-size: 13px">Discard</button><button type="button" onClick="{{{{save}}}}" style="background: #0B0B0B; color: #EFEFEF; border: 0; border-radius: 2px; padding: 7px 14px; font-size: 13px; font-weight: 500">Save settings</button></div></sc-if>'''
    body = f'''{h1('Settings', 'These apply to everyone. Last changed by Amina Wanjiru on 2 January 2026, during setup.')}
<div class="fu d1" style="max-width: 1040px">
{row('folder', 'Watched folder', 'Files dropped here start the tasks that handle them.', f'<div class="num" style="background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 8px 10px; font-size: 13px; color: #B4B4B4; margin-bottom: 4px">/srv/fumbo/watched</div><div style="font-size: 12px; color: #8A8A8A; margin-bottom: 14px">The location is fixed in this version.</div><div style="font-size: 13px; color: #B4B4B4; font-weight: 500; margin-bottom: 8px">Look for new files every</div>' + opt_group('iv', ['1 minute', '5 minutes', '15 minutes', '1 hour']))}
{row('shield', 'Approval timeout', 'How long a run waits for a decision before treating the change as rejected.', opt_group('to', ['30 minutes', '1 hour', '4 hours', '24 hours']) + '<div style="font-size: 12px; color: #8A8A8A; margin-top: 8px">The 2 approvals open now keep the timeout they started with.</div>')}
{row('mail', 'Emails to admins', 'Admins always see these in the app.', '<div style="margin-top: -10px">' + emails + '</div>')}
{row('table', 'New data tables', 'Who can see a table when the agent creates one.', vis)}
{signup}
</div>
{bar}'''
    vals = '''    const D = { iv: 1, to: 1, vis: 1, em: [true, true, true, true], su: true };
    const S = Object.assign({}, D, st.s || {});
    const setS = (k, val) => this.setState({ s: Object.assign({}, (this.state || {}).s || {}, { [k]: val }) });
    const grp = (key, n) => { const g = {}; for (let j = 0; j < n; j++) { const on = S[key] === j; g['o' + j] = { on: on ? 'true' : 'false', bd: on ? '#338ced' : '#262626', bg: on ? 'rgba(51,140,237,.14)' : '#121212', bg2: on ? 'rgba(51,140,237,.08)' : '#121212', fg: on ? '#EFEFEF' : '#B4B4B4', pick: () => setS(key, j) }; } return g; };
    v.iv = grp('iv', 4); v.to = grp('to', 4); v.vis = grp('vis', 2);
    for (let i = 0; i < 4; i++) v['e' + i] = Object.assign(this.sw(S.em[i]), { flip: () => { const a = S.em.slice(); a[i] = !a[i]; setS('em', a); } });
    v.su = Object.assign(this.sw(S.su), { flip: () => setS('su', !S.su) });
    v.dirty = JSON.stringify(S) !== JSON.stringify(D);
    v.discard = () => this.setState({ s: null });
    v.save = () => { this.setState({ s: null }); this.say('Settings saved.'); };'''
    page('Settings.dc.html', 'Fumbo · Settings', shell('settings', ['Settings'], body), js_vals=vals, preview_h=1050)

# ---------------------------------------------------------------- users
USERS = [
    ('AW', 'Amina Wanjiru', 'amina.wanjiru@datadesk.co.ke', 'Superuser', 'Active', 'All tables', 'Now'),
    ('BO', 'Brian Otieno', 'brian.otieno@datadesk.co.ke', 'Admin', 'Active', 'All tables', '11:02'),
    ('KM', 'Kevin Mwangi', 'kevin.mwangi@datadesk.co.ke', 'Admin', 'Active', 'All tables', 'Yesterday'),
    ('GN', 'Grace Njeri', 'grace.njeri@datadesk.co.ke', 'Explorer', 'Active', '8 of 10', '14:47'),
    ('DK', 'David Kamau', 'david.kamau@datadesk.co.ke', 'Explorer', 'Active', '6 of 10', '16 Dec'),
    ('FA', 'Faith Achieng', 'faith.achieng@datadesk.co.ke', 'Explorer', 'Signed up', '5 of 10', '12 Dec'),
    ('LC', 'Lucy Chebet', 'lucy.chebet@datadesk.co.ke', 'Explorer', 'Must choose a password', '4 of 10', 'Never'),
    ('SM', 'Samuel Mutua', 'samuel.mutua@datadesk.co.ke', 'Explorer', 'Active', '1 of 10', '3 Dec'),
]

def users():
    rows = ''
    for i, (ini, name, email, role, stt, sees, last) in enumerate(USERS):
        if role == 'Superuser':
            rc = '<span style="display: inline-flex; gap: 6px; align-items: center; font-size: 13px">' + ic('key', 13, '#B4B4B4') + 'Superuser</span>'
        else:
            rc = f'<select value="{{{{r{i}.v}}}}" onChange="{{{{r{i}.set}}}}" aria-label="Role for {name}" style="background: #121212; border: 1px solid #262626; border-radius: 2px; color: #EFEFEF; padding: 5px 8px; font-size: 13px"><option>Admin</option><option>Explorer</option></select>'
        sm = {'Active': '<span style="width: 7px; height: 7px; border-radius: 2px; background: #0aac23"></span>',
              'Signed up': '<span style="width: 7px; height: 7px; border-radius: 50%; background: #338ced"></span>',
              'Must choose a password': '<span style="width: 7px; height: 7px; border-radius: 2px; box-shadow: inset 0 0 0 1.5px #fbb315"></span>'}[stt]
        sees_html = f'<a href="Access.dc.html" class="lnk" style="color: #B4B4B4">{sees}</a>' if 'of' in sees else f'<span style="color: #8A8A8A">{sees}</span>'
        act = '' if role == 'Superuser' else btn('Reset password', 'ghost', on=f'reset{i}', size='s')
        rows += f'''<tr><th scope="row"><span style="display: flex; align-items: center; gap: 10px">{avatar(ini, 28)}<span><span style="display: block; font-weight: 500">{name}</span><span style="display: block; font-size: 12px; color: #8A8A8A">{email}</span></span></span></th>
<td>{rc}</td><td><span style="display: inline-flex; align-items: center; gap: 7px; color: #B4B4B4">{sm}{stt}</span></td><td>{sees_html}</td><td class="num" style="color: #8A8A8A">{last}</td><td style="text-align: right">{act}</td></tr>'''
    add_body = f'''<sc-if value="{{{{addForm}}}}" hint-placeholder-val="{{{{ true }}}}"><div style="display: flex; flex-direction: column; gap: 14px">
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Full name</span><input value="{{{{an.v}}}}" onChange="{{{{an.set}}}}" placeholder="Wanjiku Mwangi" style="{INPUT}"></label>
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Email</span><input type="email" value="{{{{ae.v}}}}" onChange="{{{{ae.set}}}}" placeholder="name@datadesk.co.ke" style="{INPUT}"></label>
<div style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Role</span>
<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px">
<button type="button" onClick="{{{{rEx.pick}}}}" aria-pressed="{{{{rEx.on}}}}" style="text-align: left; padding: 10px 12px; border-radius: 4px; border: 1px solid {{{{rEx.bd}}}}; background: {{{{rEx.bg}}}}; color: #EFEFEF"><span style="display: block; font-weight: 500">Explorer</span><span style="display: block; font-size: 12px; color: #8A8A8A">Explores the tables you give them</span></button>
<button type="button" onClick="{{{{rAd.pick}}}}" aria-pressed="{{{{rAd.on}}}}" style="text-align: left; padding: 10px 12px; border-radius: 4px; border: 1px solid {{{{rAd.bd}}}}; background: {{{{rAd.bg}}}}; color: #EFEFEF"><span style="display: block; font-weight: 500">Admin</span><span style="display: block; font-size: 12px; color: #8A8A8A">Sets up tasks, approves changes, sees all data</span></button>
</div></div></div></sc-if>
<sc-if value="{{{{addDone}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; gap: 10px; align-items: center"><span style="width: 20px; height: 20px; border-radius: 50%; background: #0aac23; color: #0B0B0B; display: grid; place-items: center">{ic('check', 12, sw=3)}</span><span style="font-weight: 500">{{{{addedLine}}}}</span></div>
<div style="font-size: 13px; color: #B4B4B4">Give them this temporary password. It’s shown only once; they’ll choose their own when they first sign in.</div>
<div style="display: flex; gap: 8px"><span class="num" style="flex: 1; background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 9px 12px; font-size: 15px; letter-spacing: .04em">tide-mango-4821</span>{btn('Copy', 'secondary', on='copyPw')}</div></div></sc-if>'''
    add_actions = f'''<sc-if value="{{{{addForm}}}}" hint-placeholder-val="{{{{ true }}}}">{btn('Cancel', 'secondary', on='closeAdd')}{btn('Add user', 'primary', on='doAdd')}</sc-if><sc-if value="{{{{addDone}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Done', 'primary', on='closeAdd')}</sc-if>'''
    add_dlg = dialog('addOpen', 'closeAdd', 'Add a user', add_body, add_actions, width=480)
    reset_dlg = dialog('rsOpen', 'closeRs', 'Reset password for {{rsName}}?', '<sc-if value="{{rsAsk}}" hint-placeholder-val="{{ true }}"><p style="margin: 0; color: #B4B4B4">Their current password stops working. They get a temporary one from you and choose their own at their next sign-in.</p></sc-if><sc-if value="{{rsDone}}" hint-placeholder-val="{{ false }}"><div class="pop" style="display: flex; flex-direction: column; gap: 10px"><div style="color: #B4B4B4; font-size: 13px">New temporary password — shown only once:</div><span class="num" style="background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 9px 12px; font-size: 15px; letter-spacing: .04em">lake-ember-3307</span></div></sc-if>',
                       '<sc-if value="{{rsAsk}}" hint-placeholder-val="{{ true }}">' + btn('Cancel', 'secondary', on='closeRs') + btn('Reset password', 'primary', on='doRs') + '</sc-if><sc-if value="{{rsDone}}" hint-placeholder-val="{{ false }}">' + btn('Done', 'primary', on='closeRs') + '</sc-if>')
    right = btn('Add user', 'primary', icon='plus', on='openAdd')
    body = f'''{h1('Users', 'Add people and choose what they can do. A role change takes effect on the person’s next action.', right)}
<div class="fu d1" style="display: flex; gap: 10px; align-items: center; font-size: 13px; color: #B4B4B4; background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 10px 14px; flex-wrap: wrap">{ic('users', 15)}<span>Self sign-up is <span style="color: #EFEFEF">on</span> — people can create their own accounts, which start as explorers with no tables.</span><a href="Settings.dc.html" class="lnk" style="margin-left: auto; color: #EFEFEF">Change in Settings</a></div>
<div class="fu d2" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="overflow-x: auto">
<table class="t" style="min-width: 960px"><thead><tr><th scope="col" style="width: 30%">Person</th><th scope="col" style="width: 15%">Role</th><th scope="col" style="width: 20%">Status</th><th scope="col" style="width: 12%">Tables they see</th><th scope="col" style="width: 10%">Last active</th><th scope="col" style="width: 13%; text-align: right"><br></th></tr></thead><tbody>{rows}</tbody></table>
</div></div>
<div style="display: flex; gap: 18px; flex-wrap: wrap; font-size: 12px; color: #8A8A8A"><span><span class="num" style="color: #EFEFEF">1</span> superuser</span><span><span class="num" style="color: #EFEFEF">2</span> admins</span><span><span class="num" style="color: #EFEFEF">5</span> explorers</span></div>
{add_dlg}{reset_dlg}'''
    roles = json.dumps([u[3] for u in USERS])
    names = json.dumps([u[1] for u in USERS])
    vals = f'''    const R = {roles}; const N = {names};
    R.forEach((r, i) => {{ if (r === 'Superuser') return; const f = this.fld('r' + i, r); const first = N[i].split(' ')[0];
      v['r' + i] = {{ v: f.v, set: (e) => {{ f.set(e); this.say(first + ' is now ' + (e.target.value === 'Admin' ? 'an admin' : 'an explorer') + '. It takes effect on their next action.'); }} }};
      v['reset' + i] = () => this.setState({{ rs: i, rsPhase: 'ask' }}); }});
    v.rsOpen = st.rs != null; v.rsName = st.rs != null ? N[st.rs] : ''; v.rsAsk = st.rsPhase !== 'done'; v.rsDone = st.rsPhase === 'done';
    v.closeRs = () => this.setState({{ rs: null }}); v.doRs = () => this.setState({{ rsPhase: 'done' }});
    v.addOpen = !!st.addOpen; v.addForm = !st.added; v.addDone = !!st.added;
    v.openAdd = () => this.setState({{ addOpen: true, added: false }}); v.closeAdd = () => this.setState({{ addOpen: false }});
    v.an = this.fld('an', ''); v.ae = this.fld('ae', '');
    const ad = st.newRole === 'Admin';
    v.rEx = {{ on: ad ? 'false' : 'true', bd: ad ? '#262626' : '#338ced', bg: ad ? '#121212' : 'rgba(51,140,237,.08)', pick: () => this.setState({{ newRole: 'Explorer' }}) }};
    v.rAd = {{ on: ad ? 'true' : 'false', bd: ad ? '#338ced' : '#262626', bg: ad ? 'rgba(51,140,237,.08)' : '#121212', pick: () => this.setState({{ newRole: 'Admin' }}) }};
    v.addedLine = (v.an.v || 'Wanjiku Mwangi') + ' can sign in now as ' + (ad ? 'an admin' : 'an explorer');
    v.doAdd = () => this.setState({{ added: true }});
    v.copyPw = () => this.say('Copied the temporary password.');'''
    page('Users.dc.html', 'Fumbo · Users', shell('users', ['Users'], body), js_vals=vals, preview_h=900)

def build():
    access(); settings(); users()
