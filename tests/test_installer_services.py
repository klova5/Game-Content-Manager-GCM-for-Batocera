"""4.3 fixtures: the installer renames the service to GCM, moving "start at boot" over from GCMV36."""
import contextlib, importlib.util, io, os, sys, tempfile
from pathlib import Path
fails = []
def check(n, c):
    print(('PASS ' if c else 'FAIL ') + n, flush=True)
    if not c: fails.append(n)

def scenario(enabled, files):
    t = Path(tempfile.mkdtemp()); calls = t / 'calls'
    services = t / 'root/userdata/system/services'; services.mkdir(parents=True)
    for name, text in files.items():
        (services / name).write_text(text)
    tool = t / 'batocera-services'; tool.write_text('#!/bin/sh\necho "$@" >> "%s"\n' % calls); tool.chmod(0o755)
    get = t / 'batocera-settings-get'; get.write_text('#!/bin/sh\necho "%s"\n' % enabled); get.chmod(0o755)
    os.environ.update(GCM_TARGET_ROOT=str(t / 'root'), GCM_SERVICES_TOOL=str(tool), GCM_SETTINGS_GET=str(get))
    spec = importlib.util.spec_from_file_location('inst', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        m.migrate_services()
    return services, (calls.read_text().splitlines() if calls.exists() else []), out.getvalue()

old = '#!/bin/bash\nROOT=/userdata/system/add-ons/game-content-manager/v36-permanent\nSUP="$ROOT/gcm-v36-permanent-supervisor.py"\n'
old35 = '#!/bin/bash\nSUP=/userdata/system/gcm-native-test/v35/gcm-v35-permanent-supervisor.py\n'
services, calls, out = scenario('sshd GCMV36', {'GCMV36': old, 'GCMV35': old35, 'GCM': '#!/bin/bash\n'})
check('the old GCMV36 and GCMV35 service files are removed', not (services / 'GCMV36').exists() and not (services / 'GCMV35').exists())
check('GCM\'s new service file stays', (services / 'GCM').exists())
check('start at boot moves from GCMV36 to GCM', calls == ['disable GCMV36', 'enable GCM'] and 'moved from GCMV36 to GCM' in out)

services, calls, out = scenario('sshd', {'GCMV36': old})
check('GCM is not set to start at boot when GCMV36 was not', calls == [] and not (services / 'GCMV36').exists())

services, calls, out = scenario('GCMV35', {'GCMV35': old35})
check('an enabled GCMV35 is switched off and removed', calls == ['disable GCMV35'] and not (services / 'GCMV35').exists())

services, calls, out = scenario('', {'GCMV36': '#!/bin/bash\necho someone else\n'})
check('a GCMV36 service that is not GCM\'s is left alone', (services / 'GCMV36').exists())

if fails: raise SystemExit('FAILED: ' + ', '.join(fails))
print('ALL INSTALLER SERVICE FIXTURES PASS')
