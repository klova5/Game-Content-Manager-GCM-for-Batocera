"""Isolated native folder jobs; shared menu wire protocol, original files retained."""
import argparse, contextlib, fcntl, hashlib, importlib.util, json, os, re
import subprocess, sys, time, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
COMMON=ROOT.parent
SYSTEM=Path('/userdata')
PROVIDER_SHA='3b5fbb627ec31ba690e129dfff8b807d5573fc6c1881593ebc112bc45df3841b'
SCHEMA='GCM_NATIVE_FOLDER_JOB_V1'
OPS=('prepare','install','apply','uninstall','enable','disable','recover','scan-fast','scan-deep','scan-both','scan-path')

def module():
 path=ROOT/'gcm-native-folder-actions-beta-v01.py'
 if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=PROVIDER_SHA:raise ValueError('Native action provider changed')
 spec=importlib.util.spec_from_file_location('folder_actions',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def provider(emulator):return module().Provider(emulator,COMMON,SYSTEM)
def safe(p):return module().load('gcm-shared-installed-worker-beta-v01.py').safe(p)
def atom(p,d):return module().load('gcm-shared-installed-worker-beta-v01.py').atom(p,d)
def read(p):return module().read_json(p)
def jobs():return COMMON/'state/beta-native-folder-jobs'
def boot():return Path('/proc/sys/kernel/random/boot_id').read_text().strip()
def owner(pid):
 try:
  parts=Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()
  return None if parts[0]=='Z' else parts[19]
 except (FileNotFoundError,ProcessLookupError):return None

@contextlib.contextmanager
def lock(path,blocking=True):
 path=safe(path);path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
 try:fcntl.flock(fd,fcntl.LOCK_EX if blocking else fcntl.LOCK_EX|fcntl.LOCK_NB);yield
 finally:os.close(fd)

def scope(rom,emulator,kind):
 if kind not in ('update','dlc'):raise ValueError('Content type required')
 p=provider(emulator);identity=p.inventory.identity(rom,emulator,SYSTEM)
 return {'rom':str(safe(Path(rom).absolute())),'emulator':emulator,'kind':kind,'identity':identity,
         'native_root':str(p.inventory.storage(emulator,SYSTEM))}

def key(s):return hashlib.sha256(json.dumps(s,sort_keys=True).encode()).hexdigest()
def index_path(s):return COMMON/'state/beta-native-folder-index'/(key(s)+'.json')
def record_id(token):
 if not re.fullmatch(r'folder:[0-9a-f]{64}',token):raise ValueError('Native prepared item token required')
 return token[7:]

def parse_tokens(raw):
 result=raw.split(',') if raw else []
 if len(result)>32 or len(result)!=len(set(result)):raise ValueError('Up to 32 unique selections required')
 if any(len(t)>16384 or not t for t in result):raise ValueError('Invalid content selection')
 return result

def external(s,token):
 doc=read(index_path(s))
 if doc.get('scope')!=s:raise ValueError('Scan belongs to a stale game/storage binding')
 found=[r for r in doc['candidates'] if r['token']==token]
 if len(found)!=1:raise ValueError('Selection no longer present in native index')
 row=found[0];p=provider(s['emulator'])
 stable=module().stable_binding
 if stable(p.source(s['rom'],row['source'],s['kind']))!=stable(row['binding']):raise ValueError('Selected source binding changed')
 return row

def receipts(s):
 p=provider(s['emulator']);result=[]
 for file in (p.state/'items').glob('*/record.json'):
  r=read(file)
  if r.get('rom')!=s['rom'] or r.get('binding',{}).get('emulator')!=s['emulator'] or r.get('binding',{}).get('content_type')!=s['kind']:continue
  if file!=p.path(r['item_id']):raise ValueError('Native receipt path disagrees')
  result.append(r)
 return result

def inventory(s):
 p=provider(s['emulator']);rows=[];used=set();owned_targets=set()
 for r in receipts(s):
  b=p.valid(r,s['rom']);state=r['state']

  interrupted=False
  for jobfile in jobs().glob('*/state.json'):
   old=read(jobfile)
   if old.get('scope')==s and ('folder:'+r['item_id']) in old.get('recovery_items',old.get('tokens',[])):
    stopped=old['status']!='RUNNING' or not old.get('process_start') or owner(old.get('pid'))!=old['process_start']
    if old.get('recovery_required') or (stopped and old.get('mutation_started') and old['status']!='PASS'):interrupted=True
  if r['pending'] or interrupted:state='RECOVERY_REQUIRED'
  elif state in ('ENABLED','DISABLED'):
   path=Path(b['target']) if state=='ENABLED' else Path(b['native_root'])/'.gcm-disabled-content'/r['item_id']
   if not path.exists() and r['state']=='ENABLED' and r.get('ownership_origin')=='ADOPTED_EXISTING_UPDATE':state='PREPARED'
   elif not p.intact(r):state='ASSESSMENT_REQUIRED'
  if state=='UNINSTALLED':
   if r.get('ownership_origin')!='ADOPTED_EXISTING_UPDATE':continue
   state='PREPARED'
  used.add(b['source_root']);owned_targets.add(b['target'])
  # Existing menu labels do not imply publisher package authentication.
  rows.append({'section':'AVAILABLE','state':state,'label':r.get('adopted_label',Path(b['source_root']).name+' '+str(b['version'])),
               'token':'folder:'+r['item_id']})
 native=p.inventory.inventory(s['rom'],s['emulator'],s['kind'],SYSTEM)
 for row in native['rows']:
  if row['source_root'] not in owned_targets:
   rows.append({'section':'AVAILABLE','state':'REGISTERED_UNVERIFIED',
                'label':Path(row['source_root']).name+' '+str(row['version']),'token':row['token']})
 path=index_path(s)
 if path.exists():
  doc=read(path)
  if doc.get('scope')!=s:raise ValueError('Native index binding changed')
  for row in doc['candidates']:
   if row.get('origin')=='IMPORTED_UNINSTALLED_UPDATE':continue
   if row['source'] in used:continue
   try:external(s,row['token'])
   except (ValueError,OSError):continue
   if row.get('origin')=='RETAINED_UNINSTALLED_UPDATE':
    token=row['restore_token']
    if token not in used:
     count=row.get('restore_count',1)
     label='Retained update '+str(row['binding']['version']) if count==1 else str(count)+' retained updates (restore together)'
     rows.append({'section':'AVAILABLE','state':'RETAINED','label':label,'token':token});used.add(token)
   else:rows.append({'section':'DETECTED','state':'UNVERIFIED','label':Path(row['source']).name,'token':row['token']})
 if len(rows)>100:raise ValueError('More than 100 matching folder items; refine scan roots')
 return rows

def idle(recovery=False):
 for folder in ('global-content-actions','global-uninstall-jobs','global-install-locally-jobs'):
  parent=COMMON/'state'/folder
  for path in list(parent.glob('*/state.json'))+list(parent.glob('*.json')):
   d=read(path)
   if d.get('status')=='RUNNING' or d.get('recovery_required'):raise ValueError('Existing content job active or awaiting recovery')
 p=provider('cemu')
 for path in (p.state/'items').glob('*/record.json'):
  if read(path).get('pending') and not recovery:raise ValueError('Native folder recovery required before other actions')


def validate(s,operation,tokens):
 p=provider(s['emulator'])
 if operation=='prepare':
  if not tokens:raise ValueError('Select detected folders first')
  return [external(s,t) for t in tokens]
 records={('folder:'+r['item_id']):r for r in receipts(s)}
 if operation=='apply':
  if s['kind']!='dlc':raise ValueError('Shared selection Apply is for DLC')
  if any(t not in records for t in tokens):raise ValueError('Unknown available DLC selection')
  plans=[r for r in records.values() if r['state']!='UNINSTALLED']
 else:
  if not tokens:raise ValueError('Select available folders first')
  if any(t not in records for t in tokens):raise ValueError('Unknown available folder token')
  plans=[records[t] for t in tokens]
 targets=set()
 for r in plans:
  p.valid(r,s['rom'])
  if r['pending'] and operation!='recover':raise ValueError('Native item recovery required')
  if operation=='uninstall' and r['state'] not in ('ENABLED','DISABLED'):raise ValueError('Only installed items can be uninstalled')
  if operation!='recover' and r['state'] in ('ENABLED','DISABLED'):
   current=Path(r['binding']['target']) if r['state']=='ENABLED' else Path(r['binding']['native_root'])/'.gcm-disabled-content'/r['item_id']
   missing_adopted=operation=='install' and r['state']=='ENABLED' and r.get('ownership_origin')=='ADOPTED_EXISTING_UPDATE' and not current.exists()
   if not missing_adopted and not p.intact(r):raise ValueError('Owned native files changed before batch')
  desired=operation in ('install','enable') or (operation=='apply' and ('folder:'+r['item_id']) in tokens)
  if desired and not p.overlay(r):
   target=safe(r['binding']['target'])
   if str(target) in targets:raise ValueError('Multiple selected folders claim one native destination')
   targets.add(str(target))
   if target.exists() and r['state']!='ENABLED':raise ValueError('Existing native destination preserved; version replacement is not implemented')
 if s['emulator']=='rpcs3':
  # GCM 5.0: PS3 updates stack in the game folder: install oldest first, remove newest first
  newest=lambda r:(r.get('overlay') or {}).get('sequence',0)
  if operation in ('disable','uninstall'):plans.sort(key=newest,reverse=True)
  elif operation in ('install','enable'):plans.sort(key=lambda r:str(r['binding']['version']))
 return plans

def location(job_id):
 if not re.fullmatch('[0-9a-f]{32}',job_id):raise ValueError('Invalid native job ID')
 return safe(jobs()/job_id/'state.json')

def same_owner(d,c):
 return all(c.get(k)==d.get(k) for k in ('schema','job_id','nonce','pid','process_start','boot_id','scope','operation','tokens'))

def save_owned(d):
 path=location(d['job_id'])
 with lock(path.parent/'.state.lock'):
  current=read(path)
  if not same_owner(d,current) or current['status']!='RUNNING':raise ValueError('Native job progress ownership changed')
  if current.get('cancel_requested'):d['cancel_requested']=True
  d['updated_epoch']=time.time();atom(path,d)

def progress(d,phase,done,total):
 if not 0<=done<=total:raise ValueError('Invalid measured native progress')
 d.update(phase=phase,bytes_complete=done,bytes_total=total,percent=100*done//total if total else -1)
 save_owned(d)

SYSTEM_ALIASES={'rpcs3':('ps3','rpcs3'),'cemu':('wiiu','cemu'),'vita3k':('psvita','vita3k','vita')}

def mounted_storage():
 # Enumerate mounted storage, never recurse into generic /media or /mnt.
 roots=[SYSTEM];seen=set()
 for line in Path('/proc/self/mountinfo').read_text().splitlines():
  left,sep,right=line.partition(' - ')
  fields=left.split();fs=right.split()
  if not sep or len(fields)<5 or not fs:continue
  value=fields[4]
  for old,new in ((r'\040',' '),(r'\011','\t'),(r'\012','\n'),(r'\134','\\')):value=value.replace(old,new)
  p=Path(value)
  if not (value.startswith('/media/') or value.startswith('/mnt/')):continue
  if value=='/mnt/gcm-batocera-build' or value.startswith('/mnt/gcm-batocera-build/'):continue
  if fs[0] in ('proc','sysfs','tmpfs','devtmpfs','overlay','squashfs','cgroup','cgroup2','autofs'):continue
  if fields[2] in seen:continue
  if p.is_dir() and not any(q.is_symlink() for q in (p,*p.parents)):roots.append(p);seen.add(fields[2])
 return roots

def fast_roots_for_mount(mount_path, system):
    """Return likely console-specific roots without walking the whole drive."""
    root = Path(mount_path)
    aliases = SYSTEM_ALIASES.get(system, (system,))
    candidates = []

    # Common Batocera / archive layouts.
    for alias in aliases:
        for rel in (
            Path("roms") / alias,
            Path("batocera-roms") / alias,  # GCM 5.0: ROM folders kept on another drive (as GCM's inspector knows them)
            Path("emulators") / "roms" / alias,
            Path("emulators") / alias,
            Path("games") / alias,
            Path("Games") / alias,
            Path(alias),
        ):
            candidates.append(root / rel)

    # Batocera's persistent ROM tree is especially common.
    if str(root) == "/userdata":
        for alias in aliases:
            candidates.append(root / "roms" / alias)

    # Shallow name discovery catches folders such as /userdata/switch DLC updates
    # without recursing into the drive.  Limit this to the root and a few common
    # container directories so it stays effectively instant.
    shallow_parents = [root]
    for rel in ("emulators", "games", "Games", "backups", "Backup", "downloads", "Downloads"):
        p = root / rel
        if p.is_dir():
            shallow_parents.append(p)
    needles = tuple(a.lower() for a in aliases)
    for parent in shallow_parents:
        try:
            with os.scandir(parent) as it:
                for ent in it:
                    try:
                        if not ent.is_dir(follow_symlinks=False):
                            continue
                    except OSError:
                        continue
                    low = ent.name.lower()
                    if any(n in low for n in needles):
                        candidates.append(Path(ent.path))
        except OSError:
            pass

    # Remove nonexistent and duplicate roots, then remove roots nested beneath
    # another chosen root.
    existing = []
    for p in candidates:
        if p.is_dir() and not any(q.is_symlink() for q in (p,*p.parents)):
            try:
                existing.append(Path(p.resolve()))
            except Exception:
                pass
    uniq = []
    for p in sorted(set(existing), key=lambda x: (len(str(x)), str(x))):
        ps = str(p)
        if any(ps.startswith(str(q).rstrip("/") + "/") for q in uniq):
            continue
        uniq.append(p)
    return uniq

def scan_roots(s):
 return mounted_storage()

def drive_rows(paths):
 """GCM 5.0: the drives DEEP SCAN can be limited to: DRIVE<TAB>hex(path)<TAB>shown name."""
 import shutil as _sh
 dev={}
 try:
  for line in open('/proc/self/mounts'):
   f=line.split()
   if len(f)>1:dev[f[1].replace('\\040',' ')]=f[0]
 except OSError:pass
 label={}
 try:
  for e in os.scandir('/dev/disk/by-label'):label[os.path.realpath(e.path)]=e.name.replace('\\x20',' ')
 except OSError:pass
 rows=[]
 for p in paths:
  p=str(p);name=label.get(os.path.realpath(dev.get(p,'')),'')
  try:u=_sh.disk_usage(p);size='%.0f GB free of %.0f GB'%(u.free/1e9,u.total/1e9)
  except OSError:size=''
  shown=p+('  ('+name+')' if name else '')+('  '+size if size else '')
  rows.append('DRIVE\t'+p.encode('utf-8').hex()+'\t'+''.join(c if ord(c)>=32 else ' ' for c in shown))
 return rows

# GCM 5.0 MANUAL SCAN: the file types each console's updates come in (None: every file; empty: folders only)
SWITCH_TYPES=('.nsp','.nsz')  # the Switch scanner reads XCI only when GCM_SWITCH_SCAN_XCI is on
BROWSE_TYPES={'rpcs3':('.pkg',),'cemu':(),'vita3k':(),'azahar':('.cia',),'xenia':None,'lichii':('.nup',),'lichii-366':('.nup',)}
HIDDEN_USERDATA=('system','saves','screenshots','music','bios','cheats')

def browse_rows(emulator,raw):
 """MANUAL SCAN's file browser: DIR/FILE<TAB>hex(path)<TAB>name[<TAB>size] for one folder of a mounted drive."""
 folder=Path(bytes.fromhex(raw).decode('utf-8'))
 if not folder.is_absolute() or '..' in folder.parts:raise ValueError('Invalid folder')
 drives=[Path(m) for m in mounted_storage()]
 if not any(folder==m or m in folder.parents for m in drives):raise ValueError('Not on a mounted drive: '+str(folder))
 if folder.is_symlink() or not folder.is_dir():raise ValueError('Folder not found: '+str(folder))
 types=BROWSE_TYPES.get(emulator,SWITCH_TYPES);dirs=[];files=[]
 with os.scandir(folder) as it:
  for e in it:
   if e.name.startswith('.') or e.is_symlink():continue
   if folder==SYSTEM and e.name in HIDDEN_USERDATA:continue
   try:
    if e.is_dir():dirs.append(e)
    elif e.is_file() and (types is None or e.name.lower().endswith(types)):files.append(e)
   except OSError:continue
 rows=[]
 for e in sorted(dirs,key=lambda e:e.name.lower()):rows.append('DIR\t'+e.path.encode('utf-8').hex()+'\t'+clean(e.name))
 for e in sorted(files,key=lambda e:e.name.lower()):
  try:size=e.stat().st_size
  except OSError:size=0
  shown='%.1f GB'%(size/1e9) if size>=1e9 else '%.0f MB'%(size/1e6) if size>=1e6 else '%d KB'%max(1,size//1000)
  rows.append('FILE\t'+e.path.encode('utf-8').hex()+'\t'+clean(e.name)+'\t'+shown)
 return rows

def manual_targets(tokens):
 """MANUAL SCAN: the file or folder picked in the browser (tokens path:<hex path>)."""
 out=[Path(bytes.fromhex(t[5:]).decode('utf-8')) for t in tokens or [] if t.startswith('path:')]
 if not out or any(not p.is_absolute() or '..' in p.parts for p in out):raise ValueError('Choose a file or folder to scan')
 return out

def selected_drives(tokens):
 """GCM 5.0: drives picked for DEEP SCAN (tokens drive:<hex path>); None = no choice made (all drives)."""
 picked={bytes.fromhex(t[6:]).decode('utf-8') for t in tokens or [] if t.startswith('drive:')}
 return picked or None

def scan_plan(s,operation,roots,drives=None):
 modes=('fast','deep') if operation=='scan-both' else (operation[5:],)
 for mode in modes:
  chosen=[]
  for mount in roots:
   if mode=='deep' and drives is not None and str(mount) not in drives:continue
   for p in (fast_roots_for_mount(mount,s['emulator']) if mode=='fast' else [mount]):
    if p not in chosen:chosen.append(p)
  for p in chosen:yield mode,p

def retained_scan_candidates(s,p):
 # Recovery storage is never traversed as ordinary external storage. Only exact,
 # game-bound completed uninstall journals may nominate retained content.
 folder=COMMON/'state/global-update-uninstall/transactions'
 for journal in sorted(folder.glob('*.json')):
  d=read(p.worker.safe(journal));meta=d.get('metadata',{})
  if d.get('schema')!='GCM_CONTENT_REMOVAL_TRANSACTION_V1' or d.get('status')!='COMPLETE' or meta.get('rom')!=s['rom'] or meta.get('emulator')!=s['emulator']:continue
  for move in d.get('moves',[]):
   original=p.worker.safe(move['source']);q=p.worker.safe(move['quarantine'])
   if original.exists() or not q.is_dir():continue
   if not p.tx.matches(p.tx.snapshot(q),move['snapshot'],renamed=True):raise ValueError('Retained update changed; recovery review required')
   candidates=[q]
   if original.parent==p.state/'prepared':
    for count,child in enumerate(q.iterdir()):
     if count>=100:raise ValueError('Oversized retained preparation directory')
     if child.is_dir() and not child.is_symlink():candidates.append(child/'files')
   for candidate in candidates:
    if not candidate.is_dir():continue
    try:binding=p.source(s['rom'],candidate,s['kind'])
    except (ValueError,OSError):continue
    yield candidate,binding,'restore:'+journal.stem,len(meta.get('tokens',[]))

class ManualNothingFound(ValueError):
 """MANUAL SCAN found nothing usable in the picked file or folder; the message says why."""

def scan(d):
 s=d['scope'];p=provider(s['emulator']);roots=scan_roots(s);found={};visited=0;seen=set();partial=[];completed_fast=[]
 base_identity=p.inventory.identity(s['rom'],s['emulator'],SYSTEM)
 original_identity=p.inventory.identity
 p.inventory.identity=lambda rom,emulator,system_root: base_identity if str(rom)==s['rom'] and emulator==s['emulator'] else original_identity(rom,emulator,system_root)
 def problem(error):partial.append(str(error)[:240])
 manual=d['operation']=='scan-path';rejected=[]
 plan=[('manual',t) for t in manual_targets(d.get('tokens'))] if manual else scan_plan(s,d['operation'],roots,selected_drives(d.get('tokens')))
 for mode,top in plan:
  if not top.exists():
   if manual:rejected.append('Not found: '+str(top))
   continue
  p.worker.safe(top)
  warnings_before=len(partial);found_before=len(found)
  single=top.is_file()
  d['phase']=mode.upper()+' SCAN '+str(top);save_owned(d)
  walker=[(str(top.parent),[],[top.name])] if single else os.walk(top,followlinks=False,onerror=problem)
  for directory,dirs,files in walker:
   visited+=1
   if visited>200000:partial.append('Directory limit reached');break
   path=p.worker.safe(directory)
   job_path=p.worker.safe(location(d['job_id']))
   if job_path.stat().st_size>32*1024*1024:raise ValueError('Oversized native job record')
   if json.loads(job_path.read_text()).get('cancel_requested'):raise InterruptedError('Scan cancelled; previous index preserved')
   dirs[:]=[n for n in sorted(dirs) if not n.startswith('.') and not (path/n).is_symlink()
    and not (top==SYSTEM and path==SYSTEM and n in ('system','saves','screenshots','music','bios','cheats'))]
   depth=0 if single else len(path.relative_to(top).parts)
   if mode=='deep' and path in completed_fast:dirs[:]=[];continue
   if depth>=32:dirs[:]=[];partial.append('Scan depth limit reached')
   source=None
   if single:pass
   elif s['emulator']=='cemu' and path.name=='meta' and 'meta.xml' in files:source=path.parent
   elif s['emulator']=='vita3k' and path.name=='sce_sys' and 'param.sfo' in files:source=path.parent
   elif s['emulator']=='rpcs3' and 'PARAM.SFO' in files:source=path
   if s['emulator']=='rpcs3' and s['kind']=='update':
    # GCM 5.0: PS3 update packages (.pkg) for this game
    for name in files:
     f=path/name
     if not name.lower().endswith('.pkg') or str(f) in seen or f.is_symlink():continue
     seen.add(str(f))
     try:
      with open(f,'rb') as h:head=h.read(0x60)
      if head[:4]!=b'\x7fPKG':raise ValueError('not a PS3 package')
      other=head[0x37:0x40].decode('ascii','replace')
      if other!=base_identity['application_id']:raise ValueError('this package is for %s, not %s'%(other,base_identity['application_id']))
      b=p.source(s['rom'],f,s['kind'])
     except (ValueError,OSError,UnicodeError) as exc:
      if single:rejected.append(name+': '+str(exc))
      continue
     token='external:'+hashlib.sha256(json.dumps(b,sort_keys=True).encode()).hexdigest()
     found[token]={'token':token,'source':str(f),'binding':b}
     if len(found)>100:raise ValueError('More than 100 matching updates; previous index preserved')
   if source is not None and str(source) not in seen:
    seen.add(str(source))
    try:b=p.source(s['rom'],source,s['kind'])
    except (ValueError,OSError):b=None
    if b is not None:
     token='external:'+hashlib.sha256(json.dumps(b,sort_keys=True).encode()).hexdigest()
     found[token]={'token':token,'source':str(source),'binding':b}
     if len(found)>100:raise ValueError('More than 100 matching folders; previous index preserved')
   if source is not None and path.name in ('meta','sce_sys'):dirs[:]=[]
   if visited%50==0:progress(d,mode.upper()+' SCAN '+str(top),0,0)
  if mode=='fast' and len(partial)==warnings_before:completed_fast.append(top)
  if manual and len(found)==found_before and not any(r.startswith(top.name+': ') for r in rejected):
   rejected.append('No %s for this game in %s'%('update' if s['kind']=='update' else 'DLC',top))
  if visited>200000:break
 if s['kind']=='update':
  for candidate,binding,restore_token,restore_count in retained_scan_candidates(s,p):
   if str(candidate) in seen:continue
   seen.add(str(candidate))
   token='external:'+hashlib.sha256(json.dumps(binding,sort_keys=True).encode()).hexdigest()
   found[token]={'token':token,'source':str(candidate),'binding':binding,'origin':'RETAINED_UNINSTALLED_UPDATE','restore_token':restore_token,'restore_count':restore_count}
   if len(found)>100:raise ValueError('More than 100 matching folders; previous index preserved')
 if s['kind']=='update':
  for record in receipts(s):
   if record.get('ownership_origin')!='ADOPTED_EXISTING_UPDATE' or (record['state']!='UNINSTALLED' and not (record['state']=='ENABLED' and not Path(record['binding']['target']).exists())):continue
   binding=p.valid(record,s['rom']);candidate=p.worker.safe(record['prepared_root'])
   token='imported:'+record['item_id']
   found[token]={'token':token,'source':str(candidate),'binding':binding,'origin':'IMPORTED_UNINSTALLED_UPDATE','managed_token':'folder:'+record['item_id']}
   if len(found)>100:raise ValueError('More than 100 matching folders; previous index preserved')
 if manual:
  # MANUAL SCAN adds to the last scan's results instead of replacing them
  if not any(str(c['source'])==str(t) or str(c['source']).startswith(str(t).rstrip('/')+'/') for t in manual_targets(d.get('tokens')) for c in found.values()):
   raise ManualNothingFound('; '.join(rejected)[:1000] or 'Nothing found')
  try:
   old=read(index_path(s))
   if old.get('scope')==s:
    # GCM 5.0: earlier results whose file or folder has gone (uninstalled, moved, deleted) are dropped;
    # retained/imported entries are rebuilt by every scan, so old ones are never carried over
    for c in old.get('candidates',[]):
     if c.get('origin') or not Path(c.get('source') or '/nonexistent').exists():continue
     found.setdefault(c['token'],c)
  except Exception:pass  # no earlier results
 if scope(s['rom'],s['emulator'],s['kind'])!=s:raise ValueError('Game/storage changed during scan')
 atom(index_path(s),{'scope':s,'candidates':list(found.values()),'directories':visited,'partial':partial,'created_epoch':time.time()})
 d.update(scan_directories=visited,scan_matches=len(found),scan_warnings=partial)


def worker(job_id):
 path=location(job_id)
 with lock(COMMON/'state/global-content-actions/.start.lock'):
  d=read(path)
  if not d.get('process_start') or d['pid']!=os.getpid() or d['process_start']!=owner(os.getpid()) or d['boot_id']!=boot() or d['status']!='RUNNING':raise ValueError('Native worker ownership changed')
  try:
   idle(d['operation']=='recover')
   s=d['scope'];p=provider(s['emulator']);p.require_stopped()
   if scope(s['rom'],s['emulator'],s['kind'])!=s:raise ValueError('Job binding changed before execution')
   if d['operation'].startswith('scan-'):scan(d)
   else:
    plans=validate(s,d['operation'],d['tokens']);d['total']=len(plans)
    d['recovery_items']=['folder:'+r['item_id'] for r in plans if 'item_id' in r];save_owned(d)
    # Preflight every selected item before the first mutation. Each provider move is journaled.
    for item in plans:
     p.require_stopped();operation=d['operation']
     d['label']=Path(item['source']).name if operation=='prepare' else Path(item['binding']['source_root']).name
     d['percent']=-1;d['phase']='APPLYING CHANGES' if operation=='apply' else operation.upper();save_owned(d)
     cb=lambda phase,done,total:progress(d,phase,done,total)
     if operation=='prepare':p._prepare(s['rom'],item['source'],s['kind'],cb)
     else:
      identifier=item['item_id'];d['mutation_started']=True;save_owned(d)
      if operation=='install':p._install(s['rom'],identifier,cb)
      elif operation=='recover':p._recover(s['rom'],identifier)
      elif operation=='apply':
       desired=('folder:'+identifier) in d['tokens']
       if desired:p._install(s['rom'],identifier,cb)
       elif item['state']=='ENABLED':p._move(s['rom'],identifier,'disable')
      else:p._move(s['rom'],identifier,operation)
     d['complete']+=1;save_owned(d)
   if d['operation']=='recover':
    for oldpath in jobs().glob('*/state.json'):
     prior=read(oldpath)
     if prior['job_id']==job_id:continue
     if prior.get('scope')==s and set(prior.get('recovery_items',prior.get('tokens',[]))).issubset(set(d['tokens'])):
      if prior['status']=='RUNNING' and prior.get('process_start') and owner(prior.get('pid'))==prior['process_start']:continue
      prior.update(status='ERROR',phase='RECOVERY ASSESSED',recovery_required=False,mutation_started=False)
      atom(oldpath,prior)
   warnings=d.get('scan_warnings',[])
   d.update(status='PARTIAL' if warnings else 'PASS',phase='SCAN INCOMPLETE' if warnings else 'COMPLETE',percent=100,
            error='; '.join(warnings[:4])[:1200] if warnings else '')
  except Exception as exc:
   pending=any(read(f).get('pending') for f in (provider(d['scope']['emulator']).state/'items').glob('*/record.json'))
   if isinstance(exc,ManualNothingFound):d.update(status='ERROR',phase='NOTHING FOUND',error=str(exc)[:1200],recovery_required=False)
   else:d.update(status='ERROR',phase='CANCELLED' if isinstance(exc,InterruptedError) else 'STOPPED',error=(str(exc)+'; '+str(d['complete'])+'/'+str(d['total'])+' items completed')[:1200],recovery_required=bool(pending or d.get('mutation_started')))
  save_owned(d)
 return 0 if d['status']=='PASS' else 1

def start(s,operation,tokens,confirmed):
 if not confirmed:raise ValueError('Explicit action confirmation required')
 if operation not in OPS:raise ValueError('Unsupported native folder action')
 with lock(COMMON/'state/global-content-actions/.start.lock',blocking=False):
  idle(operation=='recover')
  for path in jobs().glob('*/state.json'):
   old=read(path)
   if old['status']=='RUNNING' and old['boot_id']==boot() and owner(old.get('pid'))==old.get('process_start') and old.get('process_start') is not None:raise ValueError('Native folder job already active')
   if (old.get('recovery_required') or (old['status']=='RUNNING' and old.get('mutation_started'))) and operation!='recover':raise ValueError('Native job requires recovery assessment')
  if not operation.startswith('scan-'):validate(s,operation,tokens)
  job_id=uuid.uuid4().hex;path=location(job_id);path.parent.mkdir(mode=0o700,parents=True)
  d={'schema':SCHEMA,'job_id':job_id,'nonce':uuid.uuid4().hex,'scope':s,'operation':operation,'tokens':tokens,
     'boot_id':boot(),'pid':None,'process_start':None,'status':'RUNNING','phase':'QUEUED','label':'',
     'total':len(tokens),'complete':0,'percent':-1,'error':'','recovery_required':False,
     'created_epoch':time.time(),'mutation_started':False}
  atom(path,d)
  try:
   child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'worker','--job-id',job_id],
      stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
   d.update(pid=child.pid,process_start=owner(child.pid))
   if not d['process_start']:raise ValueError('Cannot establish worker process ownership')
   atom(path,d)
  except Exception as exc:
   d.update(status='ERROR',error=str(exc));atom(path,d);raise
 return d

def status(s,operation,job_id=None,selected=None):
 if job_id:d=read(location(job_id))
 else:
  found=[read(p) for p in jobs().glob('*/state.json')]
  found=[d for d in found if d.get('scope')==s and (d.get('operation')==operation or (operation=='scan' and d.get('operation','').startswith('scan-'))) and (selected is None or d.get('tokens')==selected)]
  if not found:return None
  d=max(found,key=lambda x:x['created_epoch'])
 if d.get('schema')!=SCHEMA or (s is not None and d['scope']!=s):raise ValueError('Native job scope mismatch')
 if d['status']=='RUNNING' and (d['boot_id']!=boot() or not d.get('process_start') or owner(d['pid'])!=d['process_start']):
  # Status is observational: preserve durable evidence and report interruption.
  d=dict(d,status='ERROR',phase='INTERRUPTED',error='Worker interrupted; inspect retained receipts',recovery_required=d['mutation_started'])
 return d

def clean(v):return ''.join(c if ord(c)>=32 and ord(c)!=127 else ' ' for c in str(v))[:1200]
def emit(d,wire='BATCH'):
 if d is None:print(wire+'\tSTATUS\tNOT_STARTED');return
 fields={'OPERATION':d['operation'],'ELAPSED_SECONDS':int(time.time()-d['created_epoch']),'STATUS':d['status'],'ID':d['job_id'],'JOB_ID':d['job_id'],'PHASE':d['phase'],'LABEL':d['label'],
  'TOTAL':d['total'],'COMPLETE':d['complete'],'PERCENT':d['percent'],'ERROR':d['error'],
  'RECOVERY_REQUIRED':'YES' if d['recovery_required'] else 'NO'}
 if wire=='INSTALL':fields['STATUS']='INSTALLED' if d['status']=='PASS' else d['status']
 for k,v in fields.items():print(wire+'\t'+k+'\t'+clean(v))
 if d['error']:print('BATCH\tFAILURE\tNative folder action\t'+clean(d['error']))

def menu(args):
 s=scope(args.rom,args.emulator,args.type)
 if args.mode=='list':
  for row in inventory(s):
   state=row['state']
   if state=='PREPARED':state='DISABLED' if args.type=='dlc' else 'FOLDER_PREPARED'
   elif args.type=='update':state={'ENABLED':'ACTIVE','DISABLED':'INSTALLED'}.get(state,state)
   print('\t'.join(('ROW',row['section'],state,clean(row['label']),row['token'])))
 elif args.mode=='summary':
  result=[]
  for kind in ('update','dlc'):
   rows=inventory(scope(args.rom,args.emulator,kind));result.append(str(sum(r['state']=='ENABLED' for r in rows))+' ACTIVE')
  print('SUMMARY\t'+'\t'.join(result))
 elif args.mode=='capabilities':
  print('CAPABILITY\tCOMMIT_AVAILABLE_DLC\t'+str(int(args.emulator!='rpcs3')))
  print('CAPABILITY\tSELECT_UPDATE\t1')
 elif args.mode=='select-update':
  d=start(s,'enable',parse_tokens(args.token),args.confirm)
  while d['status']=='RUNNING':
   time.sleep(0.2);d=status(s,'enable',d['job_id'])
  if d['status']!='PASS':raise ValueError(d['error'])
  print('OK\tCONFIGURED_UPDATE_SELECTED')
 elif args.mode=='install-job':
  d=start(s,'install',parse_tokens(args.token),True) if args.action=='start' else status(s,'install',selected=parse_tokens(args.token))
  emit(d,'INSTALL')
 else:raise ValueError('Unsupported native folder menu operation')

def main():
 p=argparse.ArgumentParser();p.add_argument('action',nargs='?',choices=('start','status','worker','cancel','capabilities','drives','browse'))
 p.add_argument('--rom');p.add_argument('--emulator');p.add_argument('--path');p.add_argument('--type',choices=('update','dlc'),default='update')
 p.add_argument('--mode');p.add_argument('--operation',choices=OPS+('scan',));p.add_argument('--tokens',default='');p.add_argument('--token',default='')
 p.add_argument('--action',dest='menu_action');p.add_argument('--job-id');p.add_argument('--confirm',action='store_true');p.add_argument('--wire',default='BATCH',choices=('BATCH','ACTION','INSTALL'))
 args=p.parse_args()
 if args.action=='worker':return worker(args.job_id)
 if args.action=='drives':print('\n'.join(drive_rows(mounted_storage())));return
 if args.action=='browse':print('\n'.join(browse_rows(args.emulator or '',args.path or '')) or 'EMPTY');return
 if args.mode:
  args.action=args.menu_action;menu(args);return
 if args.action=='capabilities':print('CAPABILITY\tUNINSTALL_DLC\t'+str(int(args.emulator in ('cemu','vita3k'))));return
 s=scope(args.rom,args.emulator,args.type) if args.rom else None
 if args.action=='start':emit(start(s,args.operation,parse_tokens(args.tokens),args.confirm),args.wire)
 elif args.action=='status':emit(status(s,args.operation,args.job_id,parse_tokens(args.tokens) if args.tokens else None),args.wire)
 elif args.action=='cancel':
  path=location(args.job_id)
  with lock(path.parent/'.state.lock'):
   d=read(path)
   if not d['operation'].startswith('scan-') or d['status']!='RUNNING':raise ValueError('Only running scans can be cancelled')
   d['cancel_requested']=True;atom(path,d)
  emit(d,args.wire)
 else:raise ValueError('Native folder command required')
if __name__=='__main__':
 try:sys.exit(main())
 except Exception as exc:print('ERROR\t'+clean(exc));sys.exit(1)
