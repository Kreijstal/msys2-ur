"""Check real Qt recipe GN patch integration without a full source build.

Requires GNU patch and filterdiff (patchutils).
"""
from pathlib import Path
import subprocess,shutil,re,json,argparse
p=argparse.ArgumentParser(description="Replay the recipe patch order on the six Qt GN files used by jumbo builds.")
p.add_argument('--qt-source',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args();root=a.out;root.mkdir();repo=Path(__file__).resolve().parents[2]
files=['content/browser/BUILD.gn','extensions/browser/BUILD.gn','net/BUILD.gn','services/network/BUILD.gn','third_party/blink/renderer/core/BUILD.gn','third_party/blink/renderer/platform/BUILD.gn']
results={}
for recipe in ['mingw-w64-qt6-webengine','mingw-w64-qt6-webengine-thirdparty']:
 src=repo/recipe if recipe.endswith('-thirdparty') else repo/'tests/previous-recipes'/recipe
 dest=root/recipe
 for relative in files:
  target=dest/'src/3rdparty/chromium'/relative;target.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(a.qt_source/'src/3rdparty/chromium'/relative,target)
 text=(src/'PKGBUILD').read_text();prepare=text[text.index('prepare() {'):text.index('build() {')];names=list(dict.fromkeys(re.findall(r'(\d{4}-[\w.-]+\.patch)',prepare)))
 log=[];applied=[]
 for name in names:
  filtered=subprocess.check_output(['filterdiff',*['--include=a/src/3rdparty/chromium/'+f for f in files],str(src/name)])
  if b'@@ ' not in filtered:continue
  p=subprocess.run(['patch','--batch','-Np1'],input=filtered,cwd=dest,capture_output=True)
  log.append(name+'\n'+(p.stdout+p.stderr).decode());applied.append(name)
  if p.returncode:break
 (root/(recipe+'-gn-prepare.log')).write_text('\n'.join(log))
 results[recipe]={'passed':p.returncode==0,'last_patch':applied[-1],'applied_GN_patches':applied,'scope':'six GN files touched by jumbo collision patch; actual GNU patch defaults'}
 print(recipe,results[recipe])
(root/'qt-gn-prepare-results.json').write_text(json.dumps(results,indent=2))
raise SystemExit(any(not x['passed'] for x in results.values()))
