"""Source-bound native folder lifecycle for Cemu, Vita and PS3 disc updates.

Prepared source trees are copied/read-back verified. This does not authenticate
packages or decrypt containers. Only roots installed by this provider may be
renamed for enable/disable or uninstall. Originals and quarantine are retained.
"""
import hashlib,importlib.util,json,os,uuid,fcntl,shutil
import re as _re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PINS={'gcm-beta-filesystem-space-v01.py': 'd5bc6f049146f9262f2c1f9e4648a86ea0341f6ded160cca31e3d9dd5b368a21', 'gcm-beta-installed-tree-copy-v01.py': 'dd5026ddbf58cd2cf2f8aa91db6ccf1d0a7d94daef271e049f7240db14296d40', 'gcm-wiiu-title-metadata-v02.py': 'c25b772bd748f31b4cfd31dcd5f907b0a97ce0f403cb2e051bd02f7c26b94a2f', 'gcm-xml-archive-metadata.py': '9bf2c8eaf948d0b646ead790f429efa5faf279577f737e868415c417543790e2', 'gcm-beta-rename-transaction-v01.py': '1ee99982bc125d9a39309640cd3281015dfbf4db6826b7790ed9aab1318d9eec', 'gcm-shared-installed-worker-beta-v01.py': '1d51640ca1e38d2382a3748f654b376778fc219d1d987e2c31619f6fac3a7b2b', 'gcm-sfo-metadata.py': '282a3d70dcac1ba554ede4b588910dd437b2a9b5bf236d9c8e3734786e524b41', 'gcm-native-folder-inventory-beta-v01.py': 'bdae591705d77a753a973fa2ae7abe9b34f6c410da4139a54af37f0498a3d82d', 'gcm-ps3-pkg-v01.py': 'f11f99e9e747b5cf67b41f2c87698f9754d7332cbe3f26776a1743019ae911ad'}

def load(name):
 p=ROOT/name
 if any(v.is_symlink() for v in (p,*p.parents)) or hashlib.sha256(p.read_bytes()).hexdigest()!=PINS[name]:raise ValueError('Native action dependency changed: '+name)
 s=importlib.util.spec_from_file_location('actions_'+p.stem,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def read_json(path):
 p=load('gcm-shared-installed-worker-beta-v01.py').safe(path)
 if p.stat().st_size>32*1024*1024:raise ValueError('Oversized native action record')
 return json.loads(p.read_text())

def stable_binding(value, key=None):
 """Binding view that survives a drive move or remount.
 Device, inode and change time always change when files move to another drive;
 size, modification time, metadata hashes and all other fields still must match."""
 if isinstance(value, dict):return {k:stable_binding(v,k) for k,v in value.items()}
 if isinstance(value, (list, tuple)):
  if key=='stat_identity' and len(value)==5 and all(isinstance(v,int) for v in value):return [value[2],value[3]]
  return [stable_binding(v) for v in value]
 return value

class Provider:
 def __init__(self,emulator,common=Path('/userdata/system/gcm-native-test/step61-common-content'),system_root=Path('/userdata')):
  if emulator not in ('cemu','vita3k','rpcs3'):raise ValueError('Native folder action adapter unavailable')
  self.emulator=emulator;self.common=Path(common);self.system_root=Path(system_root)
  self.inventory=load('gcm-native-folder-inventory-beta-v01.py');self.worker=load('gcm-shared-installed-worker-beta-v01.py')
  self.copy=load('gcm-beta-installed-tree-copy-v01.py');self.tx=load('gcm-beta-rename-transaction-v01.py')
  self.state=self.worker.safe(self.common/'state/beta-native-folder-actions')

 def locked(self,fn,*args,**kwargs):
  lock=self.worker.safe(self.common/'state/global-content-actions/.start.lock');lock.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
  try:
   fcntl.flock(fd,fcntl.LOCK_EX)
   # Historical backups do not represent live jobs.
   for folder in ('global-content-actions','global-uninstall-jobs','global-install-locally-jobs'):
    for p in (self.common/'state'/folder).glob('*/state.json'):
     d=read_json(p)
     if d.get('status')=='RUNNING' or d.get('recovery_required') is True:raise ValueError('Content action running or requires recovery assessment')
   recovering = fn.__name__ == '_recover'
   recovering_id = args[1] if recovering else None
   for receipt in (self.state/'items').glob('*/record.json'):
    prior=read_json(receipt)
    if prior.get('pending') and not (recovering and prior.get('item_id')==recovering_id):
     raise ValueError('Pending native transaction requires recovery: '+str(prior.get('item_id')))
   self.require_stopped()
   return fn(*args,**kwargs)
  finally:os.close(fd)

 def require_stopped(self):
  # Refuse content mutations while a native emulator can still use the storage.
  names={'cemu','rpcs3','vita3k'}
  for entry in Path('/proc').iterdir():
   if not entry.name.isdigit():continue
   try:
    words=(entry/'cmdline').read_bytes().split(b'\0')[:1]
    words.append((entry/'comm').read_bytes().strip())
   except FileNotFoundError:continue
   except PermissionError:raise ValueError('Cannot assess running emulator processes')
   if any(Path(w.decode('utf-8','replace')).name.lower() in names for w in words if w):
    raise ValueError('Stop Cemu, RPCS3 and Vita3K before native folder actions')

 def source(self,rom,source,kind):
  root=self.worker.safe(Path(source).absolute());base=self.inventory.identity(rom,self.emulator,self.system_root)
  if kind not in ('update','dlc'):raise ValueError('Update or DLC required')
  native=self.inventory.storage(self.emulator,self.system_root);title=base['application_id']
  if self.emulator=='rpcs3' and root.is_file():
   # GCM 5.0: a PS3 update package (.pkg), read like RPCS3's own package installer
   if kind!='update':raise ValueError('PS3 packages are supported for updates only')
   info=load('gcm-ps3-pkg-v01.py').update_info(root,self.inventory.load('gcm-sfo-metadata.py').parse);f=info['fields']
   if info['title_id']!=title or f.get('TITLE_ID')!=title:raise ValueError('Package belongs to another game')
   if info['install_dir'] not in (None,title):raise ValueError('Package installs into another game folder')
   if f.get('CATEGORY')!='GD':raise ValueError('PS3 package is not a game update')
   version=f.get('APP_VER','');old=base['metadata']['fields'].get('APP_VER','')
   if not _re.fullmatch(r'[0-9]{2}\.[0-9]{2}',version) or not _re.fullmatch(r'[0-9]{2}\.[0-9]{2}',old) or version<=old:raise ValueError('Newer internal PS3 update version required')
   meta={'package':{k:info[k] for k in ('content_id','install_dir','content_type','stat_identity','entries','param_sfo_sha256')},'fields':f}
   content_id=info['content_id'];target=native/'game'/title
  elif self.emulator=='cemu':
   meta=self.inventory.load('gcm-wiiu-title-metadata-v02.py').read(root/'meta/meta.xml')
   if meta['application_id']!=title or meta['content_type']!=kind:raise ValueError('Cemu content does not match selected game/type')
   target=native/'usr/title'/meta['title_id'][:8].lower()/meta['title_id'][8:].lower()
   content_id=meta['title_id'];version=str(meta['internal_version'])
  else:
   path=root/('sce_sys/param.sfo' if self.emulator=='vita3k' else 'PARAM.SFO')
   meta=self.inventory.load('gcm-sfo-metadata.py').read(self.worker.safe(path));f=meta['fields']
   if f.get('TITLE_ID')!=title:raise ValueError('Content belongs to another game')
   version=f.get('APP_VER','');content_id=f.get('CONTENT_ID',title)
   import re
   if self.emulator=='rpcs3':
    if kind!='update' or f.get('CATEGORY')!='GD':raise ValueError('PS3 folder adapter supports disc updates only')
    old=base['metadata']['fields'].get('APP_VER','')
    if not re.fullmatch(r'[0-9]{2}\.[0-9]{2}',version) or not re.fullmatch(r'[0-9]{2}\.[0-9]{2}',old) or version<=old:raise ValueError('Newer internal PS3 update version required')
    target=native/'game'/title
   else:
    if f.get('CATEGORY')!=('gp' if kind=='update' else 'ac'):raise ValueError('Vita internal content category disagrees')
    if content_id!=title and not re.fullmatch(r'[A-Z]{2}[0-9]{4}-'+title+r'_[0-9]{2}-[A-Z0-9]{16}',content_id):raise ValueError('Vita content ID disagrees')
    if kind=='dlc' and content_id==title:raise ValueError('Vita DLC entitlement required')
    target=native/'ux0'/('patch' if kind=='update' else 'addcont')/title
    if kind=='dlc':target=target/content_id[-16:]
  target=self.worker.safe(target)
  for protected in (root,self.state,Path(rom).absolute()):
   if target==protected or target in protected.parents or protected in target.parents:
    raise ValueError('Native destination overlaps source, selected game or managed evidence')
  b={'schema':'GCM_EXISTING_CONTENT_BINDING_V1','emulator':self.emulator,'application_id':title,'content_type':kind,
     'game_relationship_verified':True,'source_root':str(root),'content_id':content_id,'version':version,
     'identity_evidence':{'base':base['metadata'],'content':meta},'native_root':str(native),'target':str(self.worker.safe(target))}
  return b

 def source_state(self,path):
  # GCM 5.0: a PS3 package is one file; folders keep their tree snapshot
  path=self.worker.safe(Path(path))
  if path.is_file():return {'package':self.worker.ident(path)}
  return self.worker.snapshot(path)

 def overlay(self,record):
  # GCM 5.0: PS3 updates are installed on top of the game folder (as RPCS3 does), with every replaced file kept
  if record.get('overlay') or record.get('install_mode')=='overlay':return True
  # items GCM prepared before 5.0 and never installed also install on top of the game folder now
  return self.emulator=='rpcs3' and record.get('state') in ('PREPARED','UNINSTALLED')

 def intact(self,record):
  """Are the files GCM installed for this item still as it left them?"""
  if record.get('overlay'):
   target=self.worker.safe(record['binding']['target'])
   try:return all(self.worker.ident(target/rel)==value for rel,value in record['overlay']['written'].items())
   except (OSError,ValueError):return False
  if record['state']=='DISABLED' and self.overlay(record):return True
  path=Path(record['binding']['target']) if record['state']=='ENABLED' else Path(record['binding']['native_root'])/'.gcm-disabled-content'/record['item_id']
  try:return self.worker.snapshot(path)==record['native_snapshot']
  except (OSError,ValueError):return False

 def overlay_records(self,target):
  result=[]
  for path in (self.state/'items').glob('*/record.json'):
   r=read_json(path)
   if r.get('binding',{}).get('target')==str(target):result.append(r)
  return result

 def _copy_file(self,source,dest,expected=None):
  tmp=dest.with_name('.gcm-new-'+dest.name)
  if tmp.exists():tmp.unlink()
  digest=hashlib.sha256()
  with open(source,'rb') as src,open(tmp,'xb') as out:
   while True:
    block=src.read(4*1024*1024)
    if not block:break
    out.write(block);digest.update(block)
   out.flush();os.fsync(out.fileno())
  if expected and digest.hexdigest()!=expected:
   tmp.unlink();raise ValueError('Prepared update file changed: '+dest.name)
  os.chmod(tmp,0o644);os.replace(tmp,dest)

 def _overlay_undo(self,target,plan,backup):
  for rel in plan['replace']:
   saved=backup/rel
   if saved.is_file():self._copy_file(saved,target/rel)
  for rel in plan['create']:
   for leftover in (target/rel,(target/rel).with_name('.gcm-new-'+(target/rel).name)):
    if leftover.is_file() and not leftover.is_symlink():leftover.unlink()
  for rel in sorted(plan['dirs'],key=lambda r:-len(Path(r).parts)):
   d=target/rel
   if d.is_dir() and not d.is_symlink() and not any(d.iterdir()):d.rmdir()
  if plan.get('create_root') and target.is_dir() and not any(target.iterdir()):target.rmdir()

 def _overlay_reown(self,target,restored,below):
  # Files restored from a backup belong again to the update installed before (the newest lower one that wrote
  # them): record their new file identity there, so that update stays intact.
  left=set(restored)
  lower=sorted((o for o in self.overlay_records(target) if o.get('overlay') and o['state']=='ENABLED' and o['overlay']['sequence']<below),
               key=lambda o:-o['overlay']['sequence'])
  for o in lower:
   mine=[rel for rel in left if rel in o['overlay']['written']]
   if not mine:continue
   for rel in mine:
    o['overlay']['written'][rel]=self.worker.ident(target/rel);left.discard(rel)
   o['native_snapshot']={'overlay_files':o['overlay']['written']};self.worker.atom(self.path(o['item_id']),o)

 def _overlay_apply(self,record,progress=None):
  b=record['binding'];target=self.worker.safe(b['target']);prepared=self.worker.safe(record['prepared_root'])
  flags=record.get('package_overwrite') or {}
  plan={'replace':[],'create':[],'dirs':[],'kept':[],'create_root':not target.exists()}
  if target.exists() and (target.is_symlink() or not target.is_dir()):raise ValueError('PS3 game folder is not a folder')
  sizes={}
  for e in record['manifest']['entries']:
   rel=e['path'];dst=target/rel
   if any(q.is_symlink() for q in (dst,*dst.parents) if len(q.parts)>=len(target.parts)):raise ValueError('Symlink inside the PS3 game folder: '+rel)
   if e['kind']=='directory':
    if not dst.exists():plan['dirs'].append(rel)
    elif not dst.is_dir():raise ValueError('A file is in the way of update folder '+rel)
    continue
   sizes[rel]=(e['size'],e['sha256'])
   if dst.exists():
    if not dst.is_file():raise ValueError('A folder is in the way of update file '+rel)
    (plan['replace'] if flags.get(rel,True) else plan['kept']).append(rel)
   else:plan['create'].append(rel)
   for parent in Path(rel).parents:
    if str(parent)!='.' and not (target/parent).exists() and str(parent) not in plan['dirs']:plan['dirs'].append(parent.as_posix())
  for other in self.overlay_records(target):
   if other['item_id']!=record['item_id'] and other.get('pending'):raise ValueError('Another update for this game needs recovery first')
  sequence=1+max([o['overlay']['sequence'] for o in self.overlay_records(target) if o.get('overlay')]+[0])
  write=plan['replace']+plan['create'];total=sum(sizes[r][0] for r in write)
  self.worker.check_space(target.parent,total+sum((target/r).stat().st_size for r in plan['replace']))
  backup=self.worker.safe(self.state/'overlay-backups'/record['item_id']/uuid.uuid4().hex)
  record['pending']={'kind':'overlay-apply','target':str(target),'plan':plan,'backup':str(backup),'previous_state':record['state'],'next_state':'ENABLED'}
  self.worker.atom(self.path(record['item_id']),record)
  backup.mkdir(mode=0o700,parents=True)
  for rel in plan['replace']:
   (backup/rel).parent.mkdir(mode=0o700,parents=True,exist_ok=True);self._copy_file(target/rel,backup/rel)
  if plan['create_root']:target.mkdir(mode=0o755,parents=True)
  for rel in sorted(plan['dirs'],key=lambda r:len(Path(r).parts)):(target/rel).mkdir(mode=0o755,exist_ok=True)
  done=0
  for rel in write:
   self._copy_file(prepared/rel,target/rel,sizes[rel][1]);done+=sizes[rel][0]
   if progress:progress('INSTALLING',done,total)
  written={rel:self.worker.ident(target/rel) for rel in write}
  record['overlay']={'target':str(target),'plan':plan,'backup':str(backup),'written':written,'sequence':sequence}
  record['install_mode']='overlay';record['state']='ENABLED';record['native_snapshot']={'overlay_files':written};record['pending']=None
  self.worker.atom(self.path(record['item_id']),record);return record

 def _overlay_remove(self,record,next_state):
  ov=record['overlay'];target=self.worker.safe(ov['target'])
  newer=[o for o in self.overlay_records(target) if o['item_id']!=record['item_id'] and o.get('overlay') and o['state']=='ENABLED' and o['overlay']['sequence']>ov['sequence']]
  if newer:raise ValueError('Uninstall the newer update first: '+', '.join(sorted(str(o['binding']['version']) for o in newer)))
  if not self.intact(record):raise ValueError('Installed update files changed since GCM installed them; reinstall the game data or check them in RPCS3 first')
  record['pending']={'kind':'overlay-remove','target':str(target),'plan':ov['plan'],'backup':ov['backup'],'previous_state':record['state'],'next_state':next_state}
  self.worker.atom(self.path(record['item_id']),record)
  self._overlay_undo(target,ov['plan'],Path(ov['backup']))
  self._overlay_reown(target,ov['plan']['replace'],ov['sequence'])
  record['state']=next_state;record['overlay']=None;record['native_snapshot']=None;record['pending']=None
  self.worker.atom(self.path(record['item_id']),record)
  shutil.rmtree(Path(ov['backup']).parent,ignore_errors=True)
  return record

 def prepare(self,rom,source,kind,confirmed=False,progress=None):
  if confirmed is not True:raise ValueError('Explicit preparation confirmation required')
  return self.locked(self._prepare,rom,source,kind,progress)

 def _prepare(self,rom,source,kind,progress):
  b=self.source(rom,source,kind);snap=self.source_state(b['source_root'])
  total=snap['package'][2]*2 if 'package' in snap else sum(v[2] for v in snap['files'].values())
  if 'package' not in snap and not snap['files']:raise ValueError('Nonempty native content required')
  item_id=hashlib.sha256(json.dumps(b,sort_keys=True).encode()).hexdigest();item=self.state/'items'/item_id
  path=item/'record.json'
  if path.exists():
   old=read_json(path)
   if old.get('source_snapshot')!=snap:raise ValueError('Original content changed; earlier item retained')
   self.valid(old,rom)
   if old['pending']:raise ValueError('Native transaction recovery required')
   if old['state']=='UNINSTALLED':
    old['state']='PREPARED';self.worker.atom(path,old)
   return old
  self.worker.check_space(self.state,total)
  extra={'package_integrity':'UNASSESSED'}
  if 'package' in snap:
   # GCM 5.0: check the package's own checksum, unpack it, then import the unpacked files as for a folder
   unpack=self.worker.safe(self.state/'unpack'/uuid.uuid4().hex)
   unpack.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
   try:
    with load('gcm-ps3-pkg-v01.py').Package(b['source_root']) as package:
     extra={'package_integrity':'FOOTER_SHA1_VERIFIED','package_sha256':package.verify(progress)}
     extra['package_overwrite']=package.extract(unpack,progress)
    imported=self.copy.import_tree(unpack,self.state/'prepared'/item_id,b,progress)
   finally:shutil.rmtree(unpack,ignore_errors=True)
  else:imported=self.copy.import_tree(Path(b['source_root']),self.state/'prepared'/item_id,b,progress)
  if self.source(rom,source,kind)!=b or self.source_state(b['source_root'])!=snap:raise ValueError('Binding changed; imported evidence retained without activation')
  prepared=Path(imported['managed_root']);record={'schema':'GCM_NATIVE_FOLDER_ITEM_BETA_V1','item_id':item_id,'binding':b,
   'rom':str(Path(rom).absolute()),'prepared_root':str(prepared),'prepared_snapshot':self.worker.snapshot(prepared),
   'manifest':imported['manifest'],'source_snapshot':snap,'state':'PREPARED','pending':None,**extra}
  if self.emulator=='rpcs3':record['install_mode']='overlay'
  self.worker.atom(path,record);return record

 def path(self,item_id):
  if len(item_id)!=64 or any(c not in '0123456789abcdef' for c in item_id):raise ValueError('Invalid native item ID')
  return self.state/'items'/item_id/'record.json'

 def valid(self,record,rom):
  if record.get('schema')!='GCM_NATIVE_FOLDER_ITEM_BETA_V1' or record['rom']!=str(Path(rom).absolute()):raise ValueError('Native item game mismatch')
  b=record['binding'];current=self.source(rom,b['source_root'],b['content_type'])
  if stable_binding(b)!=stable_binding(current):raise ValueError('Native game/content/storage binding changed')
  if self.source_state(b['source_root'])!=record['source_snapshot']:raise ValueError('Original source content changed')
  if self.worker.snapshot(record['prepared_root'])!=record['prepared_snapshot']:raise ValueError('Prepared files changed')
  return b

 def install(self,rom,item_id,confirmed=False,progress=None):
  if confirmed is not True:raise ValueError('Explicit installation confirmation required')
  return self.locked(self._install,rom,item_id,progress)

 def _install(self,rom,item_id,progress):
  record=read_json(self.path(item_id));b=self.valid(record,rom)
  if record['pending']:raise ValueError('Native transaction recovery required')
  target=self.worker.safe(b['target'])
  # An emulator may remove an adopted update without editing GCM's receipt.
  # Reinstallation is explicit and copies only into an absent destination.
  if record['state']=='ENABLED' and record.get('ownership_origin')=='ADOPTED_EXISTING_UPDATE' and not target.exists():
   record['state']='UNINSTALLED';self.worker.atom(self.path(item_id),record)
  if self.overlay(record):
   if record['state']=='ENABLED':
    if not self.intact(record):raise ValueError('Installed files changed')
    return record
   return self._overlay_apply(record,progress)
  if record['state']=='ENABLED':
   if self.worker.snapshot(target)!=record['native_snapshot']:raise ValueError('Installed files changed')
   return record
  if record['state']=='DISABLED':return self._move(rom,item_id,'enable')
  if target.exists():raise ValueError('Existing native content preserved; no overwrite authorized')
  target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  total=sum(v[2] for v in record['prepared_snapshot']['files'].values());self.worker.check_space(target.parent,total)
  staging=target.parent/('.gcm-stage-'+uuid.uuid4().hex)
  copied=self.copy.import_tree(Path(record['prepared_root']),staging,b,progress)
  if copied['manifest']!=record['manifest']:raise ValueError('Installed staging bytes disagree with preparation')
  self.valid(record,rom)
  return self._commit(record,Path(copied['managed_root']),target,'ENABLED')

 def change(self,rom,item_id,action,confirmed=False,after_move=None):
  if confirmed is not True:raise ValueError('Explicit selection/uninstall confirmation required')
  return self.locked(self._move,rom,item_id,action,after_move)

 def _move(self,rom,item_id,action,after_move=None):
  if action not in ('enable','disable','uninstall'):raise ValueError('Invalid native action')
  record=read_json(self.path(item_id));b=self.valid(record,rom)
  if record['pending']:raise ValueError('Native transaction recovery required')
  if self.overlay(record):
   if action=='enable' and record['state']=='ENABLED':
    if not self.intact(record):raise ValueError('Installed files changed')
    return record
   if action=='enable':return self._overlay_apply(record)
   if record['state']=='ENABLED':return self._overlay_remove(record,'DISABLED' if action=='disable' else 'UNINSTALLED')
   if record['state']=='DISABLED':
    record['state']='UNINSTALLED' if action=='uninstall' else 'DISABLED';self.worker.atom(self.path(item_id),record);return record
   if action=='uninstall' and record['state']=='UNINSTALLED':return record
   raise ValueError('Installed GCM-owned item required')
  if self.emulator=='rpcs3' and any(o.get('overlay') and o['state']=='ENABLED' for o in self.overlay_records(b['target'])):
   raise ValueError('Uninstall the updates GCM installed on top of this one first')
  target=self.worker.safe(b['target']);native=self.worker.safe(b['native_root'])
  disabled=native/'.gcm-disabled-content'/item_id
  if action=='enable' and record['state']=='ENABLED':
   if self.worker.snapshot(target)!=record['native_snapshot']:raise ValueError('Installed content changed')
   return record
  if action=='disable' and record['state']=='DISABLED':
   if self.worker.snapshot(disabled)!=record['native_snapshot']:raise ValueError('Disabled content changed')
   return record
  if action=='uninstall' and record['state']=='UNINSTALLED':return record
  if record['state'] not in ('ENABLED','DISABLED'):raise ValueError('Installed GCM-owned item required')
  source=target if record['state']=='ENABLED' else disabled
  if self.worker.snapshot(source)!=record['native_snapshot']:raise ValueError('Installed content changed; assess before mutation')
  if action=='enable':dest=target;state='ENABLED'
  elif action=='disable':dest=disabled;state='DISABLED'
  else:dest=native/'.gcm-content-quarantine'/uuid.uuid4().hex/item_id;state='UNINSTALLED'
  dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  return self._commit(record,source,dest,state,after_move)

 def _commit(self,record,source,dest,state,after_move=None):
  source=self.worker.safe(source);dest=self.worker.safe(dest)
  if dest.exists():raise ValueError('Native destination already exists')
  before=self.tx.snapshot(source);journal=self.state/'transactions'/(uuid.uuid4().hex+'.json');journal.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  record['pending']={'journal':str(journal),'source':str(source),'destination':str(dest),'next_state':state,'previous_state':record['state'],'source_snapshot':before}
  self.worker.atom(self.path(record['item_id']),record)
  self.tx.apply(journal,[{'source':str(source),'quarantine':str(dest),'snapshot':before}],{'item_id':record['item_id'],'next_state':state},after_move)
  record['state']=state;record['native_snapshot']=self.worker.snapshot(dest);record['pending']=None
  if state=='UNINSTALLED':record.setdefault('quarantines',[]).append(str(dest))
  self.worker.atom(self.path(record['item_id']),record);return record

 def recover(self,rom,item_id):
  return self.locked(self._recover,rom,item_id)

 def _recover(self,rom,item_id):
  record=read_json(self.path(item_id));self.valid(record,rom);pending=record['pending']
  if not pending:return record
  if pending.get('kind') in ('overlay-apply','overlay-remove'):
   # Both directions end by undoing the overlay: an interrupted install goes back, an interrupted removal finishes
   self._overlay_undo(self.worker.safe(pending['target']),pending['plan'],Path(pending['backup']))
   below=(record.get('overlay') or {}).get('sequence',1+max([o['overlay']['sequence'] for o in self.overlay_records(pending['target']) if o.get('overlay') and o['item_id']!=item_id]+[0]))
   self._overlay_reown(self.worker.safe(pending['target']),pending['plan']['replace'],below)
   record['state']=pending['previous_state'] if pending['kind']=='overlay-apply' else pending['next_state']
   if record['state']!='ENABLED':record['overlay']=None;record['native_snapshot']=None
   record['pending']=None;self.worker.atom(self.path(item_id),record)
   shutil.rmtree(Path(pending['backup']),ignore_errors=True);return record
  journal=Path(pending['journal'])
  if journal.parent!=self.state/'transactions':raise ValueError('Foreign transaction rejected')
  if not journal.exists():
   if Path(pending['destination']).exists() or not self.tx.matches(self.tx.snapshot(pending['source']),pending['source_snapshot']):
    raise ValueError('Missing journal with ambiguous native paths')
   record['pending']=None;self.worker.atom(self.path(item_id),record);return record
  doc=read_json(journal)
  moves=doc.get('moves',[])
  if (doc.get('metadata')!={'item_id':item_id,'next_state':pending['next_state']}
      or len(moves)!=1 or moves[0].get('source')!=pending['source']
      or moves[0].get('quarantine')!=pending['destination']
      or moves[0].get('snapshot')!=pending['source_snapshot']):
   raise ValueError('Transaction owner or saved move mismatch')
  self.tx.rollback(journal)
  if record.get('native_snapshot') is not None and self.worker.snapshot(pending['source'])!=record['native_snapshot']:
   raise ValueError('Recovery source differs from prior installed state')
  record['state']=pending['previous_state'];record['pending']=None
  self.worker.atom(self.path(item_id),record);return record
