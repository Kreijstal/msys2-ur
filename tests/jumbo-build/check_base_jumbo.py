"""Compare the C159 SDK's compiled base units with a browser's generated units."""
import argparse
import re
import sys
from pathlib import Path


def check(base, browser):
    graph = (base / 'obj/base/base.ninja').read_text(encoding='utf-8')
    inputs = re.findall(r'^build .*?: cxx (\S+)', graph, re.MULTILINE)
    units = [name for name in inputs if name.startswith('gen/base/base_jumbo_')]
    if not units:
        raise ValueError('No base jumbo sources in the SDK Ninja graph')

    separate = ('sampling_heap_profiler/sampling_heap_profiler.cc',
                'task/single_thread_task_runner.cc',
                'threading/platform_thread_metrics_win.cc')
    failed = False
    for source in separate:
        if not any(path.endswith('/base/' + source) for path in inputs):
            print(f'No separate SDK compile step for {source}')
            failed = True

    for name in units:
        expected = (base / name).read_bytes()
        actual = (browser / name).read_bytes()
        for source in separate:
            if f'/base/{source}"'.encode() in expected:
                print(f'{source} also included in SDK {name}')
                failed = True
        if actual != expected:
            print(f'Mismatch in {name}')
            sdk_lines = set(expected.splitlines())
            browser_lines = set(actual.splitlines())
            for label, lines in [('SDK', sdk_lines - browser_lines),
                                 ('browser', browser_lines - sdk_lines)]:
                for line in sorted(lines):
                    if line.startswith(b'#include'):
                        print(f'  {label} only  {line.decode("utf-8")}')
            failed = True
    if not failed:
        print(f'PASS  {len(units)} matching base jumbo files and {len(separate)} separate compile steps')
    return int(failed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base_out', type=Path)
    parser.add_argument('browser_out', type=Path)
    args = parser.parse_args()
    try:
        sys.exit(check(args.base_out, args.browser_out))
    except (OSError, ValueError) as error:
        parser.error(str(error))
