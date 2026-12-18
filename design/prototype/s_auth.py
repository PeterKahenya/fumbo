# Sign in, sign up, change password, first-time setup.
from lib import *

AUTH_CSS = '''
.dots{position:absolute;inset:0;background-image:radial-gradient(#2a2a2a 1.1px,transparent 1.6px);background-size:16px 16px}
.dots-lit{position:absolute;inset:0;background-image:radial-gradient(#338ced 1.3px,transparent 1.8px);background-size:16px 16px;
-webkit-mask-image:linear-gradient(115deg,transparent 35%,#000 50%,transparent 65%);mask-image:linear-gradient(115deg,transparent 35%,#000 50%,transparent 65%);
-webkit-mask-size:300% 100%;mask-size:300% 100%;-webkit-mask-position:0 0;mask-position:0 0;opacity:0;animation:litsweep 6s ease-in-out infinite}
@keyframes litsweep{0%{-webkit-mask-position:100% 0;mask-position:100% 0;opacity:0}15%{opacity:.9}85%{opacity:.9}100%{-webkit-mask-position:0% 0;mask-position:0% 0;opacity:0}}
.okdot{animation:pop .25s ease-out backwards}
.chk{stroke-dasharray:30;animation:chk .6s .2s ease-out backwards}
@keyframes chk{from{stroke-dashoffset:30}to{stroke-dashoffset:0}}
.bigring{animation:bigring 2.4s ease-out infinite}
@keyframes bigring{0%{box-shadow:0 0 0 0 rgba(10,172,35,.45)}70%{box-shadow:0 0 0 22px rgba(10,172,35,0)}100%{box-shadow:0 0 0 0 rgba(10,172,35,0)}}
@media (prefers-reduced-motion: reduce){.dots-lit{animation:none;opacity:0}}
'''

def auth_frame(form, title_tag):
    return f'''<div style="{VARS}; background: #0B0B0B; color: #EFEFEF; font-family: Geist, system-ui, sans-serif; font-size: 14px; line-height: 1.5; min-height: 100vh; display: flex; flex-wrap: wrap">
<div style="flex: 1 1 520px; position: relative; overflow: hidden; border-right: 1px solid #1c1c1c; min-height: 360px; display: flex; flex-direction: column; justify-content: space-between; padding: 40px 48px; box-sizing: border-box">
<div class="dots" aria-hidden="true"></div><div class="dots-lit" aria-hidden="true"></div>
<div style="position: relative">{logo(24)}</div>
<div style="position: relative; max-width: 460px">
<div class="fu" style="margin-bottom: 28px">{mark(84)}</div>
<p class="fu d1" style="margin: 0; font-size: 30px; line-height: 1.2; letter-spacing: -0.02em; font-weight: 600">Data from any source, in tables you can trust.</p>
<p class="fu d2" style="margin: 14px 0 0; color: #B4B4B4; font-size: 15px">Fumbo reads bulletins, spreadsheets and web pages, keeps the figures in order, and asks before it changes anything important.</p>
</div>
<div class="num" style="position: relative; font-size: 11px; color: #8A8A8A; letter-spacing: .06em">FUMBO · v1.0</div>
</div>
<div style="flex: 1 1 480px; display: flex; align-items: center; justify-content: center; padding: 48px 24px; box-sizing: border-box">
<div class="fu d1" style="width: 100%; max-width: 380px">
{form}
</div>
</div>
</div>'''

def signin():
    form = f'''<h1 style="margin: 0 0 4px; font-size: 26px; letter-spacing: -0.025em; font-weight: 600">Sign in</h1>
<p style="margin: 0 0 26px; color: #8A8A8A">Use the email and password for your Fumbo account.</p>
<div style="display: flex; flex-direction: column; gap: 16px">
{field('Email', inp(placeholder='you@organisation.go.ke', type_='email', attrs=' autocomplete="email"'))}
{field('Password', inp(placeholder='Your password', type_='password', attrs=' autocomplete="current-password"'))}
<a href="Home.dc.html" class="btn-p" style="display: flex; align-items: center; justify-content: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 10px 14px; font-weight: 500; margin-top: 4px">Sign in {ic('arrow', 15)}</a>
</div>
<div style="margin-top: 22px; padding-top: 18px; border-top: 1px solid #262626; display: flex; flex-direction: column; gap: 10px; font-size: 13px; color: #8A8A8A">
<sc-if value="{{{{signupOn}}}}" hint-placeholder-val="{{{{ true }}}}"><div>New here? <a href="SignUp.dc.html" class="lnk" style="color: #EFEFEF">Create an account</a></div></sc-if>
<sc-if value="{{{{signupOff}}}}" hint-placeholder-val="{{{{ false }}}}"><div>Need an account? Ask your Fumbo superuser to add you.</div></sc-if>
<div>Forgot your password? Your superuser can set a temporary one for you.</div>
<div style="display: flex; align-items: center; gap: 8px; margin-top: 6px; color: #B4B4B4">{ic('sliders', 14)}<span>First time running Fumbo? <a href="Setup.dc.html" class="lnk" style="color: #EFEFEF">Start setup</a></span></div>
</div>'''
    vals = '''    const on = this.props.signupOn ?? true;
    v.signupOn = on; v.signupOff = !on;'''
    page('SignIn.dc.html', 'Fumbo · Sign in', auth_frame(form, 'Sign in'), js_vals=vals,
         props={'signupOn': {'editor': 'boolean', 'default': True, 'section': 'Settings'}}, preview_h=900, extra_css=AUTH_CSS)

def signup():
    form = f'''<h1 style="margin: 0 0 4px; font-size: 26px; letter-spacing: -0.025em; font-weight: 600">Create your account</h1>
<p style="margin: 0 0 24px; color: #8A8A8A">You'll start as an explorer. An admin decides which data tables you can see.</p>
<div style="display: flex; flex-direction: column; gap: 16px">
{field('Full name', inp(placeholder='Grace Njeri', attrs=' autocomplete="name"'))}
{field('Work email', inp(placeholder='you@organisation.go.ke', type_='email', attrs=' autocomplete="email"'))}
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Password</span>
<input type="password" value="{{{{pw.v}}}}" onChange="{{{{pw.set}}}}" placeholder="At least 12 characters" autocomplete="new-password" style="{INPUT}">
<span style="display: flex; gap: 4px; margin-top: 2px" aria-hidden="true"><sc-for list="{{{{bars}}}}" as="b" hint-placeholder-count="4"><span style="flex: 1; height: 3px; border-radius: 2px; background: {{{{b.c}}}}; transition: background .25s"></span></sc-for></span>
<span style="font-size: 12px; color: #8A8A8A">{{{{strength}}}}</span></label>
<a href="Home.dc.html" class="btn-p" style="display: flex; align-items: center; justify-content: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 10px 14px; font-weight: 500; margin-top: 4px">Create account {ic('arrow', 15)}</a>
</div>
<div style="margin-top: 22px; padding-top: 18px; border-top: 1px solid #262626; font-size: 13px; color: #8A8A8A">Already have an account? <a href="SignIn.dc.html" class="lnk" style="color: #EFEFEF">Sign in</a></div>'''
    vals = '''    v.pw = this.fld('pw', '');
    const p = v.pw.v || '';
    let s = 0; if (p.length >= 8) s++; if (p.length >= 12) s++; if (/[0-9]/.test(p) && /[a-zA-Z]/.test(p)) s++; if (/[^a-zA-Z0-9]/.test(p) && p.length >= 12) s++;
    const cols = ['#dc3c3d', '#f18a59', '#fbb315', '#0aac23'];
    v.bars = [0, 1, 2, 3].map(i => ({ c: i < s ? cols[s - 1] : '#262626' }));
    v.strength = p ? ['Too short', 'Weak — add more characters', 'Fair — add a number or symbol', 'Good', 'Strong'][s] : 'Use 12 or more characters, with a number or symbol.';'''
    page('SignUp.dc.html', 'Fumbo · Create account', auth_frame(form, 'Create account'), js_vals=vals, preview_h=900, extra_css=AUTH_CSS)

def change_password():
    form = f'''<div style="display: inline-flex; align-items: center; gap: 8px; font-size: 12px; color: #B4B4B4; border: 1px solid #262626; border-radius: 2px; padding: 3px 9px; margin-bottom: 16px">{ic('lock', 13)}One more step</div>
<h1 style="margin: 0 0 4px; font-size: 26px; letter-spacing: -0.025em; font-weight: 600">Choose your own password</h1>
<p style="margin: 0 0 24px; color: #8A8A8A">Your superuser created this account with a temporary password. Pick a new one to carry on.</p>
<div style="display: flex; flex-direction: column; gap: 16px">
{field('Temporary password', inp(placeholder='From your superuser', type_='password', attrs=' autocomplete="current-password"'))}
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">New password</span>
<input type="password" value="{{{{np.v}}}}" onChange="{{{{np.set}}}}" placeholder="At least 12 characters" autocomplete="new-password" style="{INPUT}"></label>
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Type it again</span>
<input type="password" value="{{{{cp.v}}}}" onChange="{{{{cp.set}}}}" placeholder="Same as above" autocomplete="new-password" style="{INPUT}"></label>
<ul style="list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 13px">
<sc-for list="{{{{rules}}}}" as="r" hint-placeholder-count="3"><li style="display: flex; align-items: center; gap: 8px; color: {{{{r.col}}}}"><span style="width: 16px; height: 16px; border-radius: 50%; display: grid; place-items: center; background: {{{{r.bg}}}}; color: #0B0B0B; flex: none; transition: background .2s">{ic('check', 11, sw=3)}</span>{{{{r.t}}}}</li></sc-for>
</ul>
<a href="Home.dc.html" class="btn-p" style="display: flex; align-items: center; justify-content: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 10px 14px; font-weight: 500; margin-top: 4px">Save and continue {ic('arrow', 15)}</a>
</div>'''
    vals = '''    v.np = this.fld('np', ''); v.cp = this.fld('cp', '');
    const a = v.np.v || '', b = v.cp.v || '';
    const ok = [a.length >= 12, /[0-9]/.test(a) || /[^a-zA-Z0-9]/.test(a), a.length > 0 && a === b];
    const t = ['12 or more characters', 'At least one number or symbol', 'Both passwords match'];
    v.rules = t.map((x, i) => ({ t: x, col: ok[i] ? '#EFEFEF' : '#8A8A8A', bg: ok[i] ? '#0aac23' : '#262626' }));'''
    page('ChangePassword.dc.html', 'Fumbo · Choose a password', auth_frame(form, 'Choose a password'), js_vals=vals, preview_h=900, extra_css=AUTH_CSS)

# ---------------------------------------------------------------- setup wizard
def setup():
    steps = ['Watched files and approvals', 'Emails and visibility', 'First tasks', 'Done']
    stepper = ''
    for i, s in enumerate(steps):
        stepper += f'''<div style="min-width: 0">
<span style="display: block; height: 3px; border-radius: 2px; background: #262626; position: relative; overflow: hidden"><span style="position: absolute; inset: 0; background: #338ced; transform-origin: 0 50%; transform: scaleX({{{{st{i}.fill}}}}); transition: transform .45s cubic-bezier(.2,.7,.2,1)"></span></span>
<span style="display: flex; align-items: center; gap: 8px; margin-top: 10px; min-width: 0">
<span class="num" style="width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-size: 11px; font-weight: 600; flex: none; background: {{{{st{i}.bg}}}}; color: {{{{st{i}.fg}}}}; box-shadow: inset 0 0 0 1px {{{{st{i}.ring}}}}; transition: all .25s">{i + 1}</span>
<span style="font-size: 13px; color: {{{{st{i}.tc}}}}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{s}</span></span>
</div>'''

    def opt_group(key, options, hint):
        btns = ''
        for j, o in enumerate(options):
            btns += f'<button type="button" onClick="{{{{{key}.o{j}.pick}}}}" aria-pressed="{{{{{key}.o{j}.on}}}}" style="padding: 7px 12px; border-radius: 2px; font-size: 13px; border: 1px solid {{{{{key}.o{j}.bd}}}}; background: {{{{{key}.o{j}.bg}}}}; color: {{{{{key}.o{j}.fg}}}}">{o}</button>'
        return f'<div style="display: flex; gap: 6px; flex-wrap: wrap">{btns}</div><div style="font-size: 12px; color: #8A8A8A; margin-top: 6px">{hint}</div>'

    s1 = f'''<div class="fu" style="display: flex; flex-direction: column; gap: 22px">
<div><h2 style="margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -0.015em">Watched files and approvals</h2>
<p style="margin: 4px 0 0; color: #8A8A8A">You can change all of this later in Settings.</p></div>
{card(f"""<div style="display: flex; gap: 12px; align-items: flex-start">{ic('folder', 18, '#B4B4B4')}<div style="flex: 1; min-width: 0">
<div style="font-weight: 500">Watched folder</div>
<div style="font-size: 13px; color: #8A8A8A; margin: 2px 0 10px">Drop files here and tasks that handle them start on their own. The location is fixed in this version.</div>
<div class="num" style="background: #121212; border: 1px solid #262626; border-radius: 2px; padding: 8px 10px; font-size: 13px; color: #B4B4B4">/srv/fumbo/watched</div>
<div style="margin-top: 16px; font-size: 13px; color: #B4B4B4; font-weight: 500; margin-bottom: 8px">Look for new files every</div>
{opt_group('iv', ['1 minute', '5 minutes', '15 minutes', '1 hour'], 'Shorter means files are picked up sooner.')}
</div></div>""", '18px')}
{card(f"""<div style="display: flex; gap: 12px; align-items: flex-start">{ic('shield', 18, '#B4B4B4')}<div style="flex: 1; min-width: 0">
<div style="font-weight: 500">Approval timeout</div>
<div style="font-size: 13px; color: #8A8A8A; margin: 2px 0 12px">Some changes wait for an admin: new tables, changed or removed columns, and edits or deletions of stored rows. If nobody decides in time, the change is treated as rejected and the run carries on without it.</div>
{opt_group('to', ['30 minutes', '1 hour', '4 hours', '24 hours'], 'Runs of the same task wait while an approval is open.')}
</div></div>""", '18px')}
</div>'''

    s2 = f'''<div class="fu" style="display: flex; flex-direction: column; gap: 22px">
<div><h2 style="margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -0.015em">Emails and visibility</h2>
<p style="margin: 4px 0 0; color: #8A8A8A">Admins always see these in the app. Choose which also go out by email.</p></div>
{card(f"""<div style="font-weight: 500; margin-bottom: 4px">Email admins when</div>
<div style="display: flex; flex-direction: column">
{toggle('e0', 'e0.flip', 'A run needs approval', 'Sent as soon as the run pauses')}
<div style="border-top: 1px solid #262626"></div>
{toggle('e1', 'e1.flip', 'A run fails', 'With the reason and what changed before it stopped')}
<div style="border-top: 1px solid #262626"></div>
{toggle('e2', 'e2.flip', 'An approval times out', 'The change was treated as rejected')}
<div style="border-top: 1px solid #262626"></div>
{toggle('e3', 'e3.flip', 'A new file matches no task', 'So no file in the watched folder is ignored')}
</div>""", '16px 18px')}
{card(f"""<div style="font-weight: 500">New data tables</div>
<div style="font-size: 13px; color: #8A8A8A; margin: 2px 0 12px">When the agent creates a table, who can see it? Admins always see everything.</div>
<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px">
<button type="button" onClick="{{{{vis.o0.pick}}}}" aria-pressed="{{{{vis.o0.on}}}}" style="text-align: left; padding: 12px; border-radius: 4px; border: 1px solid {{{{vis.o0.bd}}}}; background: {{{{vis.o0.bg2}}}}; color: #EFEFEF; display: flex; gap: 10px">{ic('eye', 16)}<span><span style="display: block; font-weight: 500">Visible to all explorers</span><span style="display: block; font-size: 12px; color: #8A8A8A; margin-top: 2px">Good when most data is for everyone</span></span></button>
<button type="button" onClick="{{{{vis.o1.pick}}}}" aria-pressed="{{{{vis.o1.on}}}}" style="text-align: left; padding: 12px; border-radius: 4px; border: 1px solid {{{{vis.o1.bd}}}}; background: {{{{vis.o1.bg2}}}}; color: #EFEFEF; display: flex; gap: 10px">{ic('eyeoff', 16)}<span><span style="display: block; font-weight: 500">Hidden until access is granted</span><span style="display: block; font-size: 12px; color: #8A8A8A; margin-top: 2px">You choose who sees each new table</span></span></button>
</div>""", '18px')}
</div>'''

    task_row = lambda icon, name, sub, trig: f'''<div style="display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-top: 1px solid #262626">{ic(icon, 16, '#B4B4B4')}<div style="flex: 1; min-width: 0"><div style="font-weight: 500">{name}</div><div style="font-size: 12px; color: #8A8A8A">{sub}</div></div>{chip(trig)}</div>'''
    s3 = f'''<div class="fu" style="display: flex; flex-direction: column; gap: 22px">
<div><h2 style="margin: 0; font-size: 20px; font-weight: 600; letter-spacing: -0.015em">First tasks <span style="color: #8A8A8A; font-weight: 400">· optional</span></h2>
<p style="margin: 4px 0 0; color: #8A8A8A">A task tells Fumbo what to read and when. You can finish setup without any and add them later.</p></div>
<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px">
<button type="button" onClick="{{{{addWeb}}}}" class="card-a" style="text-align: left; background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px; color: #EFEFEF">{ic('globe', 18)}<div style="font-weight: 500; margin-top: 10px">A web page</div><div style="font-size: 12px; color: #8A8A8A">Read a page on a schedule, like a weekly bulletin</div></button>
<button type="button" onClick="{{{{addFile}}}}" class="card-a" style="text-align: left; background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px; color: #EFEFEF">{ic('upload', 18)}<div style="font-weight: 500; margin-top: 10px">A file</div><div style="font-size: 12px; color: #8A8A8A">Upload a document once — PDF, Excel, Word, CSV</div></button>
<button type="button" onClick="{{{{addWatch}}}}" class="card-a" style="text-align: left; background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px; color: #EFEFEF">{ic('folder', 18)}<div style="font-weight: 500; margin-top: 10px">Files that arrive</div><div style="font-size: 12px; color: #8A8A8A">Pick up matching files dropped in the watched folder</div></button>
</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden">
<div style="display: flex; justify-content: space-between; padding: 10px 14px; font-size: 13px"><span style="font-weight: 500">Tasks to create</span><span class="num" style="color: #8A8A8A">{{{{taskCount}}}}</span></div>
<sc-if value="{{{{noTasks}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="border-top: 1px solid #262626; padding: 18px 14px; color: #8A8A8A; font-size: 13px">None yet. That's fine — you can finish now.</div></sc-if>
<sc-if value="{{{{t0}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="pop">{task_row('globe', 'CBK weekly bulletin', 'centralbank.go.ke/weekly-bulletin', 'Fridays at 15:30')}</div></sc-if>
<sc-if value="{{{{t1}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop">{task_row('upload', 'Treasury bond auctions, 2010–2026', 'treasury_bond_auctions_2010_2026.xlsx · 2.3 MB', 'Once, now')}</div></sc-if>
<sc-if value="{{{{t2}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop">{task_row('folder', 'NSE daily prices', 'watched/nse/daily_*.csv', 'When a file arrives')}</div></sc-if>
</div>
</div>'''

    s4 = f'''<div class="fu" style="display: flex; flex-direction: column; align-items: center; text-align: center; gap: 14px; padding: 36px 0 12px">
<span class="bigring" style="width: 64px; height: 64px; border-radius: 50%; background: #0aac23; display: grid; place-items: center; color: #0B0B0B"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path class="chk" d="M20 6 9 17l-5-5"></path></svg></span>
<h2 style="margin: 8px 0 0; font-size: 24px; font-weight: 600; letter-spacing: -0.02em">Fumbo is set up</h2>
<p style="margin: 0; color: #8A8A8A; max-width: 460px">Settings are saved. Later sign-ins go straight to Home. {{{{doneLine}}}}</p>
<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; width: 100%; max-width: 560px; margin-top: 10px; text-align: left">
{card('<div style="font-size: 12px; color: #8A8A8A">New files checked</div><div style="font-weight: 500">every {{ivLabel}}</div>', '12px')}
{card('<div style="font-size: 12px; color: #8A8A8A">Approvals wait</div><div style="font-weight: 500">{{toLabel}}</div>', '12px')}
{card('<div style="font-size: 12px; color: #8A8A8A">New tables</div><div style="font-weight: 500">{{visLabel}}</div>', '12px')}
</div>
<a href="Home.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 8px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 10px 16px; font-weight: 500; margin-top: 12px">Go to Fumbo {ic('arrow', 15)}</a>
</div>'''

    body = f'''<div style="{VARS}; background: #0B0B0B; color: #EFEFEF; font-family: Geist, system-ui, sans-serif; font-size: 14px; line-height: 1.5; min-height: 100vh">
<header style="display: flex; align-items: center; justify-content: space-between; padding: 16px 32px; border-bottom: 1px solid #1c1c1c; gap: 16px; flex-wrap: wrap">
{logo(19)}
<span style="font-size: 13px; color: #8A8A8A">First-time setup · signed in as Amina Wanjiru</span>
</header>
<div style="max-width: 820px; margin: 0 auto; padding: 32px 24px 56px; box-sizing: border-box">
<h1 class="fu" style="margin: 0; font-size: 30px; letter-spacing: -0.025em; font-weight: 600">Let's get Fumbo ready</h1>
<p class="fu d1" style="margin: 6px 0 26px; color: #8A8A8A">Four short steps. Nothing runs until you finish.</p>
<div class="fu d2" style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 30px">{stepper}</div>
<sc-if value="{{{{is0}}}}" hint-placeholder-val="{{{{ true }}}}">{s1}</sc-if>
<sc-if value="{{{{is1}}}}" hint-placeholder-val="{{{{ false }}}}">{s2}</sc-if>
<sc-if value="{{{{is2}}}}" hint-placeholder-val="{{{{ false }}}}">{s3}</sc-if>
<sc-if value="{{{{is3}}}}" hint-placeholder-val="{{{{ false }}}}">{s4}</sc-if>
<sc-if value="{{{{showNav}}}}" hint-placeholder-val="{{{{ true }}}}">
<div style="display: flex; justify-content: space-between; align-items: center; margin-top: 26px; padding-top: 18px; border-top: 1px solid #262626; gap: 12px; flex-wrap: wrap">
<sc-if value="{{{{canBack}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Back', 'ghost', icon='left', on='back')}</sc-if>
<sc-if value="{{{{noBack}}}}" hint-placeholder-val="{{{{ true }}}}"><span></span></sc-if>
<div style="display: flex; gap: 8px">
<sc-if value="{{{{is2}}}}" hint-placeholder-val="{{{{ false }}}}">{btn('Skip and finish', 'secondary', on='next')}</sc-if>
{btn('{{nextLabel}}', 'primary', on='next', extra='; padding: 8px 16px')}
</div>
</div>
</sc-if>
</div>
</div>'''

    methods = '''
  pickGroup(key, n, labels) {
    const st = this.state || {}; const cur = st[key] ?? (key === 'iv' ? 1 : key === 'to' ? 1 : 1);
    const g = { label: labels[cur] };
    for (let j = 0; j < n; j++) { const on = j === cur; g['o' + j] = { on: on ? 'true' : 'false', bd: on ? '#338ced' : '#262626', bg: on ? 'rgba(51,140,237,.14)' : '#121212', bg2: on ? 'rgba(51,140,237,.08)' : '#121212', fg: on ? '#EFEFEF' : '#B4B4B4', pick: () => this.setState({ [key]: j }) }; }
    return g;
  }'''
    vals = '''    const step = st.step || 0;
    for (let i = 0; i < 4; i++) {
      const done = i < step, cur = i === step;
      v['st' + i] = { bg: done ? '#338ced' : cur ? '#EFEFEF' : 'transparent', fg: done || cur ? '#0B0B0B' : '#8A8A8A', ring: done ? '#338ced' : cur ? '#EFEFEF' : '#333333', tc: cur ? '#EFEFEF' : done ? '#B4B4B4' : '#8A8A8A', fill: done ? 1 : cur ? 0.4 : 0 };
      v['is' + i] = cur;
    }
    v.iv = this.pickGroup('iv', 4, ['1 minute', '5 minutes', '15 minutes', '1 hour']);
    v.to = this.pickGroup('to', 4, ['30 minutes', '1 hour', '4 hours', '24 hours']);
    v.vis = this.pickGroup('vis', 2, ['Visible to all explorers', 'Hidden until access is granted']);
    v.ivLabel = v.iv.label; v.toLabel = 'up to ' + v.to.label; v.visLabel = v.vis.label;
    const em = st.em || [true, true, true, true];
    for (let i = 0; i < 4; i++) { v['e' + i] = Object.assign(this.sw(em[i]), { flip: () => { const a = ((this.state || {}).em || [true, true, true, true]).slice(); a[i] = !a[i]; this.setState({ em: a }); } }); }
    const tasks = st.tasks || [true, false, false];
    v.t0 = tasks[0]; v.t1 = tasks[1]; v.t2 = tasks[2];
    const n = tasks.filter(Boolean).length;
    v.taskCount = n + (n === 1 ? ' task' : ' tasks'); v.noTasks = n === 0;
    const add = (i) => () => { const a = ((this.state || {}).tasks || [true, false, false]).slice(); a[i] = true; this.setState({ tasks: a }); };
    v.addWeb = add(0); v.addFile = add(1); v.addWatch = add(2);
    v.doneLine = n ? n + (n === 1 ? ' task is' : ' tasks are') + ' ready and will start on their triggers.' : 'Add your first task from Tasks when you are ready.';
    v.next = () => this.setState({ step: Math.min(3, step + 1) });
    v.back = () => this.setState({ step: Math.max(0, step - 1) });
    v.canBack = step > 0 && step < 3; v.noBack = !v.canBack; v.showNav = step < 3;
    v.nextLabel = step === 2 ? 'Finish setup' : 'Continue';'''
    page('Setup.dc.html', 'Fumbo · First-time setup', body, js_vals=vals, js_methods=methods, preview_h=1000, extra_css=AUTH_CSS)

def build():
    signin(); signup(); change_password(); setup()
