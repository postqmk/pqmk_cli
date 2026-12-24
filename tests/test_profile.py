"""Profile generation and comparison without an installed 8051 toolchain."""
import io
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

with patch.dict(os.environ, ORIG_CWD=os.getcwd(), PQMK_HOME=os.getcwd()):
    from pqmk_cli.subcommands import profile


class ProfileTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def test_stale_profile_note_survives_successful_build(self):
        note = 'mcc51: note: stored.profile is older than 1 function: matrix_scan'
        for stdout, stderr in [('ok', note), ('ok\n' + note, '')]:
            result = subprocess.CompletedProcess(['make'], 0, stdout, stderr)
            with patch.object(profile.subprocess, 'run', return_value=result), patch.object(profile, 'cli') as cli:
                self.assertEqual(profile.run(['make']), stdout)
                cli.log.warning.assert_called_once_with('%s', note)

    def profiler(self, situations=None):
        pool = ThreadPoolExecutor(2)
        self.addCleanup(pool.shutdown)
        usage = subprocess.CompletedProcess([], 1, '', 'usage: mcc51 profile')
        with patch.object(profile, 'find_program', side_effect=str), patch.object(profile.subprocess, 'run', return_value=usage), patch.object(profile, 'run', return_value='usb\nusb-typing\nwireless'):
            return profile.Profiler('test', 'test-board', situations, pool)

    def test_repeated_situations_share_one_counts_file(self):
        profiler = self.profiler(['usb-typing', 'wireless', 'usb-typing'])
        runs = profiler.runs(self.work / 'test.hex')
        self.assertEqual([name for name, _ in runs], ['usb-typing', 'wireless'])

    def test_profile_inherited_from_keyboard_family(self):
        family = self.work / 'keyboards' / 'vendor' / 'family'
        board = family / 'model'
        board.mkdir(parents=True)
        (self.work / 'rules.mk').write_text('MCC51_PROFILE = outside.profile\n')
        (board / 'rules.mk').write_text('# MCC51_PROFILE = disabled.profile\n')
        self.assertFalse(profile.uses_profile(board))
        (family / 'rules.mk').write_text('MCC51_PROFILE ?= $(KEYBOARD_PATH_1)/mcc51.profile\n')
        self.assertTrue(profile.uses_profile(board))

    def test_shared_profile_weights_typing_and_skips_disconnected_runs(self):
        profiler = self.profiler()

        def build(keymap, out, flags):
            self.assertEqual(flags, f'--profile-map {out / "map"}')
            (out / 'map').write_text('pass 00af\n')
            image = out / f'{keymap}.hex'
            image.with_suffix('.map').write_text('')
            return image

        def simulate(image, options, counts):
            counts.write_text('00af 80\n00b0 16\n')
            return None if options[-1] == 'wireless' else 1000

        output = self.work / 'board.profile'
        with patch.object(profiler, 'build', build), patch.object(profiler, 'simulate', simulate), patch.object(profile, 'run') as run:
            run.side_effect = lambda command: output.touch()
            profiler.collect(['default', 'pqp'], self.work, output)
        inputs = []
        for keymap in ('default', 'pqp'):
            folder = self.work / keymap
            self.assertEqual((folder / 'usb.counts').read_text(), '00af 80\n00b0 16\n')
            self.assertEqual((folder / 'usb-typing.counts').read_text(), '00af 10.000000\n00b0 16.000000\n')
            inputs.extend(f'{folder / "map"}:{folder / name}.counts' for name in ('usb', 'usb-typing'))
        run.assert_called_once_with(['mcc51', 'profile', '-o', output, *inputs])

    def test_compare_uses_both_builds_and_preserves_profile(self):
        profiler = self.profiler()
        stored = self.work / 'board.profile'
        stored.write_text('original')

        def build(keymap, out, profile):
            image = out / f'{keymap}.hex'
            image.with_suffix('.map').write_text('')
            image.with_suffix('.mem').write_text(f'ROM/EPROM/FLASH 0 0 {900 if profile == stored else 1000}')
            return image

        report = io.StringIO()
        with patch.object(profiler, 'build', build), patch.object(profiler, 'simulate', return_value=2000), redirect_stdout(report):
            profiler.compare(['default'], self.work, stored)
        self.assertIn('flash bytes 1000 900 -100', ' '.join(report.getvalue().split()))
        self.assertIn('usb polls/s', report.getvalue())
        self.assertEqual(stored.read_text(), 'original')
