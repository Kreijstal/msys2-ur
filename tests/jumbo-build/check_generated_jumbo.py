"""Check Chromium's generated jumbo inputs against its unmerged Ninja graph.

Generate both graphs first with identical arguments apart from jumbo settings.
This only runs the merge actions, without compiling or linking the browser.
"""
import argparse
import json
import posixpath
import re
import subprocess
from collections import Counter
from pathlib import Path

LABELS = {
    'content/browser': 'browser',
    'extensions/browser': 'browser_sources',
    'net': 'net',
    'services/network': 'network_service',
    'third_party/blink/renderer/core': 'core',
    'third_party/blink/renderer/platform': 'platform',
}


def sources(out, folder, target):
    text = (out / 'obj' / folder / (target + '.ninja')).read_text(encoding='utf-8')
    return re.findall(r'^build .*?: cxx (\S+\.(?:cc|cpp))(?=\s|$)', text.replace('$\n', ''), re.MULTILINE)


def check_inputs(out, merged, separate, baseline, source_root):
    # The merge script hashes relative paths. Even an identical list of files
    # will group differently if the source tree is renamed to "src".
    inputs = list(separate)
    standalone = set(separate)
    for name in merged:
        unit = (out / name).read_text(encoding='utf-8')
        includes = re.findall(r'^#include "([^"]+)"', unit, re.MULTILINE)
        if not includes:
            raise ValueError(f'No C++ inputs found in {name}')
        overlap = standalone.intersection(includes)
        if overlap:
            raise ValueError(f'{name} also includes separately compiled {sorted(overlap)}')
        inputs.extend(includes)

    for path in inputs:
        if not path.startswith((source_root, 'gen/')):
            raise ValueError(f'Found {path}, expected sources under {source_root} or gen/')
    expected, actual = Counter(baseline), Counter(inputs)
    if actual != expected:
        missing = list((expected - actual).elements())[:3]
        extra = list((actual - expected).elements())[:3]
        raise ValueError(f'Inputs differ from baseline, missing {missing}, extra {extra}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-out', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--exclusions', type=Path, required=True)
    parser.add_argument('--recipe', type=Path,
                        default=Path(__file__).resolve().parent.parent.parent / 'tests/previous-recipes/mingw-w64-chromium/PKGBUILD')
    parser.add_argument('--ninja', default='ninja')
    parser.add_argument('--result', type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.exclusions.read_text(encoding='utf-8'))
    exclusions = data.get('excluded_sources', data)
    recipe = args.recipe.read_text(encoding='utf-8')
    version = re.search(r'^pkgver=([0-9.]+)$', recipe, re.MULTILINE)
    if not version:
        parser.error(f'Cannot read Chromium version from {args.recipe}')
    source = re.search(r'^_src="([^"]+)"$', recipe, re.MULTILINE)
    if not source:
        parser.error(f'Cannot read Chromium source directory from {args.recipe}')
    source_root = '../' + source[1].replace('${pkgver}', version[1]) + '/'

    results, groups, generated = {}, {}, []
    for folder, target in LABELS.items():
        before = sources(args.baseline_out, folder, target)
        after = sources(args.out, folder, target)
        prefix = f'gen/{folder}/{target}_jumbo_'
        merged = [s for s in after if s.startswith(prefix)]
        separate = [s for s in after if not s.startswith(prefix)]
        if not merged or len(after) >= len(before):
            parser.error(f'No reduction for {folder}, {len(before)} -> {len(after)}')
        for excluded in exclusions[folder]:
            path = excluded[2:] if excluded.startswith('//') else posixpath.normpath(folder + '/' + excluded)
            if source_root + path not in separate:
                parser.error(f'No separate compile step for {path} under {source_root}')
        groups[folder] = (merged, separate, before)
        generated.extend(merged)
        results[f'//{folder}:{target}'] = {
            'before_CXX_translation_units': len(before),
            'after_CXX_translation_units': len(after),
            'jumbo_translation_units': len(merged),
        }

    subprocess.run([args.ninja, '-C', str(args.out), '-j2', *generated], check=True)
    for folder, group in groups.items():
        try:
            check_inputs(args.out, *group, source_root)
        except ValueError as error:
            parser.error(f'{folder} — {error}')

    result = {
        'passed': True,
        'target_results': results,
        'jumbo_generation_exit_code': 0,
        'source_root': source_root,
        'all_exclusions_absent_from_merged_sources': True,
        'excluded_sources': exclusions,
    }
    args.result.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('PASS', sum(v['before_CXX_translation_units'] for v in results.values()),
          '->', sum(v['after_CXX_translation_units'] for v in results.values()),
          'C++ units,', len(generated), 'generated jumbo units')


if __name__ == '__main__':
    main()
