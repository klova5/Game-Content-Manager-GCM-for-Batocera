"""4.3 fixtures: GCM is started again after it exits, like Batocera's own frontend wrapper does."""
import importlib.util, json, subprocess, sys, tempfile, threading, time
from pathlib import Path
fails = []
def check(n, c):
    print(('PASS ' if c else 'FAIL ') + n, flush=True)
    if not c: fails.append(n)

def scenario(runs, before_exit=None, quick_exit=0.5):
    """runs: seconds each stand-in frontend stays up (the last entry repeats).
    before_exit(n, m): called just before run n (1-based) ends, to create flag files."""
    t = Path(tempfile.mkdtemp())
    spec = importlib.util.spec_from_file_location('sup', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.LOG, m.STATE, m.STOP, m.SHUTDOWN = t / 'log', t / 'state.json', t / 'stop', t / 'shutdown'
    m.SHUTDOWN_PLEASE, m.REBOOT_PLEASE, m.RESTART_PLEASE, m.SUSPEND_PLEASE = (t / n for n in ('shutdown.please', 'reboot.please', 'restart.please', 'suspend.please'))
    m.BIN = t / 'emulationstation-gcm-v36'; m.QUICK_EXIT = quick_exit; m.RELAUNCH_PAUSE = 0
    launches = []
    def launch(env):
        n = len(launches) + 1
        secs = runs[min(n, len(runs)) - 1]
        if before_exit:
            threading.Timer(max(secs - 0.15, 0), before_exit, (n, m)).start()
        p = subprocess.Popen([sys.executable, '-c', 'import time,sys; time.sleep(%r); sys.exit(1)' % secs])
        launches.append(p); return p
    m.launch_frontend = launch
    first = launch({})
    done = []
    worker = threading.Thread(target=lambda: done.append(m.keep_frontend_running({}, first)), daemon=True)
    worker.start(); worker.join(30)
    log = m.LOG.read_text() if m.LOG.exists() else ''
    state = json.loads(m.STATE.read_text()) if m.STATE.exists() else {}
    for p in launches:
        if p.poll() is None: p.kill()
    return m, len(launches), log, state, bool(done)

# a crash after GCM has been up a while: started again; then a stop request ends it
m, n, log, state, ended = scenario([1.0, 5.0], lambda n, m: m.STOP.touch() if n == 2 else None)
check('GCM that exits after running a while is started again', n == 2 and 'Starting GCM v3.6 again (restart 1)' in log)
check('the state names the new frontend and counts the restart', state.get('phase') == 'v36_persistent_running' and state.get('restarts') == 1)
check('a stop request ends the watch', ended and 'Manual test stop requested' in log)

# RESTART EMULATIONSTATION from the menu: started again and the request file consumed
m, n, log, state, ended = scenario([1.0, 5.0], lambda n, m: (m.RESTART_PLEASE.touch() if n == 1 else m.STOP.touch()))
check('RESTART EMULATIONSTATION starts GCM again', n == 2 and 'Restart requested from the menu' in log)
check('the restart request file is removed', not m.RESTART_PLEASE.exists())

# reboot / shutdown / suspend from the menu, or the service shutdown marker: not started again
for name, attr in (('a reboot', 'REBOOT_PLEASE'), ('a shutdown', 'SHUTDOWN_PLEASE'), ('a suspend', 'SUSPEND_PLEASE'), ('the service shutdown marker', 'SHUTDOWN')):
    m, n, log, state, ended = scenario([1.0], lambda n, m, a=attr: getattr(m, a).touch())
    check('%s does not start GCM again' % name, ended and n == 1 and 'Starting GCM v3.6 again' not in log)

# three exits in a row right after starting: the standard frontend takes over
m, n, log, state, ended = scenario([0.2], quick_exit=5)
check('three quick exits in a row hand over to the standard frontend', ended and n == 3 and 'exited 3 times within' in log)

# a run that lasted resets the count
m, n, log, state, ended = scenario([0.2, 0.2, 1.0, 0.2, 0.2, 0.2], quick_exit=0.6)
check('a run that lasted resets the quick-exit count', ended and n == 6 and 'exited 3 times within' in log)

if fails: raise SystemExit('FAILED: ' + ', '.join(fails))
print('ALL RELAUNCH FIXTURES PASS')
