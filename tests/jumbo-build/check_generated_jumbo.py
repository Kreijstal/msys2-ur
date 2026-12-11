"""Inspect two real Chromium Ninja graphs and generate only their jumbo inputs.

This validates graph reduction and collision exclusions without a browser build.
Run GN generation first with identical arguments apart from the jumbo settings.
"""
from pathlib import Path
import argparse,json,posixpath,subprocess

p=argparse.ArgumentParser()
p.add_argument('--baseline-out',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
p.add_argument('--exclusions',type=Path,required=True)
p.add_argument('--ninja',default='ninja')
p.add_argument('--result',type=Path,required=True)
a=p.parse_args()
labels={
 'content/browser':'browser',
 'extensions/browser':'browser_sources',
 'net':'net',
 'services/network':'network_service',
 'third_party/blink/renderer/core':'core',
 'third_party/blink/renderer/platform':'platform',
}
data=json.loads(a.exclusions.read_text())
exclusions=data.get('excluded_sources',data)
def source_suffix(folder,excluded):
 return excluded[2:] if excluded.startswith('//') else posixpath.normpath(folder+'/'+excluded)
results={};generated=[]
def sources(out,folder,target):
 text=(out/'obj'/folder/(target+'.ninja')).read_text().replace('$'+chr(10),'')
 return [line.split(': cxx ',1)[1].split(' ')[0] for line in text.splitlines() if ': cxx ' in line]
for folder,target in labels.items():
 before=sources(a.baseline_out,folder,target);after=sources(a.out,folder,target)
 old_cc=[s for s in before if s.endswith(('.cc','.cpp'))]
 new_cc=[s for s in after if s.endswith(('.cc','.cpp'))]
 merged=[s for s in new_cc if '_jumbo_' in s]
 assert merged and len(new_cc)<len(old_cc),(folder,len(old_cc),len(new_cc))
 for excluded in exclusions[folder]:
  assert any(s.endswith('/'+source_suffix(folder,excluded)) for s in after),(folder,excluded)
 generated.extend(merged)
 results['//'+folder+':'+target]={
  'before_CXX_translation_units':len(old_cc),
  'after_CXX_translation_units':len(new_cc),
  'jumbo_translation_units':len(merged),
 }
subprocess.run([a.ninja,'-C',str(a.out),'-j2',*generated],check=True)
for folder,target in labels.items():
 for unit in (a.out/'gen'/folder).glob(target+'_jumbo_*.cc'):
  text=unit.read_text()
  for excluded in exclusions[folder]:
   assert '/'+source_suffix(folder,excluded)+'"' not in text,(unit,excluded)
result={'passed':True,'target_results':results,'jumbo_generation_exit_code':0,
 'all_exclusions_absent_from_merged_sources':True,'excluded_sources':exclusions}
a.result.write_text(json.dumps(result,indent=2)+'\n')
print('PASS',sum(v['before_CXX_translation_units'] for v in results.values()),
      '->',sum(v['after_CXX_translation_units'] for v in results.values()),
      'C++ units;',len(generated),'generated jumbo units')
