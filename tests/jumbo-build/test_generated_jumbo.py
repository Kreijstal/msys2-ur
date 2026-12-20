"""Regression cases for paths and duplicate inputs in the Chromium package."""
import tempfile
import unittest
from pathlib import Path

from check_generated_jumbo import check_inputs


class GeneratedJumboTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.root = '../chromium-159.0.8154.34/'
        self.separate = self.root + 'net/standalone.cc'
        self.merged = self.root + 'net/merged.cc'
        self.generated = 'gen/net/generated.cc'
        self.baseline = [self.separate, self.merged, self.generated]

    def check(self, *inputs, baseline=None):
        unit = 'net_jumbo_1.cc'
        (self.out / unit).write_text(''.join(f'#include "{path}"\n' for path in inputs))
        check_inputs(self.out, [unit], [self.separate], baseline or self.baseline, self.root)

    def test_valid_package_layout(self):
        self.check(self.generated, self.merged)

    def test_wrong_root_even_when_baseline_matches(self):
        shadow = '../src/net/merged.cc'
        with self.assertRaisesRegex(ValueError, 'expected sources under'):
            self.check(shadow, self.generated, baseline=[self.separate, shadow, self.generated])

    def test_duplicate_masks_missing_file(self):
        with self.assertRaisesRegex(ValueError, 'differ from baseline'):
            self.check(self.merged, self.merged)

    def test_excluded_source_reappears(self):
        with self.assertRaisesRegex(ValueError, 'separately compiled'):
            self.check(self.merged, self.generated, self.separate)


if __name__ == '__main__':
    unittest.main()
