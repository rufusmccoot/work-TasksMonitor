import json
import threading
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer
import server


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = Path(temporary.name) / 'tasks.json'
        triggers = [
            '<CalendarTrigger><StartBoundary>2026-12-10T10:00:00</StartBoundary><Repetition><Interval>PT4H</Interval></Repetition><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>',
            '<CalendarTrigger><StartBoundary>2026-12-10T09:00:00</StartBoundary><ScheduleByMonth><DaysOfMonth><Day>10</Day><Day>26</Day></DaysOfMonth></ScheduleByMonth></CalendarTrigger>',
            '<LogonTrigger/>',
        ]
        rows = []
        for name, trigger, code in zip(['Daily import', 'Monthly report', 'Interrupted pipeline'], triggers, [0, 1, 0xC000013A]):
            rows.append(dict(name=name, state='Ready', lastRun='2026-12-10T09:00:00-05:00', nextRun='2026-12-11T10:00:00-05:00', lastResult=code, xml=f'<Task xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"><Triggers>{trigger}</Triggers></Task>'))
        self.fixture.write_text(json.dumps(rows), encoding='utf-8')

    def test_task_scope_and_schedule(self):
        snapshot = server.Scheduler(self.fixture).snapshot()
        self.assertEqual(snapshot['folder'], '\\Mine\\')
        self.assertEqual(len(snapshot['tasks']), 3)
        tasks = {t['name']:t for t in snapshot['tasks']}
        self.assertIn('day 10, 26', tasks['Monthly report']['schedules'][0])
        self.assertIn('4h', tasks['Daily import']['schedules'][0])
        self.assertEqual(tasks['Interrupted pipeline']['result']['label'], 'Interrupted')
        self.assertEqual(tasks['Monthly report']['status'], 'attention')

    def test_results_do_not_confuse_running_with_failure(self):
        self.assertEqual(server.result_info(0x41301, '2026-12-10')['status'], 'running')
        self.assertEqual(server.result_info(-1073741510, '2026-12-10')['hex'], '0xC000013A')
        self.assertEqual(server.result_info(0, '1899-12-30')['status'], 'unknown')

    def test_failed_refresh_retains_explicitly_stale_data(self):
        scheduler = server.Scheduler(self.fixture)
        before = scheduler.snapshot()
        scheduler.fixture = None
        scheduler.updated = 0
        with patch('server.powershell', side_effect=RuntimeError('Access denied')):
            after = scheduler.snapshot()
        self.assertTrue(after['stale'])
        self.assertEqual(before['updatedAt'], after['updatedAt'])
        self.assertEqual(after['error'], 'Access denied')

    def test_sensitive_log_redaction(self):
        raw = 'ok\nnet use Q: server confidential /user:account\nAuthorization: Bearer ABC\nhttps://a/?sig=xyz\npassword=hunter\n' + 'A'*64
        clean = server.redact(raw)
        for value in ('confidential', 'ABC', 'xyz', 'hunter', 'A'*64):
            self.assertNotIn(value, clean)
        self.assertIn('ok', clean)

    def test_http_scope_host_and_static_allowlists(self):
        http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        http.scheduler = server.Scheduler(self.fixture)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{http.server_port}'
        try:
            with urlopen(base+'/api/tasks') as response:
                self.assertEqual(len(json.load(response)['tasks']),3)
                self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
            for path,code in [('/api/logs?name=outside',404),('/server.py',404),('/inspection-tasks.json',404),('/../server.py',404)]:
                with self.assertRaises(HTTPError) as exc: urlopen(base+path)
                self.assertEqual(exc.exception.code,code)
                exc.exception.close()
            with self.assertRaises(HTTPError) as exc:
                urlopen(Request(base+'/',headers={'Host':'attacker.example'}))
            self.assertEqual(exc.exception.code,403)
            exc.exception.close()
            with self.assertRaises(HTTPError) as exc:
                urlopen(Request(base+'/api/tasks',data=b'{}',method='POST'))
            self.assertEqual(exc.exception.code,501)
            exc.exception.close()
            with urlopen(base+'/') as response:
                self.assertIn(b'Automation overview',response.read())
        finally:
            http.shutdown()
            http.server_close()
            thread.join()

if __name__ == '__main__': unittest.main()
