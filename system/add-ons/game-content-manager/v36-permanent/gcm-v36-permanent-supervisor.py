#!/usr/bin/env python3
"""Permanent, supervised GCM v3.6 frontend (derived from the v3.5 permanent supervisor)."""

import faulthandler
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

WORK = Path("/userdata/system/gcm-native-test/v34-development/v35-native-development")
BIN = Path("/userdata/system/add-ons/game-content-manager/v36-permanent/emulationstation-gcm-v36")
RUNTIME = Path("/userdata/system/gcm-native-test/v36-step61-common-menu-test-32/runtime")
LOG = Path("/userdata/system/logs/gcm-v36-permanent.log")

STATE = Path("/run/gcm-v36-permanent.json")
# 4.2: Batocera's frontend writes this once its game lists, theme and splash screen are done.
READY = Path("/tmp/emulationstation.ready")
LOADED_TIMEOUT = 180
STOP = Path("/run/gcm-v36-permanent.stop")
SHUTDOWN = Path("/run/gcm-v36-permanent-shutdown.marker")
LOCK = Path("/run/gcm-v35-graphical-test.lock")
FLAG = Path("/var/run/emulationstation-standalone")
# Written by the frontend as it quits (Batocera's EmulationStation, Platform.cpp processQuitMode).
SHUTDOWN_PLEASE = Path("/tmp/shutdown.please")
REBOOT_PLEASE = Path("/tmp/reboot.please")
RESTART_PLEASE = Path("/tmp/restart.please")
SUSPEND_PLEASE = Path("/tmp/suspend.please")
# 4.3: GCM is started again after it exits, as Batocera's own wrapper does for its frontend,
# unless it keeps exiting this soon after starting (then the standard frontend takes over).
QUICK_EXIT = 30
QUICK_LIMIT = 3
RELAUNCH_PAUSE = 1

# No time limit for permanent deployment

V34_SHA = "b36c766420752fc0530f17fef4bc52995328f863485fd4b2a90403558abf5cd3"
V36_SHA = "b9d747269d85d306db4caaaf380c37aa06110c4e85e300e97bded56e5c4f846a"


STANDARD = Path("/usr/bin/emulationstation")


def standard_frontend_problem():
    """61TI: the fallback is whatever frontend Batocera ships, so a Batocera update never blocks GCM.
    Only refuse when the file is missing or something is mounted over it."""
    if not STANDARD.is_file() or not os.access(STANDARD, os.X_OK):
        return f"{STANDARD} missing or not executable"
    try:
        mounts = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    if any(len(f) > 4 and f[4] == str(STANDARD) for f in (line.split() for line in mounts)):
        return f"{STANDARD} has something mounted over it; expected the stock frontend"
    return None


def live_x_cookie():
    """61TI: Batocera 44 keeps X's cookie in /userdata/system/.serverauth.<n>; read it from the running X server."""
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            args = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if args and args[0].endswith(b"/X") and b"-auth" in args:
            i = args.index(b"-auth")
            if i + 1 < len(args):
                cookie = Path(args[i + 1].decode("utf-8", "replace"))
                if cookie.is_file():
                    return str(cookie)
    return None


BOARD_FILE = Path("/boot/boot/batocera.board")


def wayland_board():
    """True on Batocera's x86-64-v3 image (Wayland/LabWC; X11 apps go through Xwayland)."""
    try:
        return BOARD_FILE.read_text().strip() == "x86-64-v3"
    except OSError:
        return False


def x_authority(current):
    """Keep a working cookie; otherwise /.Xauthority if present; otherwise the running X server's cookie."""
    if current and Path(current).is_file():
        return current
    if Path("/.Xauthority").exists():
        return "/.Xauthority"
    return live_x_cookie() or current or "/.Xauthority"


def checksum(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()


def log(message):
    line = f"{datetime.now().isoformat(timespec='seconds')} {message}"
    with LOG.open("a") as stream:
        stream.write(line + "\n")
    print(line, flush=True)


def cmdline(pid):
    try:
        return [
            part.decode("utf-8", "replace")
            for part in (Path("/proc") / str(pid) / "cmdline")
                .read_bytes().split(b"\0")
            if part
        ]
    except OSError:
        return []


def processes():
    for path in Path("/proc").iterdir():
        if path.name.isdigit():
            args = cmdline(int(path.name))
            if args:
                yield int(path.name), args


def v34_pids():
    return [
        pid for pid, args in processes()
        if Path(args[0]).name == "emulationstation"
    ]


def wrapper_pids():
    return [
        pid for pid, args in processes()
        if "/usr/bin/emulationstation-standalone" in args[:2]
    ]


def running(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def save(phase, **details):
    data = {
        "supervisor_pid": os.getpid(),
        "phase": phase,
        "updated_at": datetime.now().isoformat(),
        **details,
    }
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(temporary, STATE)
    log(f"STATUS: {phase} {details}")


def started_at(pid):
    """Wall-clock time a process started, from /proc."""
    stat = (Path("/proc") / str(pid) / "stat").read_text()
    ticks = int(stat.rsplit(")", 1)[1].split()[19])
    boot = next(int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines()
                if line.startswith("btime "))
    return boot + ticks / os.sysconf("SC_CLK_TCK")


def frontend_loaded(pid):
    """True once this frontend process (not an earlier one) has written the ready flag."""
    try:
        return READY.stat().st_mtime >= started_at(pid)
    except (OSError, ValueError, IndexError, StopIteration):
        return False


def wait_until_loaded(pid):
    """4.2 safe start (attempts 2 and 3): wait until the original frontend has finished loading.

    Returns the frontend PID to take over, or None when startup was cancelled. If the frontend restarts
    while loading, the new one is followed. If no ready flag appears within LOADED_TIMEOUT seconds (a
    frontend that does not write one), the frontend has been up that long and is taken over anyway.
    """
    log("Safe start: waiting for the original frontend to finish loading")
    started = time.monotonic()
    while time.monotonic() - started < LOADED_TIMEOUT:
        if STOP.exists() or SHUTDOWN.exists():
            log("Startup cancelled before frontend switch")
            return None
        found = v34_pids()
        if len(found) == 1 and len(wrapper_pids()) == 1 and FLAG.exists():
            if found[0] != pid:
                log(f"Original frontend restarted while loading (PID {pid} -> {found[0]})")
                pid = found[0]
            if frontend_loaded(pid):
                time.sleep(1)
                if v34_pids() == [pid] and FLAG.exists():
                    log(f"Original frontend finished loading after {time.monotonic() - started:.1f} seconds")
                    return pid
        time.sleep(0.2)
    log(f"No ready flag after {LOADED_TIMEOUT} seconds; taking over the running frontend")
    found = v34_pids()
    if len(found) != 1:
        raise RuntimeError("Original Batocera frontend did not stabilize")
    return found[0]


def wait_for(test, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if test():
            return True
        time.sleep(0.1)
    return test()


def graphical_environment(pid):
    environment = os.environ.copy()

    try:
        raw = (Path("/proc") / str(pid) / "environ").read_bytes()
        original = dict(
            item.decode("utf-8", "replace").split("=", 1)
            for item in raw.split(b"\0")
            if b"=" in item
        )
    except OSError:
        original = {}

    for key in (
        "DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR",
        "LANG", "LC_ALL", "PATH", "SDL_VIDEODRIVER",
        "DRI_PRIME",
        # Wayland session (x86-64-v3 image / LabWC)
        "WAYLAND_DISPLAY", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
        "SDL_VIDEO_DRIVER", "QT_QPA_PLATFORM",
    ):
        if key in original:
            environment[key] = original[key]

    environment["HOME"] = "/userdata/system"
    environment.setdefault("XDG_RUNTIME_DIR", "/var/run")
    if wayland_board() and not environment.get("WAYLAND_DISPLAY"):
        sockets = sorted(Path(environment["XDG_RUNTIME_DIR"]).glob("wayland-[0-9]"))
        if sockets:
            environment["WAYLAND_DISPLAY"] = sockets[0].name
    if not environment.get("WAYLAND_DISPLAY"):
        # Xorg (x86_64 image): unchanged behaviour
        environment.setdefault("DISPLAY", ":0")
        environment["XAUTHORITY"] = x_authority(environment.get("XAUTHORITY"))

    environment.pop("LD_TRACE_LOADED_OBJECTS", None)
    environment.pop("LD_LIBRARY_PATH", None)

    return environment


def frontend_pids():
    """The GCM frontend processes themselves (not anything they started)."""
    target = str(BIN)
    return [pid for pid, args in processes() if any(a == target for a in args)]


def terminate_test_session(child):
    # 61TG: stop only the GCM frontend and its dbus session wrapper. A reboot or power-off that
    # the frontend started runs in the same process group and must be left to finish (killing the
    # whole group stalled Batocera's reboot halfway).
    if child is None:
        return
    targets = set(frontend_pids())
    if child.poll() is None:
        targets.add(child.pid)
    for pid in targets:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        log("GCM frontend did not exit in 10 s; stopping it")
    leftover = set(frontend_pids())
    if child.poll() is None:
        leftover.add(child.pid)
    for pid in leftover:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def launch_frontend(env):
    with LOG.open("ab") as output:
        return subprocess.Popen(
            [
                "dbus-run-session", "--",
                str(BIN),
                "--no-startup-game",
                "--exit-on-reboot-required",
                "--windowed",
            ],
            cwd="/userdata",
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )


def keep_frontend_running(env, child):
    """4.3: watch GCM and start it again whenever it exits (a crash, a kill, RESTART
    EMULATIONSTATION, or a setting that needs a restart), like Batocera's own wrapper does.

    Returns the last frontend process when GCM should stop: a stop request, a system shutdown,
    reboot or suspend, or QUICK_LIMIT exits in a row within QUICK_EXIT seconds of starting.
    """
    started = time.monotonic()
    quick = 0
    restarts = 0
    while True:
        if STOP.exists():
            log("Manual test stop requested")
            return child

        code = child.poll()
        if code is None:
            time.sleep(0.5)
            continue

        log(f"v3.6 exited with code {code}")
        if STOP.exists() or SHUTDOWN.exists():
            return child
        if SHUTDOWN_PLEASE.exists() or REBOOT_PLEASE.exists():
            log("System shutdown or reboot requested; GCM is not started again")
            return child
        if SUSPEND_PLEASE.exists():
            log("Suspend requested; the standard frontend takes over")
            return child

        quick = quick + 1 if time.monotonic() - started < QUICK_EXIT else 0
        if quick >= QUICK_LIMIT:
            log(f"GCM exited {quick} times within {QUICK_EXIT} seconds of starting; "
                "the standard frontend takes over")
            return child

        if RESTART_PLEASE.exists():
            # Consumed here: left behind, it would stop the next supervisor from starting.
            RESTART_PLEASE.unlink(missing_ok=True)
            log("Restart requested from the menu")

        terminate_test_session(child)  # anything of the old session still around
        time.sleep(RELAUNCH_PAUSE)
        if STOP.exists() or SHUTDOWN.exists():
            log("Stop requested; GCM is not started again")
            return child

        restarts += 1
        log(f"Starting GCM v3.6 again (restart {restarts})")
        child = launch_frontend(env)
        started = time.monotonic()
        save("v36_persistent_running",
             deployment="persistent",
             session_pid=child.pid,
             restarts=restarts)


def restore(env, child):
    if SHUTDOWN.exists():
        save("system_shutdown")
        log("Service shutdown: stopping v3.6 without restarting v3.4")
        terminate_test_session(child)
        return True

    save("restoring_v34")

    terminate_test_session(child)

    # Re-enable the standard Batocera frontend restart mechanism.
    FLAG.touch()

    if wrapper_pids():
        log("Existing Batocera wrapper detected; waiting for v3.4")
        if wait_for(lambda: bool(v34_pids()), 75):
            save("v34_restored", v34_pids=v34_pids())
            return True

        # Do not create a second wrapper while one is active.
        if wrapper_pids():
            save("recovery_attention_required",
                 reason="Existing wrapper has not restarted v3.4")
            return False

    if v34_pids():
        # Do not launch a duplicate frontend.
        save("recovery_attention_required",
             reason="v3.4 running without its standard wrapper")
        return False

    log("Starting original Batocera frontend wrapper")

    with LOG.open("ab") as output:
        subprocess.Popen(
            ["/usr/bin/emulationstation-standalone"],
            cwd="/userdata",
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    if wait_for(lambda: bool(v34_pids()), 90):
        save("v34_restored", v34_pids=v34_pids())
        return True

    save("recovery_attention_required",
         reason="Original frontend did not appear within 90 seconds")
    return False


def supervise(wait_ready=False):
    child = None
    env = None
    # 61TG: always leave a trace: who started us, and why we stop (signal, crash or normal end).
    log(f"Supervisor {os.getpid()} starting (parent {os.getppid()})"
        + (", safe start: waits for the original frontend to finish loading" if wait_ready else ""))
    try:
        trace = LOG.open("a")
        faulthandler.enable(file=trace, all_threads=True)
    except OSError:
        pass

    def note_signal(number, _frame):
        log(f"Supervisor received signal {signal.Signals(number).name}")
        STOP.touch()

    for number in (signal.SIGHUP, signal.SIGQUIT):
        signal.signal(number, note_signal)

    with LOCK.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("ERROR: Another GCM graphical supervisor is active")
            return 1

        def request_stop(_signal, _frame):
            STOP.touch()

        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)

        try:
            problem = standard_frontend_problem()
            if problem:
                raise RuntimeError(problem)

            if checksum(BIN) != V36_SHA:
                raise RuntimeError("Permanent v3.6 checksum mismatch")
            if not RUNTIME.is_dir():
                raise RuntimeError("GCM v3.6 runtime folder missing")

            # 4.3: /tmp/restart.please is not checked: nothing removes it after a restart of the
            # standard frontend, so it would block GCM until the next boot. A restart in progress
            # is covered by the stable-frontend wait below.
            for path in (SHUTDOWN_PLEASE, REBOOT_PLEASE, SUSPEND_PLEASE):
                if path.exists():
                    raise RuntimeError("Pending system action: " + str(path))

            # During boot the standard Batocera frontend may
            # start and restart before initialization is complete.
            # Require a stable PID and wrapper for 0.5 seconds, checked every 0.1 s
            # (4.2: was 12 seconds at 1 s polls, which delayed GCM at every boot).
            old = []
            stable_pid = None
            stable_since = None

            for waited in range(1800):
                found = v34_pids()

                ready = (
                    len(found) == 1
                    and len(wrapper_pids()) == 1
                    and FLAG.exists()
                )

                if ready:
                    if found[0] != stable_pid:
                        stable_pid = found[0]
                        stable_since = time.monotonic()

                    if time.monotonic() - stable_since >= 0.5:
                        old = found
                        log("Original frontend stable for 0.5 seconds")
                        break
                else:
                    stable_pid = None
                    stable_since = None

                if STOP.exists() or SHUTDOWN.exists():
                    log("Startup cancelled before frontend switch")
                    return 0

                if waited % 300 == 0:
                    log("Waiting for stable original frontend")

                time.sleep(0.1)

            if not old:
                raise RuntimeError(
                    "Original Batocera frontend did not stabilize"
                )

            if wait_ready:
                loaded = wait_until_loaded(old[0])
                if loaded is None:
                    return 0
                old = [loaded]

            env = graphical_environment(old[0])
            STOP.unlink(missing_ok=True)
            SHUTDOWN.unlink(missing_ok=True)

            save("switching_to_v36", original_pid=old[0])

            # Stop the automatic restart loop before ending v3.4.
            FLAG.unlink()
            os.kill(old[0], signal.SIGTERM)

            if not wait_for(
                lambda: not v34_pids() and not wrapper_pids(),
                50,
            ):
                raise RuntimeError(
                    "Original frontend/wrapper did not stop cleanly"
                )

            if STOP.exists():
                log("Startup cancelled before v3.6 started")
                return 0

            log("Launching GCM v3.6")
            env["GCM_V36_RUNTIME_DIR"] = str(RUNTIME)
            env["PYTHONDONTWRITEBYTECODE"] = "1"

            child = launch_frontend(env)

            if child.poll() is not None:
                raise RuntimeError("v3.6 exited during startup")

            save("v36_persistent_running",
                 deployment="persistent",
                 session_pid=child.pid)


            child = keep_frontend_running(env, child)


        except Exception as exc:
            log(f"ERROR: {type(exc).__name__}: {exc}")

        finally:
            if env is not None:
                try:
                    restore(env, child)
                except Exception as exc:
                    save("recovery_attention_required",
                         reason=f"{type(exc).__name__}: {exc}")

    return 0


def start():
    if STATE.exists():
        try:
            old = json.loads(STATE.read_text())
            pid = int(old.get("supervisor_pid", 0))
            if running(pid):
                raise SystemExit(
                    "ERROR: Graphical test supervisor already running"
                )
        except (ValueError, json.JSONDecodeError):
            pass

    with LOG.open("ab") as output:
        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "supervise"],
            cwd="/userdata",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=output,
            start_new_session=True,
        )

    print("GCM v3.6 permanent supervisor started")
    print("Supervisor PID:", child.pid)
    print("Mode: persistent (no timeout)")
    print("Log:", LOG)


def status():
    if not STATE.exists():
        print("No graphical test state found")
        return

    data = json.loads(STATE.read_text())
    print(json.dumps(data, indent=2))
    print("Supervisor alive:",
          running(int(data.get("supervisor_pid", 0))))
    print("Current v3.4 PIDs:", v34_pids())


def stop():
    if not STATE.exists():
        print("No graphical test found")
        return

    data = json.loads(STATE.read_text())
    if not running(int(data.get("supervisor_pid", 0))):
        print("Supervisor not running; no stop request sent")
        return

    STOP.touch()
    print("Stop requested; supervisor will restore v3.4")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "status"

    if action == "start":
        start()
    elif action == "supervise":
        try:
            code = supervise(wait_ready="--wait-ready" in sys.argv[2:])
        except BaseException as exc:
            log(f"Supervisor stopped by {type(exc).__name__}: {exc}")
            raise
        log(f"Supervisor {os.getpid()} finished")
        sys.exit(code)
    elif action == "status":
        status()
    elif action == "stop":
        stop()
    else:
        raise SystemExit("Usage: script.py start|status|stop")
