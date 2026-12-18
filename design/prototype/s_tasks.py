# Tasks list, new task form, task detail.
import json
from lib import *
from charts import *

def seg(key, options, extra=''):
    """A segmented control: options [(value, label, icon)] driven by {{key.<value>.on}} etc."""
    out = ''
    for val, label, icon in options:
        out += f'''<button type="button" onClick="{{{{{key}_{val}.pick}}}}" aria-pressed="{{{{{key}_{val}.on}}}}" disabled="{{{{{key}_{val}.off}}}}" style="flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 9px 12px; border-radius: 2px; border: 0; font-size: 13px; background: {{{{{key}_{val}.bg}}}}; color: {{{{{key}_{val}.fg}}}}; opacity: {{{{{key}_{val}.op}}}}; transition: background .15s">{ic(icon, 15) if icon else ''}{label}</button>'''
    return f'<div role="group" style="display: flex; gap: 4px; padding: 4px; background: #121212; border: 1px solid #262626; border-radius: 4px{extra}">{out}</div>'

SEG_JS = '''
  segv(key, cur, vals, disabled) {
    const o = {};
    vals.forEach(x => { const on = x === cur; const off = !!(disabled && disabled.includes(x)); o[key + '_' + x] = { on: on ? 'true' : 'false', off, bg: on ? '#262626' : 'transparent', fg: on ? '#EFEFEF' : '#B4B4B4', op: off ? 0.35 : 1, pick: () => { if (!off) this.setState({ [key]: x }); } }; });
    return o;
  }'''

TASKS = [
    ('CBK weekly bulletin', 'globe', 'centralbank.go.ke/weekly-bulletin', 'Every Friday at 15:30', 'running', 'Running now', '#148', '6 tables'),
    ('KNBS CPI release', 'globe', 'knbs.or.ke/cpi-and-inflation', 'Monthly, on the 18th at 09:00', 'failed', '18 Jan, 09:00', '#33', '1 table'),
    ('EPRA pump prices', 'globe', 'epra.go.ke/pump-prices', 'Monthly, on the 14th at 18:00', 'approval', '14 Jan, 18:00', '#88', '1 table'),
    ('NSE daily prices', 'folder', 'watched / nse / daily_*.csv', 'When a file arrives', 'completed', 'Next file', '#411', '1 table'),
    ('Diaspora remittances', 'folder', 'watched / cbk / remittances_*.xlsx', 'When a file arrives', 'rolled', 'Next file', '#19', '1 table'),
    ('Treasury bond auctions', 'file', 'treasury_bond_auctions_2010_2026.xlsx', 'Once', 'completed', 'Done', '#3', '1 table'),
]

def tasks_list():
    rows = ''
    for name, icon, src, when, s, nxt, run, feeds in TASKS:
        nx = f'<span style="display: inline-flex; align-items: center; gap: 7px"><span class="live ring" style="width: 7px; height: 7px; border-radius: 50%; background: #338ced"></span>{nxt}</span>' if s == 'running' else nxt
        rows += f'''<tr><th scope="row"><a href="Task.dc.html" class="lnk" style="font-weight: 500">{name}</a></th>
<td><span style="display: inline-flex; align-items: center; gap: 8px; color: #B4B4B4">{ic(icon, 14, '#8A8A8A')}<span class="{'num' if icon == 'folder' else ''}" style="font-size: {'12px' if icon == 'folder' else '13px'}">{src}</span></span></td>
<td style="color: #B4B4B4">{when}</td><td style="color: #B4B4B4">{nx}</td>
<td><a href="{'RunLive.dc.html' if s == 'running' else 'RunFailed.dc.html' if s == 'failed' else 'Approvals.dc.html' if s == 'approval' else 'RunSummary.dc.html'}" style="display: inline-flex; align-items: center; gap: 8px"><span class="num" style="color: #8A8A8A; font-size: 12px">{run}</span>{status(s)}</a></td>
<td style="color: #B4B4B4; text-align: right">{feeds}</td></tr>'''
    flag = f'''<sc-if value="{{{{showFlag}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fu d1" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px 16px; display: flex; gap: 14px; align-items: center; flex-wrap: wrap">
<span style="width: 34px; height: 34px; border-radius: 4px; background: #121212; border: 1px solid #262626; display: grid; place-items: center; color: #EFEFEF; flex: none">{ic('file', 16)}</span>
<div style="flex: 1; min-width: 260px"><div style="font-weight: 500">A new file in the watched folder matches no task</div>
<div style="font-size: 13px; color: #8A8A8A"><span class="num" style="color: #B4B4B4">inbox/kra_revenue_q3_2026.pdf</span> · arrived today at 08:40 · 2.1 MB · nothing has read it yet</div></div>
<div style="display: flex; gap: 8px">{btn('Dismiss', 'ghost', on='dismiss')}<a href="TaskNew.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 7px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 6px 12px; font-size: 13px; font-weight: 500">{ic('plus', 14)}Create a task for it</a></div>
</div></sc-if>'''
    right = f'<a href="TaskNew.dc.html" class="btn-p" style="display: inline-flex; align-items: center; gap: 7px; background: #EFEFEF; color: #0B0B0B; border-radius: 2px; padding: 7px 13px; font-size: 13px; font-weight: 500">{ic("plus", 14)}New task</a>'
    body = f'''{h1('Tasks', 'What Fumbo reads, and when. Each task has one source and one trigger.', right)}
{flag}
<div class="fu d2" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="overflow-x: auto">
<table class="t" style="min-width: 1040px"><thead><tr><th scope="col" style="width: 18%">Task</th><th scope="col" style="width: 25%">Source</th><th scope="col" style="width: 18%">When it runs</th><th scope="col" style="width: 12%">Next run</th><th scope="col" style="width: 19%">Last run</th><th scope="col" style="width: 8%; text-align: right">Feeds</th></tr></thead><tbody>{rows}</tbody></table>
</div></div>
<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px">
{card(f'<div style="display: flex; gap: 10px">{ic("folder", 16, "#B4B4B4")}<div><div style="font-weight: 500">Watched folder</div><div class="num" style="font-size: 12px; color: #B4B4B4; margin: 2px 0 4px">/srv/fumbo/watched</div><div style="font-size: 12px; color: #8A8A8A">Checked every 5 minutes · last checked 15:30</div></div></div>', '14px', cls='fu d3')}
{card(f'<div style="display: flex; gap: 10px">{ic("shield", 16, "#B4B4B4")}<div><div style="font-weight: 500">Approvals wait up to 1 hour</div><div style="font-size: 12px; color: #8A8A8A; margin-top: 2px">Then the change is treated as rejected and the run carries on.</div></div></div>', '14px', cls='fu d3')}
{card(f'<div style="display: flex; gap: 10px">{ic("layers", 16, "#B4B4B4")}<div><div style="font-weight: 500">One run at a time per task</div><div style="font-size: 12px; color: #8A8A8A; margin-top: 2px">A new run waits for the last one, including while it waits for approval.</div></div></div>', '14px', cls='fu d3')}
</div>'''
    vals = '''    v.showFlag = !st.dismissed;
    v.dismiss = () => { this.setState({ dismissed: true }); this.say('Dismissed. The file stays in the watched folder; no task will read it.'); };'''
    page('Tasks.dc.html', 'Fumbo · Tasks', shell('tasks', ['Tasks'], body), js_vals=vals, preview_h=900)

# ---------------------------------------------------------------- new task
def task_new():
    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    daybtns = ''.join(f'<button type="button" onClick="{{{{d{i}.flip}}}}" aria-pressed="{{{{d{i}.on}}}}" style="width: 44px; padding: 7px 0; border-radius: 2px; font-size: 12px; border: 1px solid {{{{d{i}.bd}}}}; background: {{{{d{i}.bg}}}}; color: {{{{d{i}.fg}}}}">{d}</button>' for i, d in enumerate(days))
    examples = ['Use the mean rate when buying and selling rates are both given', 'Skip the commentary pages', 'Store rates as percentages', 'Only read tables, never charts']
    exbtns = ''.join(f'<button type="button" onClick="{{{{ex{i}}}}}" class="btn-s" style="font-size: 12px; padding: 4px 9px; border-radius: 2px; background: #171717; border: 1px solid #262626; color: #B4B4B4">+ {e}</button>' for i, e in enumerate(examples))
    section = lambda n, title, sub, inner: f'''<section style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 18px; display: flex; flex-direction: column; gap: 14px">
<div style="display: flex; gap: 12px; align-items: baseline"><span class="num" style="font-size: 12px; color: #8A8A8A">{n}</span><div><h2 style="margin: 0; font-size: 16px; font-weight: 600">{title}</h2><div style="font-size: 13px; color: #8A8A8A">{sub}</div></div></div>
{inner}</section>'''
    s1 = section('01', 'Name it', 'So people know what it reads.', f'''<div style="display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr); gap: 12px">
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Name</span><input value="{{{{nm.v}}}}" onChange="{{{{nm.set}}}}" placeholder="CBK weekly bulletin" style="{INPUT}"></label>
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Description</span><input value="{{{{ds.v}}}}" onChange="{{{{ds.set}}}}" placeholder="Exchange rates and money markets from the Central Bank's weekly bulletin" style="{INPUT}"></label>
</div>''')
    web = f'''<sc-if value="{{{{isWeb}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fade" style="display: flex; flex-direction: column; gap: 8px">
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Web address</span>
<span style="display: flex; gap: 8px"><input value="{{{{url.v}}}}" onChange="{{{{url.set}}}}" placeholder="https://www.centralbank.go.ke/weekly-bulletin" style="{INPUT}">{btn('Check', 'secondary', on='check')}</span></label>
<sc-if value="{{{{checking}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade" style="display: flex; gap: 8px; align-items: center; font-size: 13px; color: #B4B4B4"><span class="spin" style="width: 12px; height: 12px; border-radius: 50%; border: 1.5px solid #338ced; border-right-color: transparent"></span>Opening the page<span aria-hidden="true" style="display: inline-flex"><span class="b1"></span><span class="b2"></span><span class="b3"></span></span></div></sc-if>
<sc-if value="{{{{checked}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="display: flex; gap: 10px; align-items: flex-start; font-size: 13px; background: #121212; border: 1px solid #262626; border-radius: 4px; padding: 10px 12px"><span style="width: 7px; height: 7px; border-radius: 2px; background: #0aac23; margin-top: 7px; flex: none"></span><div><div>The page opens. It links to <span style="color: #EFEFEF">1 PDF</span>: “CBK Weekly Bulletin — 18 December 2026”.</div><div style="color: #8A8A8A; font-size: 12px">Each run reads the newest document linked from this page.</div></div></div></sc-if>
</div></sc-if>'''
    filez = f'''<sc-if value="{{{{isFile}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade">
<sc-if value="{{{{noUpload}}}}" hint-placeholder-val="{{{{ true }}}}"><button type="button" onClick="{{{{upload}}}}" style="width: 100%; border: 1px dashed #3a3a3a; border-radius: 4px; background: #121212; color: #EFEFEF; padding: 26px; display: flex; flex-direction: column; align-items: center; gap: 6px">{ic('upload', 20, '#B4B4B4')}<span style="font-weight: 500">Drop a file here, or choose one</span><span style="font-size: 12px; color: #8A8A8A">Any document — PDF, Excel, Word, CSV, scans. Up to 200 MB.</span></button></sc-if>
<sc-if value="{{{{hasUpload}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; display: flex; gap: 12px; align-items: center">{ic('file', 18, '#B4B4B4')}<div style="flex: 1; min-width: 0"><div style="display: flex; justify-content: space-between; gap: 8px"><span>treasury_bond_auctions_2010_2026.xlsx</span><span class="num" style="font-size: 12px; color: #8A8A8A">{{{{upLabel}}}}</span></div>
<div style="height: 3px; background: #262626; border-radius: 2px; margin-top: 8px; overflow: hidden"><span style="display: block; height: 100%; width: {{{{upPct}}}}%; background: {{{{upCol}}}}; transition: width .2s"></span></div></div></div></sc-if>
</div></sc-if>'''
    watch = f'''<sc-if value="{{{{isWatch}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="fade" style="display: flex; flex-direction: column; gap: 10px">
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">Which files</span>
<span style="display: flex; align-items: stretch"><span class="num" style="display: grid; place-items: center; padding: 0 10px; background: #1a1a1a; border: 1px solid #262626; border-right: 0; border-radius: 2px 0 0 2px; font-size: 12px; color: #8A8A8A; white-space: nowrap">/srv/fumbo/watched/</span><input class="num" value="{{{{pat.v}}}}" onChange="{{{{pat.set}}}}" placeholder="nse/daily_*.csv" style="{INPUT}; border-radius: 0 2px 2px 0"></span>
<span style="font-size: 12px; color: #8A8A8A">A folder, a file name, or a pattern. <span class="num">*</span> matches anything.</span></label>
<div style="border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="padding: 8px 12px; font-size: 12px; color: #8A8A8A; background: #121212">{{{{matchLine}}}}</div>
<sc-for list="{{{{matches}}}}" as="m" hint-placeholder-count="3"><div class="num" style="padding: 6px 12px; border-top: 1px solid #262626; font-size: 12px; display: flex; justify-content: space-between"><span>{{{{m.n}}}}</span><span style="color: #8A8A8A">{{{{m.d}}}}</span></div></sc-for></div>
<div style="font-size: 12px; color: #8A8A8A">Only files that arrive from now on start runs. Files already there are left alone.</div>
</div></sc-if>'''
    s2 = section('02', 'What should it read?', 'One source per task.', seg('src', [('web', 'A web page', 'globe'), ('file', 'A file', 'upload'), ('watch', 'Files that arrive', 'folder')]) + web + filez + watch)
    sched = f'''<sc-if value="{{{{isSched}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fade" style="display: flex; flex-direction: column; gap: 12px">
<div style="display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end">
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px; width: 160px"><span style="color: #B4B4B4; font-weight: 500">Repeat</span><select value="{{{{freq.v}}}}" onChange="{{{{freq.set}}}}" style="{INPUT}"><option>Daily</option><option>Weekly</option><option>Monthly</option></select></label>
<label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px; width: 120px"><span style="color: #B4B4B4; font-weight: 500">At</span><input type="time" value="{{{{tm.v}}}}" onChange="{{{{tm.set}}}}" style="{INPUT}; color-scheme: dark"></label>
<sc-if value="{{{{isMonthly}}}}" hint-placeholder-val="{{{{ false }}}}"><label style="display: flex; flex-direction: column; gap: 6px; font-size: 13px; width: 140px"><span style="color: #B4B4B4; font-weight: 500">Day of the month</span><input type="number" min="1" max="28" value="{{{{dom.v}}}}" onChange="{{{{dom.set}}}}" style="{INPUT}"></label></sc-if>
<span style="font-size: 13px; color: #8A8A8A; padding-bottom: 9px">Nairobi time (EAT)</span>
</div>
<sc-if value="{{{{isWeekly}}}}" hint-placeholder-val="{{{{ true }}}}"><div style="display: flex; flex-direction: column; gap: 6px; font-size: 13px"><span style="color: #B4B4B4; font-weight: 500">On</span><div style="display: flex; gap: 6px; flex-wrap: wrap">{daybtns}</div></div></sc-if>
</div></sc-if>'''
    s3 = section('03', 'When should it run?', 'Recurring runs never overlap: a new one waits for the last.', seg('trig', [('once', 'Once, right away', 'play'), ('sched', 'On a schedule', 'calendar'), ('arrive', 'When a file arrives', 'folder')]) + sched +
                 '<sc-if value="{{isArrive}}" hint-placeholder-val="{{ false }}"><div class="fade" style="font-size: 13px; color: #B4B4B4">A run starts each time a matching file appears. The folder is checked every 5 minutes.</div></sc-if>'
                 '<sc-if value="{{isOnce}}" hint-placeholder-val="{{ false }}"><div class="fade" style="font-size: 13px; color: #B4B4B4">The run starts as soon as you create the task.</div></sc-if>')
    s4 = section('04', 'Anything the agent should know?', 'Optional. Plain instructions, passed to the agent on every run.', f'''<textarea rows="4" value="{{{{ins.v}}}}" onChange="{{{{ins.set}}}}" placeholder="For example: use the mean rate when a currency has buying and selling rates." aria-label="Special instructions" style="{INPUT}; resize: vertical; line-height: 1.5"></textarea>
<div style="display: flex; gap: 6px; flex-wrap: wrap">{exbtns}</div>''')
    summary = f'''<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 18px; display: flex; flex-direction: column; gap: 14px">
<div style="display: flex; align-items: center; gap: 8px">{mark(14, '#B4B4B4')}<span style="font-size: 11px; color: #8A8A8A; letter-spacing: .08em" class="num">IN PLAIN WORDS</span></div>
<p style="margin: 0; font-size: 16px; line-height: 1.5">{{{{sumWhen}}}}, Fumbo will {{{{sumWhat}}}} and store what it finds in tables — creating or adjusting them as needed.</p>
<div style="display: flex; flex-direction: column; gap: 8px; font-size: 13px; color: #B4B4B4">
<div style="display: flex; gap: 8px">{ic('shield', 14, '#8A8A8A', style='margin-top: 3px')}<span>New tables, changed or removed columns, and edits to stored figures wait for an admin, up to 1 hour.</span></div>
<div style="display: flex; gap: 8px">{ic('eyeoff', 14, '#8A8A8A', style='margin-top: 3px')}<span>Tables it creates stay hidden from explorers until access is granted.</span></div>
<div style="display: flex; gap: 8px">{ic('calendar', 14, '#8A8A8A', style='margin-top: 3px')}<span>{{{{sumNext}}}}</span></div>
</div>
<div style="display: flex; gap: 8px; border-top: 1px solid #262626; padding-top: 14px"><a href="Tasks.dc.html" class="btn-s" style="flex: 1; display: inline-flex; justify-content: center; padding: 8px 12px; border-radius: 2px; background: #171717; border: 1px solid #262626; font-size: 13px">Cancel</a><a href="Task.dc.html" class="btn-p" style="flex: 2; display: inline-flex; justify-content: center; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 2px; background: #EFEFEF; color: #0B0B0B; font-size: 13px; font-weight: 500">Create task {ic('arrow', 14)}</a></div>
</div>'''
    body = f'''{h1('New task', 'Tell Fumbo what to read and when. It works out the structure of the data itself.')}
<div style="display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 14px; align-items: start">
<div class="fu d1" style="display: flex; flex-direction: column; gap: 12px; min-width: 0">{s1}{s2}{s3}{s4}</div>
<div class="fu d2" style="position: sticky; top: 16px">{summary}</div>
</div>'''
    ex_js = json.dumps(examples)
    vals = f'''    const src = st.src || 'web';
    let trig = st.trig || 'sched';
    if (src === 'watch') trig = 'arrive'; else if (trig === 'arrive') trig = 'sched';
    Object.assign(v, this.segv('src', src, ['web', 'file', 'watch']));
    Object.assign(v, this.segv('trig', trig, ['once', 'sched', 'arrive'], src === 'watch' ? ['once', 'sched'] : ['arrive']));
    v.isWeb = src === 'web'; v.isFile = src === 'file'; v.isWatch = src === 'watch';
    v.isOnce = trig === 'once'; v.isSched = trig === 'sched'; v.isArrive = trig === 'arrive';
    v.nm = this.fld('nm', ''); v.ds = this.fld('ds', ''); v.url = this.fld('url', ''); v.pat = this.fld('pat', 'nse/daily_*.csv');
    v.freq = this.fld('freq', 'Weekly'); v.tm = this.fld('tm', '15:30'); v.dom = this.fld('dom', '14'); v.ins = this.fld('ins', '');
    v.isWeekly = v.freq.v === 'Weekly'; v.isMonthly = v.freq.v === 'Monthly';
    const names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
    const days = st.days || [false, false, false, false, true, false, false];
    for (let i = 0; i < 7; i++) {{ const on = days[i]; v['d' + i] = {{ on: on ? 'true' : 'false', bd: on ? '#338ced' : '#262626', bg: on ? 'rgba(51,140,237,.14)' : '#121212', fg: on ? '#EFEFEF' : '#B4B4B4', flip: () => {{ const a = ((this.state || {{}}).days || [false, false, false, false, true, false, false]).slice(); a[i] = !a[i]; this.setState({{ days: a }}); }} }}; }}
    const picked = names.filter((n, i) => days[i]);
    const list = picked.length ? (picked.length === 1 ? picked[0] : picked.slice(0, -1).join(', ') + ' and ' + picked[picked.length - 1]) : 'no day yet';
    const t = v.tm.v || '15:30';
    const ord = (n) => {{ n = +n; return n + (n % 10 === 1 && n !== 11 ? 'st' : n % 10 === 2 && n !== 12 ? 'nd' : n % 10 === 3 && n !== 13 ? 'rd' : 'th'); }};
    v.sumWhen = trig === 'once' ? 'Right after you create it' : trig === 'arrive' ? 'Each time a matching file arrives' : v.freq.v === 'Daily' ? 'Every day at ' + t : v.freq.v === 'Monthly' ? 'Every month on the ' + ord(v.dom.v || 14) + ' at ' + t : 'Every ' + list + ' at ' + t;
    const u = (v.url.v || 'www.centralbank.go.ke/weekly-bulletin').replace(/^https?:\\/\\//, '');
    v.sumWhat = src === 'web' ? 'open ' + u + ', read the newest document it links to,' : src === 'file' ? 'read treasury_bond_auctions_2010_2026.xlsx' : 'read each new file matching ' + (v.pat.v || 'the pattern');
    v.sumNext = trig === 'once' ? 'Runs once. You can run it again from the task page.' : trig === 'arrive' ? 'Waiting for the next file. Nothing runs until one arrives.' : (v.freq.v === 'Weekly' && days[4] ? 'First run: Friday 25 December, ' + t + ' Nairobi time.' : 'First run: at the next matching time, Nairobi time.');
    // web check
    v.checking = st.chk === 1; v.checked = st.chk === 2;
    v.check = () => {{ this.setState({{ chk: 1 }}); clearTimeout(this._ck); this._ck = setTimeout(() => this.setState({{ chk: 2 }}), 1400); }};
    // upload
    const up = st.up;
    v.noUpload = up == null; v.hasUpload = up != null;
    v.upPct = up == null ? 0 : Math.min(100, up); v.upCol = up >= 100 ? '#0aac23' : '#338ced';
    v.upLabel = up >= 100 ? '2.3 MB · uploaded' : Math.round((up || 0) * 0.023 * 10) / 10 + ' of 2.3 MB';
    v.upload = () => {{ clearInterval(this._up); this.setState({{ up: 0 }}); this._up = setInterval(() => {{ const p = ((this.state || {{}}).up || 0) + 7; this.setState({{ up: p }}); if (p >= 100) clearInterval(this._up); }}, 90); }};
    // watched matches
    const all = [['nse/daily_2026-12-15.csv', '15 Dec'], ['nse/daily_2026-12-16.csv', '16 Dec'], ['nse/daily_2026-12-17.csv', '17 Dec'], ['cbk/remittances_nov_2026.xlsx', '2 Dec'], ['inbox/kra_revenue_q3_2026.pdf', 'today']];
    const p = (v.pat.v || '').trim();
    let rx = null; try {{ rx = new RegExp('^' + p.replace(/[.+?^${{}}()|[\\]\\\\]/g, '\\\\$&').replace(/\\*/g, '.*') + '$'); }} catch (e) {{}}
    const m = rx && p ? all.filter(a => rx.test(a[0]) || a[0].startsWith(p.replace(/\\/?$/, '/'))) : [];
    v.matches = m.map(a => ({{ n: a[0], d: a[1] }}));
    v.matchLine = p ? (m.length ? m.length + (m.length === 1 ? ' file matches' : ' files match') + ' right now' : 'No files match yet — that’s fine') : 'Type a folder or pattern';
    const EX = {ex_js};
    EX.forEach((e, i) => v['ex' + i] = () => {{ const cur = this.fld('ins', '').v; this.fld('ins', '').set(cur ? cur.replace(/\\s*$/, '') + '\\n' + e + '.' : e + '.'); }});'''
    page('TaskNew.dc.html', 'Fumbo · New task', shell('tasks', [('Tasks', 'Tasks.dc.html'), 'New task'], body), js_vals=vals, js_methods=SEG_JS,
         preview_h=1250, will_unmount=' clearTimeout(this._ck); clearInterval(this._up);')

# ---------------------------------------------------------------- task detail
def task_detail():
    runs = [11, 9, 14, 96, 71, 0, 74, 68, 80, 77, 71, 70]
    labels = ['25 Sep', '2 Oct', '9 Oct', '16 Oct', '23 Oct', '30 Oct', '6 Nov', '13 Nov', '20 Nov', '27 Nov', '4 Dec', '11 Dec']
    runs = [72, 69, 75, 81, 70, 0, 74, 68, 80, 77, 71, 70]
    c, d = bar_chart('rb', labels, runs, BLUE, H=140, xlabels=[0, 3, 6, 9, 11], unit=' rows')
    feeds = [('Exchange rates', '18,204'), ('Interbank rates', '2,611'), ('Treasury bill auctions', '1,248'), ('Domestic debt', '512'), ('NSE daily prices', '6,410'), ('Mobile money transactions', '214')]
    feed_html = ''.join(f'<a href="Table.dc.html" class="card-a" style="display: flex; justify-content: space-between; gap: 10px; padding: 9px 12px; border-top: 1px solid #262626"><span style="display: inline-flex; gap: 8px; align-items: center">{ic("table", 14, "#8A8A8A")}{n}</span><span class="num" style="color: #8A8A8A">{r}</span></a>' for n, r in feeds)
    history = [('148', 'running', 'Today, 15:30', '—', '+70 so far', 'RunLive.dc.html'), ('147', 'completed', '11 Dec, 15:30', '2m 14s', '+71 · 4 revised', 'RunSummary.dc.html'),
               ('146', 'cancelled', '4 Dec, 15:30', '12s', 'nothing stored', 'RunSummary.dc.html'), ('145', 'completed', '27 Nov, 15:30', '2m 02s', '+77', 'RunSummary.dc.html'),
               ('144', 'completed', '20 Nov, 15:30', '1m 58s', '+80 · 2 revised', 'RunSummary.dc.html')]
    hrows = ''.join(f'<tr><td class="num"><a href="{h}" class="lnk">#{r}</a></td><td>{status(s)}</td><td style="color: #B4B4B4">{w}</td><td class="num" style="color: #B4B4B4; text-align: right">{du}</td><td style="color: #B4B4B4">{ch}</td></tr>' for r, s, w, du, ch, h in history)
    del_dlg = dialog('delOpen', 'closeDel', 'Delete this task?', '<p style="margin: 0 0 8px; color: #B4B4B4">CBK weekly bulletin will stop running. Its 148 runs, their logs, and all the data it stored stay exactly as they are.</p><p style="margin: 0; color: #8A8A8A; font-size: 13px">The run in progress (#148) finishes first.</p>',
                     btn('Keep task', 'secondary', on='closeDel') + btn('Delete task', 'danger', on='doDel'))
    right = btn('Delete', 'ghost', icon='trash', on='openDel') + btn('Edit', 'secondary', icon='pencil', on='edit') + btn('Run now', 'primary', icon='play', on='runNow')
    body = f'''<div class="fu" style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-end">
<div style="min-width: 0">{eyebrow('Task · created 2 Jan 2026 by Amina Wanjiru')}
<div style="display: flex; gap: 14px; align-items: center; flex-wrap: wrap; margin-top: 6px"><h1 style="margin: 0; font-size: 28px; letter-spacing: -0.025em; font-weight: 600">CBK weekly bulletin</h1><a href="RunLive.dc.html" style="border: 1px solid #262626; border-radius: 2px; padding: 3px 10px; font-size: 13px; background: #121212">{status('running', ' <span class="num" style="color: #8A8A8A; margin-left: 4px">#148</span>')}</a></div>
<div style="font-size: 13px; color: #8A8A8A; margin-top: 4px">Exchange rates, money markets, Treasury bills and market figures from the Central Bank’s weekly bulletin.</div></div>
<div style="display: flex; gap: 8px; flex-wrap: wrap">{right}</div>
</div>
<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px">
{card(f'<div style="font-size: 12px; color: #8A8A8A; display: flex; gap: 6px; align-items: center">{ic("globe", 13)}Source · a web page</div><div class="num" style="margin: 6px 0 2px; font-size: 13px">centralbank.go.ke/weekly-bulletin</div><div style="font-size: 12px; color: #8A8A8A">Each run reads the newest bulletin linked from the page.</div>', '14px', cls='fu d1')}
{card(f'<div style="font-size: 12px; color: #8A8A8A; display: flex; gap: 6px; align-items: center">{ic("calendar", 13)}When it runs</div><div style="margin: 6px 0 2px; font-weight: 500">Every Friday at 15:30</div><div style="font-size: 12px; color: #8A8A8A">Next: Fri 25 Dec · in <span class="num" style="color: #B4B4B4">{{{{nextIn}}}}</span></div>', '14px', cls='fu d1')}
{card(f'<div style="font-size: 12px; color: #8A8A8A; display: flex; gap: 6px; align-items: center">{ic("chat", 13)}Instructions for the agent</div><div style="margin-top: 6px; font-size: 13px; color: #B4B4B4">Use the mean rate when a currency has buying and selling rates. Store Treasury bill rates as percentages. Skip the commentary pages.</div>', '14px', cls='fu d1')}
</div>
<div style="display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); gap: 12px; align-items: start">
<div style="display: flex; flex-direction: column; gap: 12px; min-width: 0">
{card(f'<div style="display: flex; justify-content: space-between; margin-bottom: 12px"><div><div style="font-weight: 500">Rows added per run</div><div style="font-size: 12px; color: #8A8A8A">Last 12 runs · the gap is #146, cancelled</div></div></div>{c}', '16px', cls='fu d2')}
<div class="fu d3" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="padding: 12px 14px; display: flex; justify-content: space-between"><span style="font-weight: 500">Runs</span><a href="Runs.dc.html" class="lnk" style="font-size: 12px; color: #B4B4B4">All 148 runs</a></div>
<table class="t"><thead><tr><th scope="col" style="width: 12%">Run</th><th scope="col" style="width: 24%">Status</th><th scope="col" style="width: 22%">Started</th><th scope="col" style="width: 14%; text-align: right">Took</th><th scope="col" style="width: 28%">Rows</th></tr></thead><tbody>{hrows}</tbody></table></div>
</div>
<div class="fu d3" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="padding: 12px 14px"><div style="font-weight: 500">Tables it fills</div><div style="font-size: 12px; color: #8A8A8A">The agent decides where each figure belongs</div></div>{feed_html}</div>
</div>
{del_dlg}'''
    vals = '''    const s = 6 * 86400 + 23 * 3600 + 59 * 60 - (st.el || 0);
    v.nextIn = Math.floor(s / 86400) + 'd ' + Math.floor(s / 3600) % 24 + 'h ' + String(Math.floor(s / 60) % 60).padStart(2, '0') + 'm';
    v.rb = this.chart('rb');
    v.runNow = () => this.say('Run #149 queued. It starts when #148 finishes.');
    v.edit = () => this.say('Editing opens the same form as New task, filled in.');
    v.delOpen = !!st.delOpen; v.openDel = () => this.setState({ delOpen: true }); v.closeDel = () => this.setState({ delOpen: false });
    v.doDel = () => { this.setState({ delOpen: false }); this.say('Task deleted. Its runs and data are kept.'); };'''
    page('Task.dc.html', 'Fumbo · CBK weekly bulletin task', shell('tasks', [('Tasks', 'Tasks.dc.html'), 'CBK weekly bulletin'], body),
         js_vals=vals, js_methods=CHART_JS + chart_data_js({'rb': d}), preview_h=1000,
         did_mount="\n    if (this.motion()) this._tick = setInterval(() => this.setState({ el: ((this.state || {}).el || 0) + 60 }), 60000);", will_unmount=' clearInterval(this._tick);')

def build():
    tasks_list(); task_new(); task_detail()
