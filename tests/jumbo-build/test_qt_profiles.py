"""Run the actual Qt recipe setup through a captured CMake invocation."""
from pathlib import Path
import json,os,subprocess,tempfile,unittest

REPO=Path(__file__).resolve().parents[2]
class Profiles(unittest.TestCase):
 def invoke(self,producer=False,clang=False,jumbo=None,profile='match',flags=None):
  with tempfile.TemporaryDirectory(prefix='qt-jumbo-profile-') as name:
   root=Path(name);prefix=root/'prefix';src=root/'src';src.mkdir()
   value=jumbo if jumbo is not None else ('20' if clang else '50')
   if profile!='missing' and value.isdigit():
    p=prefix/'share/qt6-webengine-private/build-profile.json';p.parent.mkdir(parents=True)
    d={'qt_version':'6.11.2','build_type':'Release','jumbo_merge_limit':int(value)}
    if profile=='wrong-count':d['jumbo_merge_limit']+=1
    if profile=='wrong-type':d['build_type']='RelWithDebInfo'
    if profile=='wrong-version':d['qt_version']='6.140.0'
    p.write_text(json.dumps(d))
   recipe=REPO/('mingw-w64-qt6-webengine-thirdparty' if producer else 'tests/previous-recipes/mingw-w64-qt6-webengine')/'PKGBUILD'
   env=dict(os.environ,MINGW_PREFIX=str(prefix),MINGW_PACKAGE_PREFIX='mingw-w64-'+('clang' if clang else 'ucrt')+'-x86_64',srcdir=str(src),CAPTURE=str(root/'capture.json'))
   for key in ['QTWEBENGINE_JUMBO','NINJAFLAGS','CMAKE_BUILD_PARALLEL_LEVEL']:env.pop(key,None)
   if jumbo is not None:env['QTWEBENGINE_JUMBO']=jumbo
   if flags is not None:env['NINJAFLAGS']=flags;env['CMAKE_BUILD_PARALLEL_LEVEL']='2'
   script=r'''set -e
source "$1"
nproc() { echo 4; }
cygpath() { printf '%s\n' "${@: -1}"; }
error() { printf '%s\n' "$*" >&2; }
cmake() {
 /usr/bin/python3 - "$@" <<'CAPTURE'
import json,os,sys
from pathlib import Path
Path(os.environ['CAPTURE']).write_text(json.dumps({'args':sys.argv[1:],'ninja_flags':os.environ['NINJAFLAGS'],'parallel':os.environ['CMAKE_BUILD_PARALLEL_LEVEL']}))
CAPTURE
 return 99
}
build
'''
   r=subprocess.run(['bash','-c',script,'bash',str(recipe)],env=env,capture_output=True,text=True,cwd=root)
   capture=root/'capture.json'
   return r.returncode,json.loads(capture.read_text()) if capture.exists() else None,r.stderr
 def test_defaults_and_overrides(self):
  for producer in [False,True]:
   for clang,value in [(False,'50'),(True,'20')]:
    with self.subTest(producer=producer,clang=clang):
     code,d,err=self.invoke(producer=producer,clang=clang)
     self.assertEqual(code,99,err);self.assertIn('-DFEATURE_webengine_jumbo_build='+value,d['args'])
     self.assertIn('-DCMAKE_BUILD_TYPE=Release',d['args']);self.assertEqual(d['ninja_flags'],'-j4')
   for value in ['0','8']:
    code,d,err=self.invoke(producer=producer,jumbo=value,flags='-j2 -l2')
    self.assertEqual(code,99,err);self.assertIn('-DFEATURE_webengine_jumbo_build='+('OFF' if value=='0' else value),d['args'])
    self.assertEqual(d['ninja_flags'],'-j2 -l2');self.assertEqual(d['parallel'],'2')
 def test_rejects_mismatched_private_objects_before_cmake(self):
  for profile in ['missing','wrong-count','wrong-type','wrong-version']:
   with self.subTest(profile=profile):
    code,d,err=self.invoke(profile=profile)
    self.assertNotEqual(code,99);self.assertIsNone(d);self.assertIn('Rebuild qt6-webengine-thirdparty',err)
 def test_rejects_invalid_merge_limits(self):
  for producer in [False,True]:
   for value in ['-1','abc','20;echo bad']:
    code,d,err=self.invoke(producer=producer,jumbo=value)
    self.assertNotEqual(code,99);self.assertIsNone(d);self.assertIn('nonnegative integer',err)
 def test_repackage_preserves_recorded_build_profile(self):
  with tempfile.TemporaryDirectory(prefix='qt-jumbo-repackage-') as name:
   root=Path(name);src=root/'src';src.mkdir()
   recorded={'qt_version':'6.11.2','build_type':'Release','jumbo_merge_limit':8}
   (src/'qtwebengine-build-profile-UCRT64.json').write_text(json.dumps(recorded))
   recipe=REPO/'mingw-w64-qt6-webengine-thirdparty/PKGBUILD'
   env=dict(os.environ,srcdir=str(src),pkgdir=str(root/'pkg'),MSYSTEM='UCRT64',MINGW_PREFIX='/ucrt64',MINGW_PACKAGE_PREFIX='mingw-w64-ucrt-x86_64',QTWEBENGINE_JUMBO='50')
   # Stop after the actual recipe installs its saved profile; no object fixtures.
   script='''set -e
source "$1"
calls=0
install() {
 calls=$((calls+1))
 if (( calls == 1 )); then command install "$@"; else return 77; fi
}
package_qt6-webengine-thirdparty
'''
   r=subprocess.run(['bash','-c',script,'bash',str(recipe)],env=env,capture_output=True,text=True,cwd=root)
   self.assertEqual(r.returncode,77,r.stderr)
   self.assertEqual(json.loads((root/'pkg/ucrt64/share/qt6-webengine-private/build-profile.json').read_text()),recorded)
if __name__=='__main__':unittest.main()
