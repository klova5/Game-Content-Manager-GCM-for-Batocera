"""4.2 fixtures: the safe start (attempts 2 and 3) waits until the original frontend has finished loading."""
import importlib.util, os, subprocess, sys, tempfile, threading, time
from pathlib import Path
fails = []
def check(n, c):
    print(('PASS ' if c else 'FAIL ') + n, flush=True)
    if not c: fails.append(n)
spec = importlib.util.spec_from_file_location('sup', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
t = Path(tempfile.mkdtemp())
m.LOG, m.READY, m.FLAG, m.STOP, m.SHUTDOWN = t / 'log', t / 'ready', t / 'flag', t / 'stop', t / 'shutdown'
m.FLAG.write_text('')
proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
time.sleep(0.2)
pids = [proc.pid]
m.v34_pids = lambda: list(pids); m.wrapper_pids = lambda: [1]
try:
    start = m.started_at(proc.pid)
    check('a process start time is read from /proc', abs(start - time.time()) < 5)
    m.READY.write_text(''); os.utime(m.READY, (start - 100, start - 100))
    check('a ready flag left by an earlier frontend does not count', not m.frontend_loaded(proc.pid))
    os.utime(m.READY, None)
    check('a ready flag written by this frontend counts', m.frontend_loaded(proc.pid))
    m.READY.unlink()
    check('no ready flag means still loading', not m.frontend_loaded(proc.pid))

    threading.Timer(1.0, lambda: m.READY.write_text('')).start()
    t0 = time.monotonic(); got = m.wait_until_loaded(proc.pid); took = time.monotonic() - t0
    check('the safe start waits for the frontend to finish loading (%.1f s)' % took, got == proc.pid and took >= 1.9)
    check('the wait is logged', 'finished loading after' in m.LOG.read_text())

    m.READY.unlink()
    second = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    def restart():
        pids[:] = [second.pid]; time.sleep(0.5); m.READY.write_text('')
    threading.Timer(0.5, restart).start()
    got = m.wait_until_loaded(proc.pid)
    check('a frontend that restarts while loading is followed to its new PID', got == second.pid and 'restarted while loading' in m.LOG.read_text())
    second.kill()

    pids[:] = [proc.pid]; m.READY.unlink(); m.STOP.write_text('')
    check('a cancelled startup stops the wait', m.wait_until_loaded(proc.pid) is None)
    m.STOP.unlink()

    m.LOADED_TIMEOUT = 1
    got = m.wait_until_loaded(proc.pid)
    check('a frontend that never writes a ready flag is taken over after the timeout', got == proc.pid and 'No ready flag' in m.LOG.read_text())
finally:
    proc.kill()
print('ALL SAFE START FIXTURES PASS' if not fails else 'FAILED: %s' % fails)
sys.exit(1 if fails else 0)
