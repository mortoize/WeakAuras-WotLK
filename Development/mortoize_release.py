"""Explicit original-WotLK maintenance installer and verified stable GitHub publication."""
from io import BytesIO
from pathlib import Path
import hashlib,json,os,posixpath,re,subprocess,sys,tempfile,zipfile
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def config():return json.loads((ROOT/'mortoize-release.json').read_text('utf-8'))
def git(*args):return subprocess.check_output(['git','-C',str(ROOT),*args],stderr=subprocess.PIPE).decode().strip()
def command(args):return subprocess.check_output(args,stderr=subprocess.PIPE).decode('utf-8')
def payload(c):
 from lupa.lua51 import LuaRuntime
 v=LuaRuntime(encoding=None,unpack_returned_tuples=True);parse=v.eval('function(s,n)local f,e=loadstring(s,n);return f~=nil,e end')
 files={};fold=set()
 for name in c['files']:
  assert not name.startswith('/')and'\\'not in name and':'not in name and'..'not in name.split('/')and name.split('/')[0]in c['roots']
  assert name.casefold()not in fold;fold.add(name.casefold())
  raw=(ROOT/name).read_bytes()
  if name in c.get('build_time_files',[]):raw=raw.replace(b'@build-time@',c['build_stamp'].encode())
  if name.endswith('.lua'):
   ok,error=parse(raw.removeprefix(b'\xef\xbb\xbf'),name.encode());assert ok,(name,error)
  files[name]=raw
 spelling={n.casefold():n for n in files};pending=[r+'/'+r+'.toc'for r in c['roots']];seen=set()
 while pending:
  name=pending.pop()
  if name in seen:continue
  seen.add(name);raw=files[name]
  if name.endswith('.toc'):
   text=raw.decode('utf-8-sig');assert re.search(r'^## Interface:\s*30300\s*$',text,re.M),name
   refs=[x.strip()for x in text.splitlines()if x.strip()and not x.lstrip().startswith('#')]
  else:
   xml=ET.fromstring(raw);refs=[x.get('file')for x in xml.iter()if x.tag.rsplit('}',1)[-1]in ['Include','Script']and x.get('file')]
  for ref in refs:
   dest=posixpath.normpath(posixpath.join(posixpath.dirname(name),ref.replace('\\','/')));assert dest.casefold()in spelling,(name,dest)
   actual=spelling[dest.casefold()]
   if actual.endswith(('.xml','.toc')):pending.append(actual)
 for name,digest in c.get('frozen_files',{}).items():assert sha(files[name])==digest,(name,'Frozen library differs')
 from lua_compat import validate_lua
 validate_lua(files)
 return files
def tests(c,root=None):
 import importlib
 testroot=Path(root or ROOT)
 result=[];previous=Path.cwd();os.chdir(testroot)
 try:
  for engine in ('lua51','luajit21'):
   LuaRuntime=importlib.import_module('lupa.'+engine).LuaRuntime
   for name in c['tests']:
    output=[];v=LuaRuntime(encoding=None,unpack_returned_tuples=True)
    v.globals()[b'capture_print']=lambda *args:output.append(' '.join(x.decode('utf-8','replace')if isinstance(x,bytes)else str(x)for x in args))
    v.execute(b'function print(...)capture_print(...)end');v.globals()[b'arg']=v.table();v.execute((testroot/name).read_bytes(),name=('@'+name).encode())
    count=sum(x.startswith('PASS ')for x in output);assert count==c['test_cases'][name]and not any(x.startswith('FAIL ')for x in output),(engine,name,output)
    result.append(dict(engine=engine,file=name,status='passed',cases=count,output=output))
 finally:os.chdir(previous)
 assert result and sum(x['cases']for x in result)>0
 return result

def python_tests(c,root=None):
 testroot=Path(root or ROOT).resolve();result=[]
 for name in c.get('python_tests',[]):
  env=dict(os.environ,WA_TEST_ROOT=str(testroot),PYTHONUTF8='1')
  run=subprocess.run([sys.executable,'-X','utf8','-B',str(ROOT/name)],
                     cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8')
  output=run.stdout+run.stderr
  match=re.search(r'Ran (\d+) tests? in ',output)
  assert run.returncode==0 and match and int(match[1])>0 and re.search(r'^OK$',output,re.M),(name,output)
  result.append(dict(file=name,status='passed',cases=int(match[1]),output=output))
 return result
def ci():
 c=config();files=payload(c);results=tests(c);python_results=python_tests(c);data=BytesIO()
 with zipfile.ZipFile(data,'w')as archive:
  for name,raw in sorted(files.items()):
   info=zipfile.ZipInfo(name,(2026,1,1,0,0,0));info.create_system=3;info.external_attr=0o644<<16;archive.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
 raw=data.getvalue()
 import shutil
 checkdir=ROOT/'dist'/'.checks';checkdir.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='wa-installer-',dir=checkdir)as tmp:
  testroot=Path(tmp)
  assert testroot.resolve().is_relative_to(checkdir.resolve())
  with zipfile.ZipFile(BytesIO(raw))as z:
   assert z.testzip()is None and set(z.namelist())==set(files)
   z.extractall(testroot)
  shutil.copytree(ROOT/'.github/scripts/tests',testroot/'.github/scripts/tests')
  (testroot/'Development').mkdir()
  shutil.copyfile(ROOT/'Development/aura_filter_before.lua',testroot/'Development/aura_filter_before.lua')
  installer_results=tests(c,testroot)
  installer_python_results=python_tests(c,testroot)
 out=ROOT/'dist';out.mkdir(exist_ok=True);name=c['asset'];path=out/name
 if path.exists():assert path.read_bytes()==raw,'Immutable installer differs'
 else:path.write_bytes(raw)
 receipt=dict(schema=1,status='passed',tests=results,installer_tests=installer_results,
              python_tests=python_results,installer_python_tests=installer_python_results,
              python_cases=sum(x['cases']for x in python_results),installer_python_cases=sum(x['cases']for x in installer_python_results),
              installer_cases=sum(x['cases']for x in installer_results),cases=sum(x['cases']for x in results),failures=0,errors=0,skipped=0,candidate_sha256=sha(raw),native_client_tested=False)
 (out/'test-results.json').write_text(json.dumps(receipt,indent=2)+'\n','utf-8')
 manifest=dict(addon=c['addon'],repository=c['repository'],version=c['version'],source_commit=git('rev-parse','HEAD'),source_dirty=bool(git('status','--porcelain','--untracked-files=no')),asset=name,sha256=sha(raw),roots=c['roots'],files={n:sha(v)for n,v in sorted(files.items())},tests_sha256=sha((out/'test-results.json').read_bytes()),native_client_tested=False,upstream_native_versions=c['native_versions'],frozen_files=c.get('frozen_files',{}),build_stamp=c.get('build_stamp'),wrath_helper_source=c.get('wrath_helper_source'))
 (out/'build-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n','utf-8');(out/'SHA256SUMS.txt').write_text(sha(raw)+'  '+name+'\n','utf-8')
 print(json.dumps(dict(version=c['version'],files=len(files),tests=receipt['cases'],sha256=sha(raw))))
def publish():
 c=config();prerelease=bool(re.search(r'(?:rc|beta|alpha|preview)',c['version'],re.I));tag='v'+c['version'];assert git('describe','--tags','--exact-match','HEAD')==tag
 out=ROOT/'dist';m=json.loads((out/'build-manifest.json').read_text('utf-8'));proof=json.loads((out/'test-results.json').read_text('utf-8'))
 assert m['source_commit']==git('rev-parse','HEAD')and not m['source_dirty']and m['version']==c['version']
 assert sha((out/m['asset']).read_bytes())==m['sha256']==proof['candidate_sha256']
 assert sha((out/'test-results.json').read_bytes())==m['tests_sha256']and proof['status']=='passed'and proof['cases']==2*sum(c['test_cases'].values())and proof['installer_cases']==proof['cases']
 assert all(proof[k]==0 for k in ['failures','errors','skipped'])
 assert proof['python_cases']==proof['installer_python_cases']and proof['python_cases']>0
 names=[m['asset'],'SHA256SUMS.txt','build-manifest.json','test-results.json'];expected={name:(out/name).read_bytes()for name in names};repo=c['repository']
 def view():
  r=subprocess.run(['gh','release','view',tag,'--repo',repo,'--json','isDraft,isPrerelease,assets,url'],capture_output=True,text=True)
  if r.returncode:
   assert'release not found'in r.stderr.lower()or'404'in r.stderr,r.stderr;return None
  return json.loads(r.stdout)
 def download(name):
  with tempfile.TemporaryDirectory()as tmp:
   command(['gh','release','download',tag,'--repo',repo,'--pattern',name,'--dir',tmp]);return(Path(tmp)/name).read_bytes()
 current=view()
 if current:
  existing={x['name']for x in current['assets']}
  for name in set(names)&existing:assert download(name)==expected[name],'Existing asset differs'
  if not current['isDraft']:
   assert current['isPrerelease']==prerelease and set(names)<=existing;print(json.dumps(current));return
 else:
  command(['gh','release','create',tag,'--repo',repo,'--verify-tag','--draft','--title',c['addon']+' '+c['version'],'--notes-file',str(ROOT/'MORTOIZE_RELEASE.md')]+(['--prerelease']if prerelease else[]));existing=set()
 for name in names:
  if name not in existing:command(['gh','release','upload',tag,str(out/name),'--repo',repo])
 for name in names:assert download(name)==expected[name],'Uploaded asset differs'
 command(['gh','release','edit',tag,'--repo',repo,'--draft=false','--prerelease='+str(prerelease).lower(),'--latest=false'if prerelease else'--latest']);print(json.dumps(view()))
if __name__=='__main__':
 assert sys.argv[1]in ['ci','publish'];ci()if sys.argv[1]=='ci'else publish()
