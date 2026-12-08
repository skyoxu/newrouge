"""Segmented runtime constants."""

from __future__ import annotations

_PRESERVED_COMMIT = '988022094381c2b190b30c7702ed77aadda3805a'
_DESCRIBE_NAMES = ('scripts/python/codex_isolated_model_runner.py', 'scripts/python/openai_isolated_model_runner.py',
    'scripts/python/_planning_skill_common.py', 'scripts/python/_codex_app_server.py',
    'scripts/python/_model_response_identity.py', 'scripts/python/_capability_task_evidence.py',
    'scripts/python/_capability_input_integrity.py', 'scripts/sc/_llm_backend.py')
_MODEL_SOURCE_NAMES = (*_DESCRIBE_NAMES, 'scripts/python/_gemini_cli_protocol.py',
    'scripts/python/gemini_isolated_model_runner.py', 'scripts/python/_isolated_runner_registry.py')
_SOURCE_BOOT = r'''
import hashlib,importlib.machinery,pathlib,stat,sys
def source_bytes(p):
 p=pathlib.Path(p).absolute()
 if p.is_relative_to(OWNER):
  for a in reversed((p,*p.parents)):
   i=a.lstat()
   if stat.S_ISLNK(i.st_mode) or getattr(i,'st_file_attributes',0)&0x400:raise PermissionError('source_reparse')
  i=p.lstat()
  if not stat.S_ISREG(i.st_mode) or i.st_nlink!=1:raise PermissionError('source_plain_file')
 data=p.read_bytes()
 if p.is_relative_to(OWNER) and 'sha256:'+hashlib.sha256(data).hexdigest()!=PINS.get(p.relative_to(OWNER).as_posix()):raise RuntimeError('original_source_changed')
 return data
class Source(importlib.machinery.SourceFileLoader):
 def get_code(self,name):
  p=pathlib.Path(self.path).absolute(); data=source_bytes(p)
  return self.source_to_code(data,str(p))
class Finder:
 def find_spec(self,name,path=None,target=None):
  found=importlib.machinery.PathFinder.find_spec(name,path,target)
  if found is None:return None
  if isinstance(found.loader,importlib.machinery.SourcelessFileLoader):raise ImportError('sourceless_forbidden')
  if isinstance(found.loader,importlib.machinery.SourceFileLoader):
   found.loader=Source(name,found.origin);return found
  return None
sys.meta_path.insert(0,Finder());sys.dont_write_bytecode=True
'''
_BRIDGE = r'''
import base64,hashlib,json,os,pathlib,stat,subprocess,sys
q=json.loads(sys.stdin.buffer.read().decode('utf-8'))
OWNER=pathlib.Path(q['owner']);PINS=q['pins'];ROOT=pathlib.Path(q['root'])
exec(q['source_boot'],globals())
def role(p):
 p=pathlib.Path(p)
 if any(x.casefold() in {'.codex','.gemini','.aws','.ssh','sessions','archived_sessions','credentials','auth'} or x.casefold().startswith('.env') for x in p.parts) or p.name.casefold() in {'auth.json','oauth_creds.json','google_accounts.json','credentials.json','credentials.toml','id_rsa','id_ed25519'}:raise PermissionError('sensitive_io')
def guard(event,args):
 if event.startswith('socket.') or event in {'os.system','os.startfile','os.exec','os.spawn','pty.spawn'}:raise PermissionError('offline_only')
 if event in {'os.mkdir','os.remove','os.rmdir','os.rename','os.link','os.symlink','os.truncate','os.chmod','os.chown','os.utime','shutil.copyfile','shutil.rmtree'}:raise PermissionError('read_only')
 if event in {'os.listdir','os.scandir'} and args and isinstance(args[0],(str,bytes,os.PathLike)):role(os.fsdecode(args[0]))
 if event=='open':
  mode,flags=args[1] or '',args[2] or 0
  if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_APPEND|os.O_TRUNC):raise PermissionError('read_only')
  if isinstance(args[0],(str,bytes,os.PathLike)):role(os.fsdecode(args[0]))
 if event=='subprocess.Popen':
  command=args[1]
  if not any((isinstance(command,(list,tuple)) and list(command)==v) or (type(command)is str and command==subprocess.list2cmdline(v)) for v in COMMANDS):raise PermissionError('unknown_metadata_process')
def describe_command():
 pins={name:PINS[name] for name in q['describe_names']}
 script=str(OWNER/'scripts/python/codex_isolated_model_runner.py')
 code='import pathlib,sys,hashlib,os\nOWNER=pathlib.Path('+repr(str(OWNER))+');PINS='+repr(pins)+'\n'+q['source_boot']
 code+='\ndef guard(e,a):\n if e.startswith("socket.") or e in {"subprocess.Popen","os.system","os.startfile","os.exec","os.spawn","pty.spawn","os.mkdir","os.remove","os.rename","os.rmdir","os.link","os.symlink","os.truncate","os.chmod","os.chown","os.utime","shutil.copyfile","shutil.rmtree"}: raise PermissionError("describe_read_only")\n if e=="open":\n  if (isinstance(a[1],str) and any(c in a[1] for c in "wax+")) or (a[2] or 0)&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_APPEND|os.O_TRUNC): raise PermissionError("describe_read_only")\n  if isinstance(a[0],(str,bytes,os.PathLike)):\n   p=pathlib.Path(os.fsdecode(a[0])); parts={v.casefold() for v in p.parts}\n   if parts&{".codex",".gemini",".aws",".ssh","sessions","archived_sessions","credentials","auth"} or any(v.startswith(".env") for v in parts) or p.name.casefold() in {"auth.json","oauth_creds.json","google_accounts.json","credentials.json","credentials.toml","id_rsa","id_ed25519"}: raise PermissionError("describe_sensitive_io")\nsys.addaudithook(guard)\n'
 code+='sys.path[:0]='+repr([str(OWNER/'scripts/python'),str(OWNER/'scripts/sc')])+'\nsys.argv=['+repr(script)+',"--describe"]\n'
 code+='p=pathlib.Path('+repr(script)+');data=source_bytes(p)\nexec(compile(data,str(p),"exec"),{"__name__":"__main__","__file__":str(p),"__package__":None})\n'
 code+='for name,expected in PINS.items():\n assert "sha256:"+hashlib.sha256(source_bytes(OWNER/name)).hexdigest()==expected,"describe_source_drift"\n'
 return [sys.executable,'-I','-S','-B','-c',code]
descriptor=describe_command();runner=str(OWNER/'scripts/python/codex_isolated_model_runner.py')
logical=[[sys.executable,runner,'--describe'],[sys.executable,'-B',runner,'--describe']]
COMMANDS=[descriptor,[q['git'],'-C',str(ROOT),'rev-parse','HEAD']]
prior=subprocess.Popen
def launch(command,*a,**kw):
 if kw.get('shell') or 'executable' in kw:raise PermissionError('metadata_override')
 if isinstance(command,(list,tuple)) and list(command) in logical:command=descriptor
 if isinstance(command,(list,tuple)) and list(command)==['git','-C',str(ROOT),'rev-parse','HEAD']:command=[q['git'],'-C',str(ROOT),'rev-parse','HEAD']
 return prior(command,*a,**kw)
subprocess.Popen=launch;sys.addaudithook(guard)
sys.path[:0]=[str(OWNER/'scripts/python'),str(OWNER/'scripts/sc'),*q['dependencies']]
import _b_route_sources as sources,_b_route_planning_input as planning
for module in (sources,planning):
 if pathlib.Path(module.__file__).absolute()!=OWNER/'scripts/python'/(module.__name__+'.py'):raise RuntimeError('original_module_origin')
if q['mode']=='rules':result=planning.rules_identity(ROOT)
else:
 obs=sources.Observations(ROOT)
 contract=planning.read_contract(obs,q['planning_contract'])
 import _b_route_source_audit as audit
 audit.verify_current_proof(obs,contract['audit_ref'],scope_id=contract['scope']['scope_id'])
 audit_files={k:base64.b64encode(v).decode('ascii') if v is not None else None for k,v in obs.files.items()}
 inputs=planning.assemble(obs,q['planning_contract']);obs.verify()
 result={'inputs':inputs,'audit_files':audit_files,
  'files':{k:base64.b64encode(v).decode('ascii') if v is not None else None for k,v in obs.files.items()},
  'globs':[{'patterns':list(k),'result':v} for k,v in obs.globs.items()]}
print(json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':')))
'''
