"""Exercise the fork's actual GN jumbo templates and compile the generated units.

This fixture covers small compiler inputs and the heavy targets' pool settings.
"""
from pathlib import Path
import argparse,json,shutil,subprocess

p=argparse.ArgumentParser();p.add_argument('--chromium',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
a.out.mkdir()
for name in ['jumbo.gni','merge_for_jumbo.py']:
 dest=a.out/'build/config'/name;dest.parent.mkdir(parents=True,exist_ok=True)
 shutil.copy2(a.chromium/'build/config'/name,dest)
(a.out/'.gn').write_text('buildconfig = "//BUILDCONFIG.gn"\n')
(a.out/'BUILDCONFIG.gn').write_text('''declare_args() {
  is_mingw = true
  is_clang = false
  is_component_build = false
}
is_android = false
default_compiler_configs = []
default_shared_library_configs = []
set_default_toolchain("//:host")
''')
pool_targets = {'content/browser': 'browser', 'third_party/blink/renderer/core': 'core'}
(a.out/'build/toolchain').mkdir()
(a.out/'build/toolchain/BUILD.gn').write_text('pool("link_pool") { depth = 1 }\n')
for folder, target in pool_targets.items():
 path = a.out / folder
 path.mkdir(parents=True)
 (path/'BUILD.gn').write_text(f'''import("//build/config/jumbo.gni")
jumbo_source_set("{target}") {{
  sources = [ "//part0.cc", "//part1.cc" ]
}}
''')
sources=[f'part{i}.cc' for i in range(53)]+['excluded.cc']
for i in range(53):
 extra='namespace { constexpr int kCollision = 1; }\n' if i==0 else ''
 (a.out/f'part{i}.cc').write_text(extra+f'int value{i}() {{ return 1; }}\n')
(a.out/'excluded.cc').write_text('namespace { constexpr int kCollision = 2; }\nint excluded() { return kCollision; }\n')
(a.out/'main.cc').write_text(''.join(f'int value{i}();\n' for i in range(53))+'int excluded();\nint main() { return ('+'+'.join(f'value{i}()' for i in range(53))+'+excluded()) == 55 ? 0 : 1; }\n')
(a.out/'BUILD.gn').write_text('''import("//build/config/jumbo.gni")
group("heavy") {
  deps = [ "//content/browser", "//third_party/blink/renderer/core" ]
}
jumbo_static_library("sample") {
  sources = [ SOURCES ]
  jumbo_excluded_sources = [ "excluded.cc" ]
}
toolchain("host") {
  tool("cxx") {
    command = "c++ -c {{source}} -o {{output}} {{cflags}} {{cflags_cc}} {{defines}} {{include_dirs}}"
    outputs = [ "{{source_out_dir}}/{{label_name}}.{{source_name_part}}.o" ]
  }
  tool("alink") {
    command = "ar rcs {{output}} {{inputs}}"
    outputs = [ "{{target_out_dir}}/lib{{target_output_name}}.a" ]
  }
  tool("stamp") { command = "touch {{output}}" }
}
'''.replace('SOURCES',','.join(json.dumps(s) for s in sources)))
results={}
for name,args,expected in [
 ('gcc-default','',50),('clang-default','is_clang=true',20),
 ('override','jumbo_file_merge_limit=8',8),
 ('excluded','jumbo_build_excluded=["//content/browser:browser"]',50),
 ('disabled','use_jumbo_build=false',0),('non-mingw','is_mingw=false',0)]:
 out=a.out/name
 run=subprocess.run(['gn','gen',str(out),'--root='+str(a.out),'--args='+args],capture_output=True,text=True)
 if run.returncode:raise RuntimeError(name+run.stdout+run.stderr)
 for folder, target in pool_targets.items():
  graph = (out/'obj'/folder/(target+'.ninja')).read_text()
  pooled = name in ('gcc-default', 'override', 'excluded') and not (
      name == 'excluded' and folder == 'content/browser')
  assert ('  pool = build_toolchain_link_pool' in graph) == pooled, (name, folder)
 assert '  pool = build_toolchain_link_pool' not in (out/'obj/sample.ninja').read_text()
 subprocess.run(['ninja','-C',str(out),'-j2','sample'],check=True,capture_output=True,text=True)
 description=json.loads(subprocess.check_output(['gn','desc',str(out),'//:sample','sources','--format=json','--root='+str(a.out)],text=True))
 desc=next(iter(description.values()))['sources']
 merged=[s for s in desc if '_jumbo_' in s]
 assert bool(merged)==bool(expected),(name,desc)
 assert any(s.endswith('/excluded.cc') for s in desc)
 generated=list(out.rglob('*_jumbo_*.cc'))
 assert all('excluded.cc' not in f.read_text() for f in generated)
 objects=list(out.rglob('libsample.a'));assert len(objects)==1
 executable=out/'probe'
 subprocess.run(['c++',str(a.out/'main.cc'),str(objects[0]),'-o',str(executable)],check=True)
 subprocess.run([str(executable)],check=True)
 results[name]={'passed':True,'merge_limit':expected,'CXX_compile_units':len([s for s in desc if s.endswith('.cc')]),'generated_jumbo_units':len(generated),'separate_collision_source_compiled':True,'linked_result_exit_code':0}
 print('PASS',name,results[name],flush=True)
(a.out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
