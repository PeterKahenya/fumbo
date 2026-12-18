# Runs list, a completed run's summary (with rollback), and a failed run.
import json
from lib import *

RUNS = [
    # id, task, status, started, dur, changes, trigger, href
    ('148', 'CBK weekly bulletin', 'running', 'Today, 15:30', 'live', '+70 rows so far · 2 changes held', 'Schedule', 'RunLive.dc.html'),
    ('149', 'CBK weekly bulletin', 'queued', 'Today, 15:34', '—', 'Starts when #148 finishes', 'Run now · Amina', 'Task.dc.html'),
    ('88', 'EPRA pump prices', 'approval', 'Today, 11:00', '2m 03s', '+96 rows · 1 change waiting', 'Schedule', 'Approvals.dc.html'),
    ('33', 'KNBS CPI release', 'failed', 'Today, 09:11', '41s', '+12 rows before it stopped', 'Schedule', 'RunFailed.dc.html'),
    ('411', 'NSE daily prices', 'completed', 'Yesterday, 18:04', '52s', '+62 rows · 3 already stored', 'File arrived', 'RunSummary.dc.html'),
    ('19', 'Diaspora remittances', 'rolled', 'Yesterday, 10:02', '1m 03s', 'Rolled back · 24 rows removed', 'File arrived', 'RunSummary.dc.html'),
    ('3', 'Treasury bond auctions', 'completed', '16 Dec, 09:40', '6m 40s', '+386 rows · 1 change timed out', 'One-off', 'RunSummary.dc.html'),
    ('410', 'NSE daily prices', 'completed', '16 Dec, 18:03', '49s', '+62 rows', 'File arrived', 'RunSummary.dc.html'),
    ('87', 'EPRA pump prices', 'completed', '14 Dec, 18:10', '1m 12s', '+96 rows', 'Schedule', 'RunSummary.dc.html'),
    ('147', 'CBK weekly bulletin', 'completed', '11 Dec, 15:30', '2m 14s', '+71 rows · 4 revised · 1 column added', 'Schedule', 'RunSummary.dc.html'),
    ('146', 'CBK weekly bulletin', 'cancelled', '4 Dec, 15:30', '12s', 'Cancelled before anything was stored', 'Schedule', 'RunSummary.dc.html'),
    ('32', 'KNBS CPI release', 'completed', '30 Nov, 11:00', '1m 20s', '+12 rows', 'Schedule', 'RunSummary.dc.html'),
    ('18', 'Diaspora remittances', 'completed', '17 Nov, 10:01', '58s', '+24 rows · 2 revised', 'File arrived', 'RunSummary.dc.html'),
]
FILTERS = [('all', 'All'), ('running', 'Running'), ('approval', 'Waiting for approval'), ('queued', 'Waiting to start'),
           ('completed', 'Completed'), ('failed', 'Failed'), ('rolled', 'Rolled back'), ('cancelled', 'Cancelled')]

def status_cell():
    out = ''
    for k in ['running', 'queued', 'approval', 'completed', 'failed', 'rolled', 'cancelled']:
        out += f'<sc-if value="{{{{r.s_{k}}}}}" hint-placeholder-val="{{{{ false }}}}">{status(k)}</sc-if>'
    return out

def runs_list():
    chips = ''
    for k, label in FILTERS:
        chips += f'''<button type="button" onClick="{{{{f_{k}.pick}}}}" aria-pressed="{{{{f_{k}.on}}}}" style="display: inline-flex; align-items: center; gap: 7px; padding: 5px 10px; border-radius: 2px; font-size: 13px; border: 1px solid {{{{f_{k}.bd}}}}; background: {{{{f_{k}.bg}}}}; color: {{{{f_{k}.fg}}}}">{label}<span class="num" style="font-size: 11px; color: #8A8A8A">{{{{f_{k}.n}}}}</span></button>'''
    body = f'''{h1('Runs', 'Every run of every task, newest first. Runs of the same task never overlap — a new one waits for the last to finish.')}
<div class="fu d1" style="display: flex; gap: 6px; flex-wrap: wrap">{chips}</div>
<div class="fu d2" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden">
<div style="overflow-x: auto">
<table class="t" style="min-width: 980px">
<thead><tr><th scope="col" style="width: 7%">Run</th><th scope="col" style="width: 21%">Task</th><th scope="col" style="width: 19%">Status</th><th scope="col" style="width: 13%">Started</th><th scope="col" style="width: 8%; text-align: right">Took</th><th scope="col" style="width: 21%">What changed</th><th scope="col" style="width: 11%">Trigger</th></tr></thead>
<tbody>
<sc-for list="{{{{rows}}}}" as="r" hint-placeholder-count="10">
<tr>
<td class="num" style="color: #B4B4B4">#{{{{r.id}}}}</td>
<th scope="row"><a href="{{{{r.href}}}}" class="lnk" style="font-weight: 500">{{{{r.task}}}}</a></th>
<td><div style="display: flex; flex-direction: column; gap: 5px">{status_cell()}
<sc-if value="{{{{r.s_running}}}}" hint-placeholder-val="{{{{ false }}}}"><span style="display: block; width: 150px; height: 2px; background: #262626; position: relative; overflow: hidden; border-radius: 1px"><span class="sweep"></span></span></sc-if></div></td>
<td style="color: #B4B4B4">{{{{r.started}}}}</td>
<td class="num" style="text-align: right; color: #B4B4B4">{{{{r.dur}}}}</td>
<td style="color: #B4B4B4; white-space: normal">{{{{r.changes}}}}</td>
<td style="color: #8A8A8A">{{{{r.trigger}}}}</td>
</tr>
</sc-for>
</tbody>
</table>
</div>
<sc-if value="{{{{empty}}}}" hint-placeholder-val="{{{{ false }}}}"><div style="padding: 28px; text-align: center; color: #8A8A8A">No runs with this status.</div></sc-if>
</div>
<div style="font-size: 12px; color: #8A8A8A">Logs and summaries of every run are kept for review and audit.</div>'''
    data = json.dumps([dict(id=a, task=b, s=c, started=d, dur=e, changes=f, trigger=g, href=h) for a, b, c, d, e, f, g, h in RUNS], ensure_ascii=False)
    keys = json.dumps([k for k, _ in FILTERS])
    vals = f'''    const R = {data};
    const cur = st.filter || 'all';
    {keys}.forEach(k => {{
      const on = k === cur;
      v['f_' + k] = {{ on: on ? 'true' : 'false', bd: on ? '#EFEFEF' : '#262626', bg: on ? '#EFEFEF' : '#171717', fg: on ? '#0B0B0B' : '#B4B4B4', n: k === 'all' ? R.length : R.filter(r => r.s === k).length, pick: () => this.setState({{ filter: k }}) }};
    }});
    const el = (st.el ?? 41);
    v.rows = R.filter(r => cur === 'all' || r.s === cur).map(r => {{
      const o = Object.assign({{}}, r);
      ['running', 'queued', 'approval', 'completed', 'failed', 'rolled', 'cancelled'].forEach(k => o['s_' + k] = r.s === k);
      if (r.dur === 'live') o.dur = Math.floor(el / 60) + 'm ' + String(el % 60).padStart(2, '0') + 's';
      return o;
    }});
    v.empty = v.rows.length === 0;'''
    mount = '''
    if (this.motion()) this._tick = setInterval(() => this.setState({ el: ((this.state || {}).el ?? 41) + 1 }), 1000);'''
    page('Runs.dc.html', 'Fumbo · Runs', shell('runs', ['Runs'], body), js_vals=vals, preview_h=1000, did_mount=mount, will_unmount=' clearInterval(this._tick);')

# ---------------------------------------------------------------- completed run summary
LOG147 = [
    ('15:30:00', 'info', 'Run started by the schedule — Fridays at 15:30'),
    ('15:30:03', 'found', 'Found the newest bulletin: 11 December 2026 (PDF, 12 pages)'),
    ('15:30:19', 'store', 'Added 62 rows to Exchange rates'),
    ('15:30:20', 'skip', '6 values are already stored — skipped them'),
    ('15:30:21', 'warn', '4 values for 4 December differ from what is stored. Asked for approval'),
    ('15:30:44', 'store', 'Added a column, Volume traded (KES billions), to Interbank rates'),
    ('15:30:46', 'store', 'Added 5 rows to Interbank rates'),
    ('15:31:02', 'store', 'Added 3 rows to Treasury bill auctions'),
    ('15:31:20', 'warn', 'The Notes column of Domestic debt is empty in this bulletin. Asked to remove it'),
    ('15:31:24', 'store', 'Added 1 row to Domestic debt'),
    ('15:41:10', 'approval', 'Brian Otieno approved: correct 4 exchange rates for 4 December'),
    ('15:41:12', 'store', 'Updated 4 rows in Exchange rates'),
    ('15:42:05', 'reject', 'Brian Otieno rejected: remove the Notes column. “Keep it — we use it for footnotes.”'),
    ('15:42:14', 'done', 'Run completed in 2m 14s of work, 12 minutes including approvals'),
]
LOG_MARK = {
    'info': '<span style="width: 6px; height: 6px; border-radius: 50%; background: #8A8A8A"></span>',
    'found': '<span style="width: 6px; height: 6px; border-radius: 50%; background: #EFEFEF"></span>',
    'store': '<span class="num" style="font-size: 12px; line-height: 1; color: #0aac23; font-weight: 600">+</span>',
    'skip': '<span style="width: 7px; height: 1.5px; background: #8A8A8A"></span>',
    'warn': '<span class="num" style="font-size: 12px; line-height: 1; color: #fbb315; font-weight: 600">±</span>',
    'approval': '<span style="width: 6px; height: 6px; border-radius: 1px; background: #0aac23"></span>',
    'reject': '<span style="width: 6px; height: 6px; border-radius: 1px; box-shadow: inset 0 0 0 1.5px #B4B4B4"></span>',
    'done': '<span style="width: 6px; height: 6px; border-radius: 1px; background: #0aac23"></span>',
    'fail': '<span style="width: 7px; height: 7px; border-radius: 1px; background: #dc3c3d"></span>',
    'roll': '<span class="num" style="font-size: 12px; line-height: 1; color: #B4B4B4">↺</span>',
}

def log_block(lines, extra=''):
    out = ''
    for t, k, text in lines:
        bg = 'rgba(220,60,61,.08)' if k == 'fail' else ('rgba(251,179,21,.06)' if k == 'warn' else 'transparent')
        out += f'<div style="display: grid; grid-template-columns: 62px 14px minmax(0, 1fr); gap: 8px; padding: 4px 14px; align-items: baseline; background: {bg}"><span class="num" style="font-size: 11px; color: #8A8A8A">{t}</span><span style="display: grid; place-items: center; height: 14px">{LOG_MARK[k]}</span><span style="font-size: 13px">{text}</span></div>'
    return f'<div style="padding: 8px 0">{out}{extra}</div>'

def stat_tile(label, value, sub, cls=''):
    return f'<div class="{cls}" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; min-width: 0"><div style="font-size: 12px; color: #8A8A8A">{label}</div><div class="num" style="font-size: 24px; font-weight: 500">{value}</div><div style="font-size: 11px; color: #8A8A8A">{sub}</div></div>'

def run_summary():
    tiles = ''.join([
        stat_tile('Rows added', '71', 'across 4 tables', 'fu d1'), stat_tile('Rows updated', '4', 'revised figures, approved', 'fu d1'),
        stat_tile('Rows deleted', '0', 'none', 'fu d2'), stat_tile('Already stored', '6', 'skipped, not stored twice', 'fu d2'),
        stat_tile('Tables created', '0', 'none', 'fu d3'), stat_tile('Columns added', '1', 'Volume traded', 'fu d3')])
    tbl = '''<table class="t" style="min-width: 640px"><thead><tr><th scope="col" style="width: 26%">Table</th><th scope="col" style="width: 10%; text-align: right">Added</th><th scope="col" style="width: 10%; text-align: right">Updated</th><th scope="col" style="width: 10%; text-align: right">Deleted</th><th scope="col" style="width: 44%">Structure</th></tr></thead><tbody>
<tr><th scope="row"><a href="Table.dc.html" class="lnk" style="font-weight: 500">Exchange rates</a></th><td class="num" style="text-align: right">62</td><td class="num" style="text-align: right">4</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td style="color: #8A8A8A">No change</td></tr>
<tr><th scope="row"><a href="Table.dc.html" class="lnk" style="font-weight: 500">Interbank rates</a></th><td class="num" style="text-align: right">5</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td>Added column <span style="color: #EFEFEF">Volume traded (KES billions)</span></td></tr>
<tr><th scope="row"><a href="Table.dc.html" class="lnk" style="font-weight: 500">Treasury bill auctions</a></th><td class="num" style="text-align: right">3</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td style="color: #8A8A8A">No change</td></tr>
<tr><th scope="row"><a href="Table.dc.html" class="lnk" style="font-weight: 500">Domestic debt</a></th><td class="num" style="text-align: right">1</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td class="num" style="text-align: right; color: #8A8A8A">0</td><td style="color: #8A8A8A">Removing <span style="color: #B4B4B4">Notes</span> was rejected</td></tr>
</tbody></table>'''
    decisions = f'''<div style="display: flex; gap: 12px; padding: 12px 14px; border-top: 1px solid #262626"><span style="width: 8px; height: 8px; border-radius: 2px; background: #0aac23; margin-top: 7px; flex: none"></span><div style="flex: 1; min-width: 0"><div>Correct 4 exchange rates for 4 December</div><div style="font-size: 12px; color: #8A8A8A">Revised figures · Exchange rates</div></div><div style="text-align: right; font-size: 12px"><div>Approved</div><div style="color: #8A8A8A">Brian Otieno · 15:41</div></div></div>
<div style="display: flex; gap: 12px; padding: 12px 14px; border-top: 1px solid #262626"><span style="width: 8px; height: 8px; border-radius: 2px; box-shadow: inset 0 0 0 1.5px #B4B4B4; margin-top: 7px; flex: none"></span><div style="flex: 1; min-width: 0"><div>Remove the Notes column from Domestic debt</div><div style="font-size: 12px; color: #8A8A8A">Remove a column · 38 notes would have been archived</div><div style="font-size: 13px; color: #B4B4B4; margin-top: 6px; padding: 6px 10px; background: #121212; border-radius: 2px">“Keep it — we use it for footnotes.”</div></div><div style="text-align: right; font-size: 12px"><div>Rejected</div><div style="color: #8A8A8A">Brian Otieno · 15:42</div></div></div>'''
    roll_body = f'''<p style="margin: 0 0 14px; color: #B4B4B4">Rolling back puts the data back the way it was before run #147. This is recorded in the run's log.</p>
<div style="display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px">
<div style="display: flex; gap: 10px"><span class="num" style="color: #eb6263; width: 14px; flex: none">−</span><div><div>Remove the <span class="num">71</span> rows it added</div><div style="font-size: 12px; color: #8A8A8A">62 exchange rates, 5 interbank rates, 3 Treasury bill results, 1 domestic debt figure</div></div></div>
<div style="display: flex; gap: 10px"><span class="num" style="color: #338ced; width: 14px; flex: none">↺</span><div><div>Put back the <span class="num">4</span> exchange rates it corrected</div><div style="font-size: 12px; color: #8A8A8A">US dollar, sterling, euro and yen for 4 December return to their earlier values</div></div></div>
</div>
<div style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px; display: flex; gap: 10px; margin-bottom: 14px"><span style="color: #fbb315; flex: none">{ic('lock', 15)}</span><div style="font-size: 13px"><div style="font-weight: 500">1 change stays, because a later run depends on it</div><div style="color: #B4B4B4; margin-top: 2px">The column <span style="color: #EFEFEF">Volume traded</span> in Interbank rates holds 5 values stored by <a href="RunLive.dc.html" class="lnk" style="color: #EFEFEF">run #148</a> on 18 Dec. Roll back #148 first if you want this column gone too.</div></div></div>
<label style="display: flex; gap: 10px; align-items: flex-start; font-size: 13px; color: #B4B4B4; cursor: pointer"><input type="checkbox" checked="{{{{ok.v}}}}" onChange="{{{{ok.set}}}}" style="margin-top: 3px; accent-color: #dc3c3d">I understand this changes stored data that explorers may already be using.</label>'''
    roll_dlg = dialog('rollOpen', 'closeRoll', 'Roll back run #147?', roll_body,
                      btn('Keep the data', 'secondary', on='closeRoll') + btn('Roll back run', 'danger', on='doRoll', icon='undo', disabled='notOk', extra='; opacity: {{okOp}}'), width=560)
    rolled_banner = f'''<sc-if value="{{{{rolled}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap">
<span class="num" style="font-size: 18px; color: #B4B4B4">↺</span><div style="flex: 1; min-width: 240px"><div style="font-weight: 500">Rolled back by Amina Wanjiru, just now</div><div style="font-size: 13px; color: #8A8A8A">71 rows removed · 4 values restored · the Volume traded column was kept because run #148 depends on it</div></div>{btn('Re-run with the same source', 'secondary', icon='rerun', on='rerun')}</div></sc-if>'''
    body = f'''<div class="fu" style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-start">
<div style="min-width: 0">{eyebrow('Run <span style="color: #EFEFEF">#147</span> · Scheduled · Fri 11 Dec 2026, 15:30 EAT')}
<div style="display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-top: 6px"><h1 style="margin: 0; font-size: 30px; letter-spacing: -0.025em; font-weight: 600; line-height: 1.15">CBK weekly bulletin</h1>
<span style="border: 1px solid #262626; border-radius: 2px; padding: 3px 10px; font-size: 13px; background: #121212"><sc-if value="{{{{notRolled}}}}" hint-placeholder-val="{{{{ true }}}}">{status('completed')}</sc-if><sc-if value="{{{{rolled}}}}" hint-placeholder-val="{{{{ false }}}}">{status('rolled')}</sc-if></span></div>
<div style="display: flex; gap: 18px; flex-wrap: wrap; margin-top: 10px; font-size: 13px; color: #8A8A8A"><span style="display: inline-flex; gap: 6px; align-items: center">{ic('clock', 14)}2m 14s of work · paused 10m for approvals</span><span style="display: inline-flex; gap: 6px; align-items: center">{ic('doc', 14)}CBK Weekly Bulletin — 11 December 2026.pdf</span></div></div>
<div style="display: flex; gap: 8px; flex-wrap: wrap"><a href="Task.dc.html" class="btn-s" style="display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; font-size: 13px; border-radius: 2px; background: #171717; border: 1px solid #262626">{ic('tasks', 14)}Open task</a>{btn('Re-run', 'secondary', icon='rerun', on='rerun')}<sc-if value="{{{{notRolled}}}}" hint-placeholder-val="{{{{ true }}}}">{btn('Roll back run', 'secondary', icon='undo', on='openRoll', extra='; color: #f18a59; border-color: #4a2a1c')}</sc-if></div>
</div>
{rolled_banner}
<div style="display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px">{tiles}</div>
<div style="display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr); gap: 12px; align-items: start">
<div style="display: flex; flex-direction: column; gap: 12px; min-width: 0">
<div class="fu d3" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="padding: 12px 14px; font-weight: 500">What changed, table by table</div><div style="overflow-x: auto">{tbl}</div></div>
<div class="fu d4" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden"><div style="padding: 12px 14px; display: flex; justify-content: space-between"><span style="font-weight: 500">Decisions in this run</span><span style="font-size: 12px; color: #8A8A8A">1 approved · 1 rejected · 0 timed out</span></div>{decisions}</div>
</div>
<div class="fu d4" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; min-width: 0"><div style="padding: 12px 14px; border-bottom: 1px solid #262626; display: flex; justify-content: space-between; align-items: center"><span style="font-weight: 500">Log</span>{btn('Download', 'ghost', icon='download', size='s')}</div>{log_block(LOG147, '<sc-if value="{{rolled}}" hint-placeholder-val="{{ false }}"><div class="logline" style="display: grid; grid-template-columns: 62px 14px minmax(0, 1fr); gap: 8px; padding: 4px 14px; align-items: baseline"><span class="num" style="font-size: 11px; color: #8A8A8A">now</span><span style="display: grid; place-items: center; height: 14px">' + LOG_MARK['roll'] + '</span><span style="font-size: 13px">Rolled back by Amina Wanjiru. 71 rows removed, 4 values restored, 1 column kept</span></div></sc-if>')}</div>
</div>
{roll_dlg}'''
    vals = '''    v.rolled = !!st.rolled; v.notRolled = !st.rolled;
    v.ok = this.fld('ok', false);
    v.notOk = !v.ok.v; v.okOp = v.ok.v ? 1 : 0.45;
    v.rollOpen = !!st.rollOpen;
    v.openRoll = () => this.setState({ rollOpen: true });
    v.closeRoll = () => this.setState({ rollOpen: false });
    v.doRoll = () => { if (!this.fld('ok', false).v) return; this.setState({ rollOpen: false, rolled: true }); this.say('Run #147 rolled back. 71 rows removed, 4 values restored.'); };
    v.rerun = () => this.say('Run #150 is waiting to start. It begins when #148 finishes.');'''
    page('RunSummary.dc.html', 'Fumbo · Run #147 summary', shell('runs', [('Runs', 'Runs.dc.html'), 'CBK weekly bulletin', '#147'], body),
         js_vals=vals, preview_h=1150, extra_css='.logline{animation:fu .4s ease-out backwards}')

# ---------------------------------------------------------------- failed run
LOG33 = [
    ('09:11:02', 'info', 'Run started by the schedule — monthly, on the 18th at 09:00'),
    ('09:11:04', 'found', 'Found the release: “CPI and Inflation Rates for November 2026” (PDF, 9 pages)'),
    ('09:11:09', 'found', 'Pages 3–4 hold the index by division. Page 7 holds the inflation rates'),
    ('09:11:21', 'store', 'Added 12 rows to Consumer price index — the index by division for November'),
    ('09:11:28', 'info', 'Reading page 7 — inflation rates, month on month and year on year'),
    ('09:11:36', 'warn', 'Page 7 is a scanned picture rather than text. Trying to read it as an image'),
    ('09:11:43', 'fail', 'Could not read the figures on page 7 with confidence. Stopped rather than store guesses'),
]

def run_failed():
    def opt(key, icon, title, sub):
        return f'''<button type="button" onClick="{{{{{key}}}}}" class="card-a" style="text-align: left; background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 14px; color: #EFEFEF; display: flex; flex-direction: column; gap: 6px; min-width: 0">{ic(icon, 17)}<span style="font-weight: 500">{title}</span><span style="font-size: 12px; color: #8A8A8A">{sub}</span></button>'''
    choose = f'''<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px">
{opt('askRerun', 'rerun', 'Re-run', 'Keep the 12 rows and try the whole release again. Rows already stored are skipped.')}
{opt('askRoll', 'undo', 'Roll back', 'Remove the 12 rows this run added. Nothing else changed.')}
{opt('askBoth', 'layers', 'Roll back and re-run', 'Start clean: remove the 12 rows, then run the task again.')}
</div>'''
    confirm = dialog('cOpen', 'cClose', '{{cTitle}}', '<p style="margin: 0; color: #B4B4B4">{{cBody}}</p>', btn('Not now', 'secondary', on='cClose') + btn('{{cGo}}', 'primary', on='cDo'))
    plan = [('Get the release', 'done', 'November 2026 · PDF · 9 pages'), ('Index by division', 'done', '+12 rows'), ('Inflation rates', 'fail', 'Stopped on page 7'), ('Ask for approval', 'todo', 'not reached'), ('Write the run summary', 'todo', 'written on failure')]
    plan_html = ''
    for i, (n, s, sub) in enumerate(plan):
        mk = {'done': f'<span style="width: 17px; height: 17px; border-radius: 50%; background: #338ced; color: #0B0B0B; display: grid; place-items: center">{ic("check", 11, sw=3)}</span>',
              'fail': f'<span style="width: 17px; height: 17px; border-radius: 50%; background: #dc3c3d; color: #FFFFFF; display: grid; place-items: center">{ic("x", 11, sw=3)}</span>',
              'todo': '<span style="width: 15px; height: 15px; border-radius: 50%; box-shadow: inset 0 0 0 1.5px #3a3a3a"></span>'}[s]
        line = '' if i == len(plan) - 1 else f'<span aria-hidden="true" style="position: absolute; left: 8px; top: 20px; bottom: 0; width: 1px; background: {"#338ced" if s == "done" else "#262626"}"></span>'
        plan_html += f'<li style="display: flex; gap: 12px; position: relative; padding-bottom: {0 if i == len(plan) - 1 else 14}px">{line}<span style="width: 17px; flex: none; display: grid; place-items: center; margin-top: 1px">{mk}</span><span><span style="display: block; font-size: 13px; color: {"#8A8A8A" if s == "todo" else "#EFEFEF"}">{n}</span><span style="display: block; font-size: 12px; color: {"#f18a59" if s == "fail" else "#8A8A8A"}">{sub}</span></span></li>'
    body = f'''<div class="fu" style="display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-start">
<div style="min-width: 0">{eyebrow('Run <span style="color: #EFEFEF">#33</span> · Scheduled · Fri 18 Dec 2026, 09:11 EAT')}
<div style="display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-top: 6px"><h1 style="margin: 0; font-size: 30px; letter-spacing: -0.025em; font-weight: 600; line-height: 1.15">KNBS CPI release</h1>
<span style="border: 1px solid #262626; border-radius: 2px; padding: 3px 10px; font-size: 13px; background: #121212"><sc-if value="{{{{isFailed}}}}" hint-placeholder-val="{{{{ true }}}}">{status('failed')}</sc-if><sc-if value="{{{{isRolled}}}}" hint-placeholder-val="{{{{ false }}}}">{status('rolled')}</sc-if></span></div>
<div style="display: flex; gap: 18px; flex-wrap: wrap; margin-top: 10px; font-size: 13px; color: #8A8A8A"><span style="display: inline-flex; gap: 6px; align-items: center">{ic('clock', 14)}Stopped after 41s</span><span style="display: inline-flex; gap: 6px; align-items: center">{ic('doc', 14)}CPI and Inflation Rates — November 2026.pdf</span><span style="display: inline-flex; gap: 6px; align-items: center">{ic('mail', 14)}Admins were emailed at 09:12</span></div></div>
<a href="Task.dc.html" class="btn-s" style="display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; font-size: 13px; border-radius: 2px; background: #171717; border: 1px solid #262626">{ic('tasks', 14)}Open task</a>
</div>
<div class="fu d1" style="background: #171717; border: 1px solid #4a1f1f; border-radius: 4px; padding: 16px 18px; display: flex; gap: 14px">
<span style="width: 34px; height: 34px; border-radius: 50%; background: rgba(220,60,61,.14); display: grid; place-items: center; flex: none; color: #eb6263">{ic('alert', 17)}</span>
<div style="min-width: 0"><div style="font-weight: 600; font-size: 16px">Page 7 couldn't be read reliably</div>
<p style="margin: 4px 0 0; color: #B4B4B4; max-width: 760px">Page 7 of the November release is a scanned picture of a table, not text. Fumbo tried to read it as an image but wasn't confident in the numbers, so it stopped instead of storing guesses. Everything before page 7 was stored correctly.</p>
<p style="margin: 8px 0 0; color: #8A8A8A; font-size: 13px">Tip: if KNBS publishes the same figures in the Excel annex, add “use the Excel annex for inflation rates” to the task's instructions.</p></div>
</div>
<sc-if value="{{{{isFailed}}}}" hint-placeholder-val="{{{{ true }}}}"><div class="fu d2"><div style="font-weight: 500; margin-bottom: 8px">What would you like to do?</div>{choose}</div></sc-if>
<sc-if value="{{{{isQueued}}}}" hint-placeholder-val="{{{{ false }}}}"><div class="pop" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 12px 14px; display: flex; gap: 12px; align-items: center; flex-wrap: wrap">{status('queued')}<span style="flex: 1; color: #B4B4B4; font-size: 13px">{{{{queuedLine}}}}</span><a href="Runs.dc.html" class="lnk" style="font-size: 13px">See all runs</a></div></sc-if>
<div style="display: grid; grid-template-columns: 290px minmax(0, 1fr) minmax(0, 0.9fr); gap: 12px; align-items: start">
<div class="fu d2" style="background: #171717; border: 1px solid #262626; border-radius: 4px; padding: 16px"><div style="font-weight: 500; margin-bottom: 14px">Plan</div><ol style="list-style: none; margin: 0; padding: 0">{plan_html}</ol></div>
<div class="fu d3" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; min-width: 0"><div style="padding: 12px 14px; border-bottom: 1px solid #262626; font-weight: 500">Log</div>{log_block(LOG33)}</div>
<div class="fu d4" style="background: #171717; border: 1px solid #262626; border-radius: 4px; overflow: hidden; min-width: 0">
<div style="padding: 12px 14px; font-weight: 500">Changes made before it stopped</div>
<div style="padding: 0 14px 14px; display: flex; flex-direction: column; gap: 10px">
<div style="display: flex; gap: 10px; align-items: baseline"><span class="num" style="color: #0aac23; font-weight: 600">+</span><div><div><span class="num">12</span> rows added to <a href="Table.dc.html" class="lnk" style="color: #EFEFEF">Consumer price index</a></div><div style="font-size: 12px; color: #8A8A8A">Index by division for November 2026, from pages 3–4</div></div></div>
<div style="display: flex; gap: 10px; align-items: baseline"><span class="num" style="color: #8A8A8A">0</span><div style="color: #8A8A8A">No tables, columns or existing rows were changed</div></div>
</div>
<table class="t d"><thead><tr><th scope="col" style="width: 58%">Division</th><th scope="col" style="width: 42%; text-align: right">Index, Nov 2026</th></tr></thead><tbody>
<tr><th scope="row">Food and non-alcoholic beverages</th><td class="num" style="text-align: right">148.21</td></tr>
<tr><th scope="row">Housing, water, electricity, gas</th><td class="num" style="text-align: right">121.07</td></tr>
<tr><th scope="row">Transport</th><td class="num" style="text-align: right">139.84</td></tr>
<tr><th scope="row">Health</th><td class="num" style="text-align: right">118.52</td></tr>
<tr><th scope="row" style="color: #8A8A8A">8 more divisions</th><td style="text-align: right"><a href="Table.dc.html" class="lnk" style="font-size: 12px; color: #B4B4B4">View in table</a></td></tr>
</tbody></table>
</div>
</div>
{confirm}'''
    vals = '''    const mode = st.mode || 'failed';
    v.isFailed = mode === 'failed'; v.isRolled = mode === 'rolled' || mode === 'both'; v.isQueued = mode === 'rerun' || mode === 'both';
    v.queuedLine = mode === 'both' ? 'Rolled back — 12 rows removed. Run #34 is waiting to start.' : 'Run #34 is waiting to start. The 12 rows stay; it will skip them.';
    const C = {
      rerun: ['Re-run KNBS CPI release?', 'Fumbo starts run #34 with the same release. The 12 rows already stored are recognised and skipped, so nothing is stored twice.', 'Re-run'],
      roll: ['Roll back run #33?', 'The 12 rows this run added to Consumer price index are removed. No other data changed, so nothing else is affected. This is recorded in the run log.', 'Roll back'],
      both: ['Roll back and re-run?', 'First the 12 rows from run #33 are removed. Then run #34 starts with the same release and reads everything again from page 1.', 'Roll back and re-run']
    };
    const c = C[st.ask] || C.rerun;
    v.cOpen = !!st.ask; v.cTitle = c[0]; v.cBody = c[1]; v.cGo = c[2];
    v.askRerun = () => this.setState({ ask: 'rerun' }); v.askRoll = () => this.setState({ ask: 'roll' }); v.askBoth = () => this.setState({ ask: 'both' });
    v.cClose = () => this.setState({ ask: null });
    v.cDo = () => { const a = (this.state || {}).ask; this.setState({ ask: null, mode: a === 'roll' ? 'rolled' : a }); this.say(a === 'roll' ? 'Run #33 rolled back. 12 rows removed.' : a === 'both' ? 'Rolled back. Run #34 is waiting to start.' : 'Run #34 is waiting to start.'); };'''
    page('RunFailed.dc.html', 'Fumbo · Run #33 failed', shell('runs', [('Runs', 'Runs.dc.html'), 'KNBS CPI release', '#33'], body),
         js_vals=vals, preview_h=1000)

def build():
    runs_list(); run_summary(); run_failed()
