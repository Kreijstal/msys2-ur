"""Replay Electron's actual patch order on the six GN files changed by jumbo.

Requires GNU patch, Git and filterdiff (patchutils). The Chromium input must be
pristine 140.0.7339.207; the Electron input must be the 38.5.0 source archive.
"""
from pathlib import Path
import argparse,json,os,shutil,subprocess

p=argparse.ArgumentParser()
p.add_argument('--chromium-source',type=Path,required=True)
p.add_argument('--electron-source',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args();a.out.mkdir();repo=Path(__file__).resolve().parents[2]
recipe=repo/'tests/previous-recipes/mingw-w64-electron';files=[
 'content/browser/BUILD.gn','extensions/browser/BUILD.gn','net/BUILD.gn',
 'services/network/BUILD.gn','third_party/blink/renderer/core/BUILD.gn',
 'third_party/blink/renderer/platform/BUILD.gn',
]
for f in files:
 dst=a.out/f;dst.parent.mkdir(parents=True,exist_ok=True)
 shutil.copy2(a.chromium_source/f,dst)
applied=[];log=[]
def apply(path,git=False):
 filtered=subprocess.check_output(['filterdiff',*['--include=a/'+f for f in files],str(path)])
 if b'@@ ' not in filtered:return
 command=['git','apply','--whitespace=nowarn','-'] if git else ['patch','--batch','--binary','-Np1']
 env=dict(os.environ,GIT_CEILING_DIRECTORIES=str(a.out.resolve().parent))
 result=subprocess.run(command,input=filtered,cwd=a.out,capture_output=True,env=env)
 log.append(path.name+'\n'+(result.stdout+result.stderr).decode())
 if result.returncode:raise RuntimeError(log[-1])
 applied.append(path.name)
apply(recipe/'0001-chromium-140.0.7339.207-to-249.patch')
queue=a.electron_source/'patches/chromium'
for name in (queue/'.patches').read_text().splitlines():
 if name.strip():apply(queue/name,git=True)
for path in sorted(recipe.glob('01*.patch'))+sorted(recipe.glob('02*.patch')):apply(path)
assert applied[-1]=='0203-chromium-jumbo.patch'
result={'passed':True,'scope':'six affected GN files; upstream .207 source, .249 delta, Electron 38.5.0 Chromium queue and MinGW patches','applied_GN_patches':applied}
(a.out/'results.json').write_text(json.dumps(result,indent=2)+'\n')
(a.out/'patch.log').write_text('\n'.join(log))
print('PASS ordered GN patch replay:',len(files),'source files,',len(applied),'relevant patches')
