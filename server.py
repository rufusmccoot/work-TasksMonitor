"""Local read-only view of Windows Task Scheduler's exact \\Mine\\ folder."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
NS = {'t': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
PS = str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe')

# Explicit evidence sources identified by inspecting the registered launchers and scripts.
# Never scan unrelated folders, credentials, browser profiles, or license key files.
PROFILES = {
    '_AssociatedBank Import From Q': dict(title='Associated Bank import', category='Import', summary='Moves incoming spreadsheets from the network share and imports them through the Tracker PRO API.', scripts=[r'C:\Users\rc04729\Desktop\Client Data\Associated Bank\API_Import\files\x_start_Import_From_G.bat', r'C:\Users\rc04729\Desktop\Client Data\Associated Bank\API_Import\files\x_run_TrackerPRO_Import.ps1'], logs=[r'C:\Users\rc04729\Desktop\Client Data\Associated Bank\API_Import\files\process_log.txt'], notes=['Requires the corporate network and a Q: drive mapping. No incoming spreadsheets can be a normal no-op.']),
    '_ComplianceReminderBackup': dict(title='Compliance reminder backup', category='Backup', summary='Archives mailing lists and an Azure subscription file, then prunes older backups.', scripts=[r'C:\git\work-compliancereminderbackup\compliancereminderbackup.ps1'], logs=[r'C:\git\work-compliancereminderbackup\processlog.txt'], notes=['Requires network storage and valid Azure access. The script currently disables SharePoint backups.', 'The local process log may have been moved back to the network destination after completion.']),
    '_HCSCTestImport': dict(title='HCSC test import', category='Import', summary='Processes and splits incoming names, runs a Tracker PRO import, and handles SFTP files.', scripts=[r'C:\Users\rc04729\Desktop\Client Data\HCSC\Interface-NameParsing\files\x_run_scripts.bat', r'C:\Users\rc04729\Desktop\Client Data\HCSC\Interface-NameParsing\files\x_run_TrackerPRO_Import.ps1'], logs=[], notes=['The registered task launches the test import wrapper. Requires network access and external command-line tools.']),
    '_LicenseKeyReporter': dict(title='License key reporter', category='Report', summary='Decodes license files with the CLI and writes a monthly Excel report to OneDrive.', scripts=[r'C:\git\work-LicenseKeyReporter\licensekeyreporter.ps1'], logs=[], notes=['Uses ImportExcel and the license CLI. No dedicated log was identified.', 'The task uses cmd /k, so its window can remain open after the script finishes.']),
    '_prod_ryan_users_login_report': dict(title='Ryan user login report', category='Report', summary='Waits for today’s Azure pipeline run and copies its report artifact to the shared OneDrive destination.', scripts=[r'C:\git\work-prod-ryan-user-login\prod-ryan-user-login_report-download.ps1'], logs=[r'C:\git\work-prod-ryan-user-login\log.txt'], notes=['Polls every ten minutes until today’s pipeline is available. Can remain running while waiting.', 'The script also creates a failure CSV when the pipeline fails.']),
    '_Reminder to Send Holiday Emails': dict(title='Holiday email reminders', category='Reminder', summary='Checks schedule.txt for today and yesterday, sending reminder and follow-up emails when due.', scripts=[r'C:\git\work-HolidayEmailReminder\work-HolidayEmailReminder\x_runit.bat', r'C:\git\work-HolidayEmailReminder\work-HolidayEmailReminder\send_scheduled_email.py'], logs=[r'C:\git\work-HolidayEmailReminder\work-HolidayEmailReminder\logs\scheduled-email.log'], notes=['A successful run can send no email when neither date matches. Requires Python and configured SMTP access.']),
    '_SchoolsFirst Check the Monthly Files': dict(title='SchoolsFirst monthly file check', category='Report', summary='Checks the Reactivation and Remit pipeline artifacts and records generation times and row counts on the network share.', scripts=[r'C:\git\work-SchoolsFirst-CheckMonthlyFiles\checkdrive.ps1'], logs=[], notes=['Requires Azure DevOps, network reports, and the client share. The console intentionally pauses for five minutes.', 'Reports are stored on a network share; this view does not automatically contact network log paths.']),
    '_Securian_UploadMonthlyToTaxAccess': dict(title='Securian monthly upload', category='Upload', summary='Downloads the latest completed pipeline artifact and uploads a matching TrackerNEW workbook to Tax Access.', scripts=[r'C:\git\work-Securian-UploadMonthlyImport\Upload-SecurianMonthly.bat', r'C:\git\work-Securian-UploadMonthlyImport\Get-SecurianArtifacts.ps1'], logs=[r'C:\git\work-Securian-UploadMonthlyImport\logs\SecurianLauncher.log', r'C:\git\work-Securian-UploadMonthlyImport\logs\SecurianMonthlyUpload_{month}.log'], notes=['Requires a signed-in portal profile and the dedicated Python environment. Does not start the Azure pipeline.', 'No matching workbook is an intentional skip; scheduler success alone does not prove an upload occurred.']),
    '_UHG_DailyExecution': dict(title='UHG daily execution', category='Pipeline', summary='Queues the UHG pipeline, waits 15 minutes, then downloads the report and uploads monthly CSV files when present.', scripts=[r'C:\git\work-UHG-CheckDailyImport\Run-UHGDailyImport-work-26.09.0-547308-so.bat', r'C:\git\work-UHG-CheckDailyImport\Run-UHGDailyImport.ps1', r'C:\git\work-UHG-CheckDailyImport\checkdrive.ps1'], logs=[r'C:\git\work-UHG-CheckDailyImport\logs\UHGDailyImport_{compact_month}.log'], notes=['The registered launcher targets branch work/26.09.0/547308/so.', 'The batch wrapper does not reliably preserve failures from each intermediate step. Consult the report and logs for the business outcome.']),
}

def powershell(script, *args):
    result = subprocess.run([PS, '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(ROOT / script), *args], capture_output=True, encoding='utf-8-sig', errors='replace', timeout=40, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('Windows could not read Task Scheduler. Run the dashboard as your normal Windows account; if access is denied, use Run as administrator. ' + redact(result.stderr.strip())[:600])
    return json.loads(result.stdout)

def redact(text):
    # Omit entire sensitive lines; do not expose inline command credentials or auth URLs.
    lines = []
    for line in text.splitlines():
        if re.search(r'(?i)password|passwd|secret|api.?token|access.?token|authorization|accountkey|sharedaccesssignature|net\s+use|BEGIN.*(?:KEY|CERTIFICATE)|[?&](?:sig|token|key)=', line):
            lines.append('[Sensitive line omitted]')
        else:
            line = re.sub(r'\b[A-Fa-f0-9]{40,}\b', '[redacted]', line)
            line = re.sub(r'(?i)(bearer|basic)\s+[A-Za-z0-9+/=._-]+', r'\1 [redacted]', line)
            lines.append(line)
    return '\n'.join(lines)

def text_at(node, path, default=''):
    return node.findtext(path, default=default, namespaces=NS)

def schedule(trigger):
    start = text_at(trigger, 't:StartBoundary')
    clock = start[11:16] if len(start) >= 16 else ''
    kind = trigger.tag.split('}')[-1]
    daily = trigger.find('t:ScheduleByDay', NS)
    weekly = trigger.find('t:ScheduleByWeek', NS)
    monthly = trigger.find('t:ScheduleByMonth', NS)
    if daily is not None:
        interval = text_at(daily, 't:DaysInterval', '1')
        label = 'Daily' if interval == '1' else f'Every {interval} days'
    elif weekly is not None:
        days = weekly.find('t:DaysOfWeek', NS)
        label = ', '.join(x.tag.split('}')[-1] for x in days) if days is not None else 'Weekly'
        interval = text_at(weekly, 't:WeeksInterval', '1')
        if interval != '1': label += f' · every {interval} weeks'
    elif monthly is not None:
        days = monthly.find('t:DaysOfMonth', NS)
        label = 'Monthly · day ' + ', '.join((x.text or x.tag.split('}')[-1]) for x in days) if days is not None else 'Monthly'
        months = monthly.find('t:Months', NS)
        if months is not None and len(months) < 12:
            label += ' · ' + ', '.join(x.tag.split('}')[-1] for x in months)
    else:
        label = {'LogonTrigger':'At sign-in', 'BootTrigger':'At startup', 'TimeTrigger':'One time'}.get(kind, kind.replace('Trigger', ''))
    if clock: label += f' at {clock}'
    repeat = text_at(trigger, 't:Repetition/t:Interval')
    if repeat: label += ' · repeats ' + repeat.removeprefix('PT').lower()
    if text_at(trigger, 't:Enabled', 'true') == 'false': label += ' (disabled)'
    return label

def result_info(code, last_run):
    code = int(code) & 0xffffffff
    known = {0:('success','Completed', 'Task Scheduler reported a successful exit. Check script evidence for the business outcome.'), 1:('attention','Exit code 1','The process reported an error. Check the script log for details.'), 0xC000013A:('attention','Interrupted','The process ended after a console close or interruption (0xC000013A).'), 0x41301:('running','In progress','Task Scheduler reports the task is running.'), 0x41303:('unknown','Not yet run','Task Scheduler has no completed run.'), 0x41306:('attention','Terminated','The last run was terminated.'), 0x80070002:('attention','File not found','Windows could not find a required file.'), 0x8007010B:('attention','Invalid directory','Check the task working directory.')}
    status, label, detail = known.get(code, ('attention', 'Nonzero result', 'Windows or the process returned a nonzero result. Consult task history and script logs.'))
    if not last_run or last_run.startswith(('1899', '1999-11-30', '0001')): status,label,detail='unknown','Not yet run','No completed run is recorded.'
    return dict(status=status, label=label, detail=detail, code=code, hex=f'0x{code:08X}')

def normalize(row):
    root = ET.fromstring(row['xml'])
    name = row['name']
    profile = PROFILES.get(name, dict(title=name.lstrip('_'), category='Automation', summary='Task registered in the Mine folder.', scripts=[], logs=[], notes=['New task: no script-specific inspection notes yet.']))
    info = result_info(row['lastResult'], row.get('lastRun'))
    status = 'running' if row['state'] == 'Running' else ('disabled' if row['state'] == 'Disabled' else info['status'])
    actions = [dict(execute=redact(text_at(x, 't:Command')), arguments=redact(text_at(x, 't:Arguments')), workingDirectory=text_at(x, 't:WorkingDirectory')) for x in root.findall('t:Actions/t:Exec', NS)]
    return dict(name=name, title=profile['title'], category=profile['category'], summary=profile['summary'], notes=profile['notes'], state=row['state'], status=status, result=info, lastRun=row.get('lastRun'), nextRun=row.get('nextRun') if row['state'] != 'Disabled' else None, missedRuns=row.get('missedRuns', 0), schedules=[schedule(x) for x in root.findall('t:Triggers/*', NS)], actions=actions, scripts=[dict(path=p, exists=Path(p).is_file()) for p in profile['scripts']], settings={k: text_at(root, 't:Settings/t:'+k) for k in ['StartWhenAvailable','RunOnlyIfNetworkAvailable','ExecutionTimeLimit','MultipleInstancesPolicy']}, user=text_at(root, 't:Principals/t:Principal/t:UserId'))

class Scheduler:
    def __init__(self, fixture=None):
        self.fixture = fixture
        self.lock = threading.Lock()
        self.data = None
        self.updated = 0

    def snapshot(self):
        with self.lock:
            if time.monotonic() - self.updated < 20 and self.data:
                return self.data
            try:
                rows = json.loads(Path(self.fixture).read_text(encoding='utf-8-sig')) if self.fixture else powershell('scheduler.ps1')
                if not isinstance(rows, list): rows = [rows]
                tasks = [normalize(row) for row in rows]
                self.data = dict(tasks=tasks, folder='\\Mine\\', updatedAt=dt.datetime.now().astimezone().isoformat(), stale=False, error=None, mode='Inspection snapshot' if self.fixture else 'Live Task Scheduler')
                self.updated = time.monotonic()
            except Exception as exc:
                if self.data:
                    return {**self.data, 'stale':True, 'error':str(exc)}
                raise
            return self.data

def log_preview(name):
    profile = PROFILES.get(name, {})
    now = dt.datetime.now()
    logs = []
    for template in profile.get('logs', []):
        path = Path(template.format(month=now.strftime('%Y-%m'), compact_month=now.strftime('%Y%m')))
        item = dict(path=str(path), available=False)
        try:
            stat = path.stat()
            with path.open('rb') as file:
                file.seek(max(0, stat.st_size - 32768))
                raw = file.read(32768)
            content = raw.decode('utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) or b'\x00' in raw[:80] else 'utf-8-sig', errors='replace')
            item.update(available=True, modified=dt.datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(), content=redact('\n'.join(content.splitlines()[-120:])), truncated=stat.st_size > 32768)
        except OSError:
            item['message'] = 'Log is missing or inaccessible. It may live on a network share or may not have been created yet.'
        logs.append(item)
    return logs

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Exact Host allowlist prevents other sites from rebinding DNS to this local service.
        if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
            return self.respond(403, {'error':'This dashboard only accepts local requests.'})
        url = urlsplit(self.path)
        try:
            if url.path == '/api/tasks':
                return self.respond(200, self.server.scheduler.snapshot())
            if url.path in ('/api/logs', '/api/history'):
                name = parse_qs(url.query).get('name', [''])[0]
                snapshot = self.server.scheduler.snapshot()
                if name not in {t['name'] for t in snapshot['tasks']}:
                    return self.respond(404, {'error':'Task not found in Mine.'})
                if url.path == '/api/logs':
                    return self.respond(200, dict(logs=log_preview(name)))
                if self.server.scheduler.fixture:
                    return self.respond(200, dict(available=False, events=[], message='History requires a live Windows connection.'))
                try:
                    history = powershell('history.ps1', '-TaskName', name)
                    for event in history.get('events', []):
                        event['message'] = redact(event.get('message', ''))
                except Exception:
                    history = dict(available=False, events=[], message='Windows task history is unavailable or access was denied. No Windows settings were changed.')
                return self.respond(200, history)
            files = {'/':'index.html', '/app.js':'app.js', '/style.css':'style.css', '/favicon.svg':'favicon.svg'}
            if url.path in files:
                file = ROOT / 'static' / files[url.path]
                mime = {'.html':'text/html', '.css':'text/css', '.js':'text/javascript', '.svg':'image/svg+xml'}[file.suffix]
                return self.respond(200, file.read_bytes(), mime + '; charset=utf-8')
            self.respond(404, {'error':'Not found'})
        except Exception as exc:
            self.respond(503, {'error':str(exc)})

    def respond(self, status, body, mime='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode('utf-8')
        self.send_response(status)
        for key,value in {'Content-Type':mime, 'Content-Length':str(len(data)), 'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff', 'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'", 'Referrer-Policy':'no-referrer'}.items():
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(data)

def main():
    # pythonw has no console streams. Keep HTTP logging and startup errors usable.
    if sys.stdout is None:
        sys.stdout = (ROOT / 'dashboard.stdout.log').open('a', encoding='utf-8', buffering=1)
    if sys.stderr is None:
        sys.stderr = (ROOT / 'dashboard.stderr.log').open('a', encoding='utf-8', buffering=1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--snapshot', help='Explicit offline inspection file (never used as a silent fallback).')
    parser.add_argument('--open-browser', action='store_true', help='Open the dashboard after its listener is ready.')
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.scheduler = Scheduler(args.snapshot)
    if args.open_browser:
        threading.Timer(0.5, webbrowser.open, args=(f'http://127.0.0.1:{args.port}',)).start()
    print(f'Mine dashboard: http://127.0.0.1:{args.port} (read-only)', flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__ == '__main__':
    main()
