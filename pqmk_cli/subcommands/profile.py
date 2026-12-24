"""Profile a keyboard's firmware in the keebsim simulator, for mcc51.

mcc51 keeps code that runs often fast and makes the rest small. A profile tells it which is which.
"""
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from milc import cli
from pqmk_cli.helpers import AbsPath, is_qmk_firmware

# What a keyboard spends its time on. Sleeping and waking are too rare to count.
SITUATIONS = ('usb', 'usb-typing', 'wireless', 'wireless-typing')

# A key event is rare next to thousands of scan passes, but its latency is what the keyboard is for. Count code that runs while typing this many times.
TYPING_WEIGHT = 8


class ProfileError(Exception):
    pass


def find_program(name):
    """The full path of a program, from the variable that names it or the PATH."""
    command = os.environ.get(name.upper(), name)
    path = shutil.which(command)
    if not path:
        raise ProfileError(f'Cannot find {command}. Install {name} and put it on your PATH, or set {name.upper()} to its path.')
    return str(Path(path).absolute())


def run(command, **kwargs):
    """Run a command and return its output, or fail with the end of it."""
    result = subprocess.run([str(c) for c in command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
    if result.returncode:
        raise ProfileError(f'{shlex.join(map(str, command))} failed:\n{(result.stdout + result.stderr)[-3000:]}')
    # make may forward compiler diagnostics on either stream.
    for line in (result.stdout + '\n' + result.stderr).splitlines():
        if 'mcc51: note:' in line and 'older than' in line:
            cli.log.warning('%s', line)
    return result.stdout


def listing(text):
    """Parse the two columns of `keebsim --list`."""
    return dict((line.split(maxsplit=1) + [''])[:2] for line in text.splitlines() if line.strip())


class Profiler:
    def __init__(self, keyboard, board, situations, pool):
        self.keyboard = keyboard
        self.pool = pool
        self.mcc51 = find_program('mcc51')
        self.keebsim = find_program('keebsim')
        # Without arguments this only prints its usage. Older versions do not know the command.
        usage = subprocess.run([self.mcc51, 'profile'], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if 'usage: mcc51 profile' not in usage.stdout + usage.stderr:
            raise ProfileError(f'{self.mcc51} cannot make profiles. Install mcc51 0.2.0 or later.')
        self.board = board or self.find_board()
        known = listing(run([self.keebsim, '--list', '-b', self.board]))
        if missing := [s for s in situations or [] if s not in known]:
            raise ProfileError(f'Board {self.board} has no situation {", ".join(missing)}. It has: {", ".join(known)}.')
        # Each situation owns one counts file, including during typing reweighting.
        self.situations = list(dict.fromkeys(situations)) if situations else [s for s in SITUATIONS if s in known]

    def find_board(self):
        """The simulated board with the same name as the keyboard."""
        from qmk.info import info_json  # Only importable inside a firmware checkout

        name = info_json(self.keyboard).get('keyboard_name')
        boards = listing(run([self.keebsim, '--list']))
        for board, title in boards.items():
            if title.strip() == name:
                return board
        raise ProfileError(f'keebsim has no board called "{name}". Pass --board with a board file, or one of: {", ".join(boards)}.')

    def build(self, keymap, out, flags='', profile=''):
        """Build in a directory of its own, so .build keeps the normal image."""
        env = {k: v for k, v in os.environ.items() if not k.startswith('MCC51')}
        env['MCC51_LDFLAGS'] = flags
        # The hex goal does not copy the image into the firmware's root.
        run(['make', '-j4', f'{self.keyboard}:{keymap}:hex', 'SKIP_GIT=yes', 'MCS51_CC=mcc51', f'MCC51={self.mcc51}', f'BUILD_DIR={out}', f'MCC51_PROFILE={profile}'], env=env)
        image = out / f'{self.keyboard.replace("/", "_")}_{keymap}.hex'
        if not image.exists():
            raise ProfileError(f'The build of {self.keyboard}:{keymap} did not make {image.name}. Does this keyboard use mcc51?')
        return image

    def effects(self, image):
        """The RGB Matrix effects in this image, in the order of their modes."""
        if not re.search(r'\s_rgb_matrix_config\s', image.with_suffix('.map').read_text()):
            return []
        # The last line has the compiler's options, then the linker's.
        config = image.parent / f'obj_{image.stem}' / 'mcc51.txt'
        flags = itertools.takewhile(lambda f: not f.startswith('--'), shlex.split(config.read_text().splitlines()[-1]))
        unit = image.parent / 'effects.c'
        unit.write_text('#include "rgb_matrix.h"\n')
        text = run([self.mcc51, '-E', *flags, unit])
        modes = re.search(r'enum rgb_matrix_effects \{(.*?)\}', text, re.DOTALL)[1]
        names = re.findall(r'\bRGB_MATRIX_(\w+)\b', re.sub(r'(?m)^#.*$', '', modes))
        return [name for name in names if name not in ('NONE', 'EFFECT_MAX')]

    def runs(self, image):
        """The name and keebsim options of each run."""
        found = [(name, ['-s', name]) for name in self.situations]
        if 'usb' in self.situations:
            # rgb_config_t starts with enable:2, mode:6. Mode 0 is "none".
            for mode, name in enumerate(self.effects(image), 1):
                found.append((f'effect {name.lower()}', ['-s', 'usb', '--step', f'at 1500ms write rgb_matrix_config 1 {mode << 2 | 1}']))
        return found

    def simulate(self, image, options, counts=None):
        """Foreground polls per second, or None if this keymap does not support the situation."""
        command = [self.keebsim, image, '-b', self.board, '-j', *options]
        if counts:
            command += ['-c', counts]
        result = json.loads(run(command))
        # Without a radio driver, nothing happens in the wireless situations.
        return result['scans_per_second'] if result['configured'] or result['radio_packets'] else None

    def collect(self, keymaps, work, output):
        """Write one profile for all keymaps."""
        def one(keymap):
            out = work / keymap
            out.mkdir()
            image = self.build(keymap, out, f'--profile-map {out / "map"}')
            jobs = []
            for name, options in self.runs(image):
                counts = out / f'{name.replace(" ", "-")}.counts'
                jobs.append((name, counts, self.pool.submit(self.simulate, image, options, counts)))
            used = []
            for name, counts, job in jobs:
                rate = job.result()
                if rate is None:
                    cli.log.info('%s: %s: skipped, no connection', keymap, name)
                    continue
                cli.log.info('%s: %s: %d polls/s', keymap, name, rate)
                if name.endswith('typing'):
                    weigh_typing(out / 'map', counts)
                used.append(f'{out / "map"}:{counts}')
            return used

        with ThreadPoolExecutor(4) as builders:
            used = [run for keymap in builders.map(one, keymaps) for run in keymap]
        if not used:
            raise ProfileError('No situation connected to a host, so there is nothing to profile.')
        run([self.mcc51, 'profile', '-o', output, *used])
        cli.log.info('Wrote {fg_cyan}%s{fg_reset} (%d bytes)', output, output.stat().st_size)

    def compare(self, keymaps, work, profile):
        """Print the size and speed of each keymap without and with the profile."""
        def one(job):
            keymap, used = job
            out = work / f'{keymap}-{"with" if used else "without"}'
            out.mkdir()
            image = self.build(keymap, out, profile=used)
            size = int(re.search(r'ROM/EPROM/FLASH\s+\w+\s+\w+\s+(\d+)', image.with_suffix('.mem').read_text())[1])
            rates = {name: self.pool.submit(self.simulate, image, options) for name, options in self.runs(image)}
            return size, {name: rate.result() for name, rate in rates.items()}

        jobs = list(itertools.product(keymaps, ('', profile)))
        with ThreadPoolExecutor(4) as builders:
            results = dict(zip(jobs, builders.map(one, jobs)))
        for keymap in keymaps:
            (size0, rates0), (size1, rates1) = results[keymap, ''], results[keymap, profile]
            print(f'\n{keymap:40} {"without":>8} {"with":>8}')
            print(f'  {"flash bytes":38} {size0:8} {size1:8} {size1 - size0:+7}')
            for name, rate in rates0.items():
                if rate and rates1[name] is not None:
                    print(f'  {name + " polls/s":38} {rate:8} {rates1[name]:8} {100 * (rates1[name] / rate - 1):+6.1f}%')


def weigh_typing(profile_map, counts):
    """Rates are per pass of the main loop: record fewer passes."""
    main_loop = int(re.search(r'^pass (\w+)$', profile_map.read_text(), re.MULTILINE)[1], 16)
    rows = [line.split() for line in counts.read_text().splitlines()]
    counts.write_text(''.join(f'{at} {int(n) / (TYPING_WEIGHT if int(at, 16) == main_loop else 1):.6f}\n' for at, n in rows))


@cli.argument('-kb', '--keyboard', arg_only=True, required=True, help='The keyboard to profile.')
@cli.argument('-km', '--keymap', arg_only=True, action='append', required=True, help='A keymap to profile. Repeat it to cover several keymaps with one profile.')
@cli.argument('-b', '--board', arg_only=True, help='The keebsim board, or a board file. Default: the board with the name of the keyboard')
@cli.argument('-s', '--situation', arg_only=True, action='append', help='A keebsim situation to run. May be repeated. Default: %s, as far as the board has them' % ', '.join(SITUATIONS))
@cli.argument('-o', '--output', arg_only=True, type=AbsPath, help='The profile. Default: mcc51.profile in the directory of the keyboard')
@cli.argument('--compare', arg_only=True, action='store_true', help='Do not change the profile. Measure the firmware without and with it.')
@cli.argument('--keep', arg_only=True, type=AbsPath, help='A new directory to keep the images and counts in')
@cli.subcommand('Profile firmware in the keebsim simulator, to make it smaller and faster with mcc51.')
def profile(cli):
    """Build each keymap with mcc51, simulate it in several situations and record how often its code runs.
    """
    firmware = Path(os.environ['PQMK_HOME'])
    if not is_qmk_firmware(firmware):
        cli.log.error('No PQMK firmware at %s. Run `pqmk setup` or set PQMK_HOME.', firmware)
        return False

    keyboard_dir = firmware / 'keyboards' / cli.args.keyboard
    default_output = keyboard_dir / 'mcc51.profile'
    output = cli.args.output or default_output
    keymaps = list(dict.fromkeys(cli.args.keymap))
    board = cli.args.board
    if board and board.endswith('.toml'):
        board = str(AbsPath(board))
    try:
        if not keyboard_dir.is_dir():
            raise ProfileError(f'No keyboard {cli.args.keyboard} in {firmware}.')
        if 'MCC51_PROFILE' not in (firmware / 'platforms/mcs51/mcc51.mk').read_text():
            raise ProfileError(f'The firmware in {firmware} does not support MCC51_PROFILE.')
        if cli.args.compare and not output.exists():
            raise ProfileError(f'There is no profile at {output}.')
        with tempfile.TemporaryDirectory(prefix='pqmk-profile-') as tmp, ThreadPoolExecutor(os.cpu_count() or 4) as pool:
            profiler = Profiler(cli.args.keyboard, board, cli.args.situation, pool)
            cli.log.info('Simulating {fg_cyan}%s{fg_reset} as board {fg_cyan}%s{fg_reset}', cli.args.keyboard, profiler.board)
            work = cli.args.keep or Path(tmp)
            work.mkdir(parents=True, exist_ok=not cli.args.keep)
            if cli.args.compare:
                profiler.compare(keymaps, work, output)
            else:
                profiler.collect(keymaps, work, output)
    except (ProfileError, OSError) as e:
        cli.log.error('%s', e)
        return False
    if not cli.args.compare and (output != default_output or not uses_profile(keyboard_dir)):
        cli.log.info('To build with it, set MCC51_PROFILE in the rules.mk of the keyboard, or pass -e MCC51_PROFILE=%s to `pqmk compile`.', output)


def uses_profile(keyboard_dir):
    """Check the keyboard and its family for a profile assignment."""
    for directory in (keyboard_dir, *keyboard_dir.parents):
        if directory.name == 'keyboards':
            break
        rules = directory / 'rules.mk'
        if rules.is_file() and re.search(r'^[ \t]*MCC51_PROFILE[ \t]*[?:+]?=', rules.read_text(), re.MULTILINE):
            return True
    return False
