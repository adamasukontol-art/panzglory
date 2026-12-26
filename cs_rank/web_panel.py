"""Local web panel for the CS RANK bot (standard library only).

Start it with `python app.py`, then open http://127.0.0.1:8080
Environment: HOST (default 127.0.0.1), PORT (default 8080).

The panel never runs bot code itself. Each action starts `python app.py <job>`
as a child process, and the page shows that process's output as the log.
"""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from shared_accounts import load_accounts

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / 'panel.html'
REGIONS = ('IND', 'ID', 'TH', 'ME', 'EUROPE', 'VN', 'BD', 'PK', 'TW', 'RU', 'NA', 'SAC', 'BR', 'SG', 'US')
MAX_LOG_LINES = 5000
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
LOOPBACK = {'127.0.0.1', 'localhost', '::1'}


class Job:
    """One background job at a time, with a capped in-memory log."""

    def __init__(self):
        self.lock = threading.Lock()
        self.proc = None
        self.title = ''
        self.lines = []
        self.dropped = 0          # lines trimmed from the front, so indexes stay absolute
        self.exit_code = None

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def _add(self, text):
        with self.lock:
            self.lines.append(text)
            if len(self.lines) > MAX_LOG_LINES:
                cut = len(self.lines) - MAX_LOG_LINES
                del self.lines[:cut]
                self.dropped += cut

    def _pump(self, proc):
        for raw in proc.stdout:
            self._add(ANSI.sub('', raw.rstrip('\r\n')))

    def _watch(self, proc, pump):
        # Report the exit as soon as the job process ends, even if a leftover
        # child process still holds the output pipe open.
        code = proc.wait()
        pump.join(timeout=2)
        self.exit_code = code
        self._add(f'-- finished (exit code {code}) --')

    def start(self, title, args):
        if self.running():
            return False
        env = dict(os.environ, PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8')
        kwargs = {}
        if os.name == 'nt':
            kwargs['creationflags'] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs['start_new_session'] = True
        with self.lock:
            self.lines = []
            self.dropped = 0
            self.exit_code = None
            self.title = title
        self.proc = subprocess.Popen(
            [sys.executable, '-u', str(ROOT / 'app.py'), *args], cwd=str(ROOT), env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', bufsize=1, **kwargs)
        self._add(f'-- {title} --')
        pump = threading.Thread(target=self._pump, args=(self.proc,), daemon=True)
        pump.start()
        threading.Thread(target=self._watch, args=(self.proc, pump), daemon=True).start()
        return True

    def stop(self):
        proc = self.proc
        if proc is None or proc.poll() is not None:
            return False
        self._add('-- stopping --')
        _kill_tree(proc)
        return True

    def read(self, since):
        with self.lock:
            start = max(0, since - self.dropped)
            return self.lines[start:], self.dropped + len(self.lines)


def _kill_tree(proc):
    """Stop the job and everything it started (worker processes included)."""
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                           capture_output=True, check=False)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass


JOB = Job()


def saved_accounts():
    """Public view of accs.txt: no passwords or tokens leave the server."""
    rows = load_accounts(str(ROOT / 'accs.txt'))
    return [{'n': i, 'name': r.get('name') or 'Guest', 'uid': str(r.get('uid')),
             'region': (r.get('region') or 'IND')} for i, r in enumerate(rows, 1)]


class Handler(BaseHTTPRequestHandler):
    server_version = 'CSRankPanel/1.0'

    def log_message(self, fmt, *args):   # keep the console quiet
        pass

    def _host_ok(self):
        # When bound to loopback, only accept loopback Host headers (blocks DNS rebinding).
        if self.server.bind_host not in LOOPBACK:
            return True
        host = (self.headers.get('Host') or '').strip()
        name = host[1:host.index(']')] if host.startswith('[') else host.rsplit(':', 1)[0] if ':' in host else host
        return name in LOOPBACK

    def _send(self, status, body, ctype='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def _json_body(self):
        if 'application/json' not in (self.headers.get('Content-Type') or ''):
            raise ValueError('Content-Type must be application/json')
        length = int(self.headers.get('Content-Length') or 0)
        if not 0 < length <= 4096:
            raise ValueError('Invalid request body')
        data = json.loads(self.rfile.read(length).decode('utf-8'))
        if not isinstance(data, dict):
            raise ValueError('Invalid request body')
        return data

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {'error': 'Host not allowed'})
        url = urlsplit(self.path)
        if url.path in ('/', '/index.html'):
            return self._send(200, PAGE.read_bytes(), 'text/html; charset=utf-8')
        if url.path == '/api/accounts':
            return self._send(200, {'accounts': saved_accounts()})
        if url.path == '/api/logs':
            try:
                since = max(0, int(parse_qs(url.query).get('since', ['0'])[0]))
            except ValueError:
                since = 0
            lines, nxt = JOB.read(since)
            return self._send(200, {'lines': lines, 'next': nxt, 'running': JOB.running(),
                                    'title': JOB.title, 'exit_code': JOB.exit_code})
        self._send(404, {'error': 'Not found'})

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {'error': 'Host not allowed'})
        path = urlsplit(self.path).path
        try:
            body = self._json_body()
            if path == '/api/stop':
                return self._send(200, {'stopped': JOB.stop()})
            if path == '/api/create_group':
                guild = str(body.get('guild_id', '')).strip()
                region = str(body.get('region', 'IND')).strip().upper()
                rounds = int(body.get('rounds', 1))
                if not guild.isdigit():
                    return self._send(400, {'error': 'Guild ID must be numbers only.'})
                if region not in REGIONS:
                    return self._send(400, {'error': 'Unknown region.'})
                if not 1 <= rounds <= 10000:
                    return self._send(400, {'error': 'Matches must be between 1 and 10000.'})
                ok = JOB.start('Create group', ['create_group', guild, region, str(rounds)])
            elif path == '/api/guild_request':
                guild = str(body.get('guild_id', '')).strip()
                selection = body.get('accounts', 'all')
                if not guild.isdigit():
                    return self._send(400, {'error': 'Guild ID must be numbers only.'})
                if selection == 'all':
                    sel = 'all'
                elif (isinstance(selection, list) and selection
                      and all(isinstance(x, int) and x >= 1 for x in selection)):
                    sel = ','.join(str(x) for x in selection)
                else:
                    return self._send(400, {'error': 'Choose at least one account.'})
                ok = JOB.start('Send guild request', ['guild_request', guild, sel])
            elif path == '/api/play_saved':
                rounds = int(body.get('rounds', 1))
                guild = str(body.get('guild_id', '')).strip()
                selection = body.get('accounts', 'all')
                saved_count = len(saved_accounts())
                if not 1 <= rounds <= 10000:
                    return self._send(400, {'error': 'Matches must be between 1 and 10000.'})
                if guild and not guild.isdigit():
                    return self._send(400, {'error': 'Guild ID must be numbers only (or leave it empty).'})
                if saved_count < 2:
                    return self._send(400, {'error': 'Need at least two saved accounts.'})
                if selection == 'all':
                    sel = 'all'
                elif (isinstance(selection, list) and len(selection) >= 2
                      and all(isinstance(x, int) and 1 <= x <= saved_count for x in selection)
                      and len(set(selection)) == len(selection)):
                    sel = ','.join(str(x) for x in selection)
                else:
                    return self._send(400, {'error': 'Choose at least two saved accounts.'})
                args = ['play_saved', str(rounds), sel] + ([guild] if guild else [])
                ok = JOB.start('Play saved IDs', args)
            else:
                return self._send(404, {'error': 'Not found'})
            if not ok:
                return self._send(409, {'error': 'A job is already running. Stop it first.'})
            return self._send(200, {'started': True})
        except (ValueError, TypeError) as exc:
            return self._send(400, {'error': str(exc)})


def serve():
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '8080'))
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    httpd.bind_host = host
    shown = 'localhost' if host in ('0.0.0.0', '::') else host
    print(f'\n  CS RANK panel: http://{shown}:{port}   (Ctrl+C to quit)\n', flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        JOB.stop()
        httpd.server_close()
