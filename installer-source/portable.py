from pathlib import Path
import sys,shutil,zipfile,tempfile
base=Path(__file__).resolve().parent.parent
src=base/'isaac-gesture'
if sys.version_info[:2] != (3,11) or not Path(sys.executable).with_name("python311._pth").exists():
    raise RuntimeError("Use Windows x64 embedded Python 3.11")
if not (src/'.deps').is_dir() or not (src/'models/hand_landmarker.task').is_file():
    raise RuntimeError("Run install.bat with Python 3.11 x64 first")
temp=tempfile.TemporaryDirectory()
portable=Path(temp.name)/'IsaacGesturePortable'
def copy(p,q):
    q.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(p,q)
def write(p,s):
    p.write_text(s,encoding='utf-8-sig')
for pattern in ['*.py','*.ps1','*.bat','controller/*.py','tests/*.py','models/*.task','models/SHA256.txt','requirements.txt','config.json']:
    for p in src.glob(pattern):
        if not p.name.startswith('install.'):copy(p,portable/p.relative_to(src))
for p in Path(sys.executable).parent.iterdir():
    if p.is_file():copy(p,portable/'runtime'/p.name)
write(portable/'.python-path.txt','runtime\\python.exe')
for f in ['follow_game.ps1','launch.ps1']:
    p=portable/f
    write(p,p.read_text(encoding='utf-8-sig').replace("$gui=Join-Path","$runtime=(Resolve-Path -LiteralPath $runtime).Path\n$gui=Join-Path").replace("$options = @()","$runtime=(Resolve-Path -LiteralPath $runtime).Path\n$options = @()"))
shutil.copytree(src/'.deps',portable/'.deps',dirs_exist_ok=True,ignore=lambda d,n: [x for x in n if x=='__pycache__' or x.endswith(('.pyc','.whl','.pyo')) or (Path(d)==src/'.deps' and x=='bin')])
print('ready',flush=True)
with zipfile.ZipFile(base/'IsaacGesturePortable-test.zip','w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
    for p in portable.rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts and 'logs' not in p.parts:z.write(p,p.relative_to(portable.parent))
with zipfile.ZipFile(z.filename) as z:print(len(z.namelist()),z.testzip())

