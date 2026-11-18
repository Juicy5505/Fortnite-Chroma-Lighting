import os,subprocess,json,re,sys
from pathlib import Path
sys.path.insert(0,'tools')
from package_local_plugin import source_files,ROOT
os.environ['GH_CONFIG_DIR']=str(Path.home()/'AppData/Roaming/GitHub CLI')
git=r'C:\Program Files\Git\cmd\git.exe'
gh=r'C:\Program Files\GitHub CLI\gh.exe'
def run(args):
 p=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,timeout=90)
 if p.returncode: raise RuntimeError(str(args[:3])+' '+p.stderr)
 return p.stdout.strip()
files=[p.relative_to(ROOT).as_posix() for p in source_files()]
patterns=[r'gh[pousr]_[A-Za-z0-9]{30,}',r'github_pat_[A-Za-z0-9_]{40,}',r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',r'sk-[A-Za-z0-9]{32,}']
for rel in files:
 text=(ROOT/rel).read_text(encoding='utf8',errors='replace')
 if any(re.search(p,text) for p in patterns):raise RuntimeError('Secret-like content in '+rel)
if not (ROOT/'.git').exists():print(run([git,'init','-b','main']))
print(json.dumps({'curated_files':files}))
run([git,'add','--',*files])
print(run([git,'diff','--cached','--stat']))
if run([git,'diff','--cached','--name-only']):print(run([git,'commit','-m','Ship Fortnite Chroma '+(ROOT/'VERSION').read_text().strip()+' with automatic game activation and new combat animations']))
remotes=run([git,'remote'])
if not remotes:
 print(run([gh,'repo','create','Juicy5505/Fortnite-Chroma-Lighting','--private','--source','.','--remote','origin','--push','--description','Fortnite HUD and audio responsive Razer Chroma lighting for Windows']))
else:print(run([git,'push','-u','origin','main']))
print(run([gh,'repo','view','Juicy5505/Fortnite-Chroma-Lighting','--json','url,isPrivate']))
print('LOCAL '+run([git,'rev-parse','HEAD']))
print('REMOTE '+run([git,'ls-remote','origin','refs/heads/main']))
