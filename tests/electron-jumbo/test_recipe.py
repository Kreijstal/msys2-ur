"""Exercise the Electron recipe's real Ninja argument construction."""
from pathlib import Path
import json,os,subprocess,tempfile,unittest

REPO=Path(__file__).resolve().parents[2]
class Recipe(unittest.TestCase):
 def test_ninja_jobs_and_override(self):
  for override,expected in [(None,['-j4']),('-j2 -l2',['-j2','-l2'])]:
   with self.subTest(override=override),tempfile.TemporaryDirectory(prefix='electron-jobs-') as name:
    root=Path(name);src=root/'src';src.mkdir()
    (src/'args.gn').write_bytes((REPO/'mingw-w64-electron/args.gn').read_bytes())
    env=dict(os.environ,srcdir=str(src),MINGW_PREFIX=str(root/'prefix'),MINGW_PACKAGE_PREFIX='mingw-w64-ucrt-x86_64',CAPTURE=str(root/'capture.json'))
    env.pop('NINJAFLAGS',None)
    if override is not None:env['NINJAFLAGS']=override
    script=r'''set -e
source "$1"
nproc() { echo 4; }
cygpath() { printf '%s\n' "${@: -1}"; }
check_buildoption() { return 1; }
gn() { return 0; }
python() { return 0; }
ninja() {
 /usr/bin/python3 - "$@" <<'CAPTURE'
import json,os,sys
from pathlib import Path
Path(os.environ['CAPTURE']).write_text(json.dumps({'args':sys.argv[1:],'node':os.environ['NODEJS_EXECUTABLE']}))
CAPTURE
}
build
'''
    r=subprocess.run(['bash','-c',script,'bash',str(REPO/'mingw-w64-electron/PKGBUILD')],env=env,cwd=root,capture_output=True,text=True)
    self.assertEqual(r.returncode,0,r.stderr)
    d=json.loads((root/'capture.json').read_text())
    self.assertEqual(d['args'],[*expected,'-C',str(src/'out'),'electron'])
    self.assertEqual(d['node'],str(root/'prefix/bin/node.exe'))
    args=(src/'out/args.gn').read_text()
    self.assertIn('use_jumbo_build=true',args)
    self.assertIn('jumbo_file_merge_limit=50',args)
    self.assertIn('jumbo_build_excluded=["//base:base"]',args)
if __name__=='__main__':unittest.main()
