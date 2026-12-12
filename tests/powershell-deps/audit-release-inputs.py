"""Compare a built PowerShell package to a snapshot of its pacman repositories.

Pass a snapshot directory containing sync/*.db, the output of
gh release view msys2ur-PREFIX --json assets in PREFIX.json and matching native
archives under cache/. Use --download to fetch missing archives from GitHub.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import zipfile


def digest(data):
    return sha256(data).hexdigest()


def read_archive(path):
    raw = subprocess.check_output(['zstd', '-dc', path])
    with tarfile.open(fileobj=BytesIO(raw)) as archive:
        return {entry.name: archive.extractfile(entry).read()
                for entry in archive if entry.isfile()}


def audit(root, prefix, package, config, download):
    tag = 'msys2ur-' + prefix
    assets = {a['name']: a['digest'] for a in json.loads((root / (prefix + '.json')).read_text())['assets']
              if a['state'] == 'uploaded'}
    db = root / 'sync' / (tag + '.db')
    assert assets[db.name] == 'sha256:' + digest(db.read_bytes())
    index = {}
    for key, raw in read_archive(db).items():
        if key.endswith('/desc'):
            fields = raw.decode().splitlines()
            name, version, filename, checksum = [
                fields[fields.index('%' + field + '%') + 1]
                for field in ('NAME', 'VERSION', 'FILENAME', 'SHA256SUM')]
            assert name not in index
            index[name] = version, filename, checksum

    data = read_archive(package)
    base = prefix + '/share/doc/powershell/'
    closure = json.loads(data[base + 'license-closure.json'])
    binaries = json.loads(data[base + 'application-source-payload.json'])['binary_assets']
    requirements = [line.split(' = ', 1)[1] for line in data['.PKGINFO'].decode().splitlines()
                    if line.startswith(('depend = ', 'makedepend = ', 'checkdepend = '))]
    assert requirements and all(not any(c in spec.split('>=')[0] for c in '<=>') for spec in requirements)

    def transaction(action, targets, allow_failure=False):
        result = subprocess.run(['pacman', '--config', config, action,
                                 '--noconfirm', '--print-format', '%r %n %v %f', *targets],
                                capture_output=True, text=True, env={**os.environ, 'LC_ALL': 'C'})
        if result.returncode and not allow_failure:
            raise RuntimeError(result.stderr)
        return result

    full = transaction('-Sp', requirements, True)
    errors = full.stderr.splitlines()
    marker = 'error: target not found: '
    assert all(line.startswith(marker) for line in errors), errors
    blocked = [line[len(marker):] for line in errors]
    assert bool(full.returncode) == bool(blocked)
    assert set(blocked) <= set(requirements)
    remaining = transaction('-Sp', [spec for spec in requirements if spec not in blocked])
    relaxed = transaction('-Sp', [spec.split('>=')[0] for spec in requirements])
    runtime = transaction('-Up', [package])
    selected = {}
    for row in relaxed.stdout.splitlines():
        repo, name, version, filename = row.split()
        if repo == tag:
            assert index[name][:2] == (version, filename)
            assert assets[filename] == 'sha256:' + index[name][2]
            selected[name] = version

    differences = {}
    for name, version in closure['exact_build_package_versions'].items():
        if selected.get(name) != version:
            differences[name] = dict(build=version, published=selected.get(name))
    changed = {}
    compared = set()
    for nuget, info in closure['source_nuget_archives'].items():
        owner = info['native_owner']
        assert owner in selected, owner
        _, filename, checksum = index[owner]
        file = root / 'cache' / filename
        assert file.parent == root / 'cache' and Path(nuget).name == nuget
        if download and not file.exists():
            with tempfile.TemporaryDirectory(dir=file.parent) as temp:
                subprocess.run(['gh', 'release', 'download', tag, '--repo', 'Kreijstal/msys2-ur',
                                '--pattern', filename, '--dir', temp], check=True)
                candidate = Path(temp) / filename
                assert digest(candidate.read_bytes()) == checksum, filename
                candidate.rename(file)
        assert digest(file.read_bytes()) == checksum, filename
        members = read_archive(file)
        blob = members[prefix + '/lib/dotnet/library-packs/' + nuget]
        unmatched = []
        with zipfile.ZipFile(BytesIO(blob)) as archive:
            assert archive.testzip() is None
            for name, record in binaries.items():
                for source in record.get('installed_source_archives', []):
                    if source['archive'] != nuget:
                        continue
                    assert digest(data[prefix + '/lib/powershell/7/' + name]) == record['sha256']
                    compared.add(name)
                    asset = source['asset']
                    if asset not in archive.namelist() or digest(archive.read(asset)) != record['sha256']:
                        unmatched.append(name)
        if digest(blob) != info['sha256'] or unmatched:
            changed[nuget] = dict(filename=filename, build_sha256=info['sha256'],
                                  published_sha256=digest(blob), different_dlls=unmatched)
    assert compared == {k for k, v in binaries.items() if v.get('installed_source_archives')}
    return dict(package=package.name, sha256=digest(package.read_bytes()),
                declared_requirements=len(requirements), unresolved=blocked,
                resolved_without_blocked=len(remaining.stdout.splitlines()),
                resolved_by_name=len(relaxed.stdout.splitlines()),
                verified_release_asset_digests=len(selected),
                runtime_dependencies=[Path(row.split(' ', 3)[3]).name for row in runtime.stdout.splitlines()
                                      if not row.startswith('local ')],
                exact_version_differences=differences,
                source_archives_checked=len(closure['source_nuget_archives']),
                bundled_dlls_compared=len(compared), source_differences=changed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('clang64', type=Path)
    parser.add_argument('ucrt64', type=Path)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    root = args.snapshot.resolve()
    if not __debug__:
        parser.error('Run with Python assertions enabled')
    if args.download:
        (root / 'cache').mkdir(exist_ok=True)
    databases = ['ucrt64', 'clang64', 'msys', 'msys2ur-ucrt64', 'msys2ur-clang64']
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / 'local').mkdir()
        (work / 'sync').symlink_to(root / 'sync')
        config = work / 'pacman.conf'
        config.write_text(f'[options]\nArchitecture = x86_64\nDBPath = {work}\n'
                          'SigLevel = Never\n' + ''.join(
                              f'[{db}]\nServer = file:///unused\n' for db in databases))
        report = {
            'databases': {db: digest((root / 'sync' / (db + '.db')).read_bytes()) for db in databases},
            'environments': {p: audit(root, p, getattr(args, p).resolve(), config, args.download)
                             for p in ('clang64', 'ucrt64')}}
    print(json.dumps(report, indent=2))
