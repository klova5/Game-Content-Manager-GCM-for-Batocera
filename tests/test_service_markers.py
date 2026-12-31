"""4.3 fixtures: the GCM service clears a leftover shutdown marker so GCM can start again."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
SERVICE = Path(sys.argv[1]).resolve(); fails = []
def check(n, c):
    print(('PASS ' if c else 'FAIL ') + n, flush=True)
    if not c: fails.append(n)

def setup():
    t = Path(tempfile.mkdtemp())
    run, addon, logs = t / 'run', t / 'addon', t / 'logs'
    (addon / 'v36-permanent').mkdir(parents=True); run.mkdir()
    # stand-in startup worker: exits at once (start must not launch anything real)
    (addon / 'v36-permanent' / 'gcm-v36-boot-wait.py').write_text('import sys; sys.exit(0)\n')
    env = dict(os.environ, GCM_RUN_DIR=str(run), GCM_ADDON_DIR=str(addon), GCM_LOG_DIR=str(logs))
    for k in ('SSH_CONNECTION', 'SSH_TTY', 'SSH_CLIENT'):
        env.pop(k, None)  # as at a shutdown, run by init; the SSH cases below set them
    return t, run, addon, env

def service(env, action):
    r = subprocess.run(['bash', str(SERVICE), action], env=env, capture_output=True, text=True, timeout=30,
                       stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr

def fake(args):
    """A long-running process with this command line (exec -a sets argv[0])."""
    p = subprocess.Popen(['bash', '-c', 'exec -a python3 python3 -c "import time; time.sleep(60)" "$@"', 'x', *args])
    time.sleep(0.3)
    return p

def dead_pid():
    p = subprocess.Popen(['true']); p.wait(); return p.pid

# 1. start: stale marker, stop file and state of a supervisor that is gone are cleared
t, run, addon, env = setup()
marker, stopf, state = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-permanent.stop', run / 'gcm-v36-permanent.json'
marker.touch(); stopf.touch(); state.write_text(json.dumps({'phase': 'v34_restored', 'supervisor_pid': dead_pid()}))
code, out = service(env, 'start')
check('start clears a stale shutdown marker, stop file and state', code == 0 and not marker.exists() and not stopf.exists() and not state.exists())
check('start reports what it cleared', out.count('Cleared leftover') == 3 and 'startup worker launched' in out)

# 2. start: a live supervisor keeps everything
t, run, addon, env = setup()
marker, state = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-permanent.json'
sup = fake([str(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py'), 'supervise'])
try:
    marker.touch(); state.write_text(json.dumps({'phase': 'v36_persistent_running', 'supervisor_pid': sup.pid}))
    code, out = service(env, 'start')
    check('start with a live supervisor clears nothing', marker.exists() and state.exists() and 'Cleared' not in out and 'still running' in out)
finally:
    sup.kill()

# 2b. a live process with another command line is not taken for the supervisor
t, run, addon, env = setup()
marker, state = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-permanent.json'
other = fake(['something-else'])
try:
    marker.touch(); state.write_text(json.dumps({'phase': 'v34_restored', 'supervisor_pid': other.pid}))
    service(env, 'start')
    check('a reused PID that is not the supervisor does not keep the marker', not marker.exists())
finally:
    other.kill()

# 3. stop: dead supervisor -> no traceback, no "Supervisor unavailable", marker not left behind
t, run, addon, env = setup()
marker, state, cancel = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-permanent.json', run / 'gcm-v36-service.cancel'
state.write_text(json.dumps({'phase': 'v34_restored', 'supervisor_pid': dead_pid()}))
code, out = service(env, 'stop')
check('stop with a dead supervisor prints no error', code == 0 and 'Traceback' not in out and 'Supervisor unavailable' not in out)
check('stop with nothing running leaves no shutdown marker', not marker.exists() and 'nothing to stop' in out)
check('stop keeps the cancel file', cancel.exists())
code, out = service(env, 'start')
check('start after that stop launches the startup worker', 'startup worker launched' in out and not cancel.exists())

# 3b. stop with no state file at all
t, run, addon, env = setup()
code, out = service(env, 'stop')
check('stop with no state file is quiet and leaves no marker', code == 0 and 'unavailable' not in out and not (run / 'gcm-v36-permanent-shutdown.marker').exists())

# 4. stop: a live startup worker keeps the marker (real shutdown during boot)
t, run, addon, env = setup()
marker = run / 'gcm-v36-permanent-shutdown.marker'
boot = fake([str(addon / 'v36-permanent' / 'gcm-v36-boot-wait.py')])
try:
    (run / 'gcm-v36-service-boot.pid').write_text(str(boot.pid))
    code, out = service(env, 'stop')
    check('stop with a live startup worker keeps the shutdown marker', marker.exists() and 'nothing to stop' not in out)
finally:
    boot.kill()

# 5. stop: a live supervisor is signalled and the marker stays
t, run, addon, env = setup()
marker, state = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-permanent.json'
sup = fake([str(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py'), 'supervise'])
state.write_text(json.dumps({'phase': 'v36_persistent_running', 'supervisor_pid': sup.pid}))
code, out = service(env, 'stop')
sup.wait(timeout=10)
check('stop signals a live supervisor and keeps the marker for it', 'stop requested' in out and marker.exists() and sup.returncode != 0)

# 6. switched off in GCM's own Services menu (GCM is an ancestor): hand over to the standard frontend
t, run, addon, env = setup()
marker, cancel, calls = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-service.cancel', t / 'calls'
(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py').write_text(
    'import sys; open(%r, "a").write(" ".join(sys.argv[1:]) + "\\n")\n' % str(calls))
gcm = str(addon / 'v36-permanent' / 'emulationstation-gcm-v36')
r = subprocess.run(['bash', '-c', 'exec -a "$1" bash -c "bash \\"\\$0\\" stop; :" "$2"', 'x', gcm, str(SERVICE)],
                   env=env, capture_output=True, text=True, timeout=30)
out = r.stdout + r.stderr
check('stop from GCM\'s menu asks the supervisor to restore the standard frontend',
      calls.exists() and calls.read_text().split() == ['stop'] and "Switched off in GCM's menu" in out)
check('stop from GCM\'s menu leaves no shutdown marker and keeps the cancel file', not marker.exists() and cancel.exists())

# 6b. the same stop from anywhere else (e.g. the standard frontend's menu) is a normal stop
t, run, addon, env = setup()
calls = t / 'calls'
(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py').write_text(
    'import sys; open(%r, "a").write(" ".join(sys.argv[1:]) + "\\n")\n' % str(calls))
r = subprocess.run(['bash', '-c', 'exec -a /usr/bin/emulationstation bash -c "bash \\"\\$0\\" stop; :" "$1"', 'x', str(SERVICE)],
                   env=env, capture_output=True, text=True, timeout=30)
check('stop from the standard frontend is a normal stop', not calls.exists() and 'nothing to stop' in r.stdout)

# 7. 5.0: stop typed over SSH while GCM runs: the supervisor is asked to restore the standard frontend, the
# service waits until it has, and a start right after launches GCM again (it left a black screen before)
t, run, addon, env = setup()
marker, state, calls = run / 'gcm-v36-permanent-shutdown.marker', run / 'gcm-v36-permanent.json', t / 'calls'
sup = fake([str(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py'), 'supervise'])
# stand-in supervisor command: records the call, then the running supervisor ends after restoring (2 s later)
(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py').write_text(
    'import sys, os, signal, subprocess; open(%r, "a").write(" ".join(sys.argv[1:]) + "\\n")\n'
    'subprocess.Popen(["sh", "-c", "sleep 2; kill %d"])\n' % (str(calls), sup.pid))
state.write_text(json.dumps({'phase': 'v36_persistent_running', 'supervisor_pid': sup.pid}))
ssh = dict(env, SSH_CONNECTION='10.0.0.2 50000 10.0.0.1 22')
started = time.monotonic()
code, out = service(ssh, 'stop')
sup.wait(timeout=10)
check('SSH stop asks the supervisor to restore the standard frontend (not a shutdown)',
      calls.read_text().split() == ['stop'] and not marker.exists())
check('SSH stop waits until the supervisor has handed over', time.monotonic() - started >= 1.5 and 'standard frontend is running' in out)
code, out = service(ssh, 'start')
check('start right after an SSH stop clears the leftovers and launches GCM', 'startup worker launched' in out and not state.exists()
      and 'still running' not in out)

# 7b. SSH stop with GCM not running: says so, leaves no shutdown marker
t, run, addon, env = setup()
code, out = service(dict(env, SSH_TTY='/dev/pts/0'), 'stop')
check('SSH stop with nothing running says so and leaves no marker', code == 0 and 'not running' in out
      and not (run / 'gcm-v36-permanent-shutdown.marker').exists())

# 7c. a supervisor that does not finish in time: the service says so instead of waiting for ever
t, run, addon, env = setup()
state = run / 'gcm-v36-permanent.json'
(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py').write_text('pass\n')
sup = fake([str(addon / 'v36-permanent' / 'gcm-v36-permanent-supervisor.py'), 'supervise'])
try:
    state.write_text(json.dumps({'phase': 'v36_persistent_running', 'supervisor_pid': sup.pid}))
    code, out = service(dict(env, SSH_TTY='/dev/pts/0', GCM_STOP_WAIT='2'), 'stop')
    check('SSH stop gives up waiting after GCM_STOP_WAIT and says to wait', code == 0 and 'still handing over' in out)
finally:
    sup.kill()

if fails: raise SystemExit('FAILED: ' + ', '.join(fails))
print('ALL SERVICE MARKER FIXTURES PASS')
