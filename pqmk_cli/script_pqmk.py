#!/usr/bin/env python3
"""CLI wrapper for running PQMK commands.

This program can be run from anywhere, with or without a PQMK firmware repository. If one can be located we will use it to augment our available subcommands.

PQMK keeps its own config file (~/.config/pqmk/pqmk.ini) and reads PQMK_HOME/PQMK_USERSPACE, so it can be installed next to the `qmk` command without either affecting the other. The firmware itself still expects QMK_HOME/QMK_USERSPACE, which are exported from the PQMK values.
"""
import os
from pathlib import Path
import shlex
import subprocess
import sys
from platform import platform
from traceback import print_exc

import milc
import platformdirs

from . import __version__
from .helpers import find_qmk_firmware, is_qmk_firmware, find_qmk_userspace, is_qmk_userspace


def _get_default_distrib_path():
    if 'windows' in platform().lower():
        try:
            result = milc.cli.run(['cygpath', '-w', '/opt/qmk'])
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception:
            pass

    return platformdirs.user_data_dir('qmk')


# Ensure the QMK distribution is on the `$PATH` if present. PQMK shares it with the `qmk` command, so both use the same toolchains. This must be kept in sync with the firmware.
QMK_DISTRIB_DIR = Path(os.environ['QMK_DISTRIB_DIR'] if 'QMK_DISTRIB_DIR' in os.environ else _get_default_distrib_path())
if QMK_DISTRIB_DIR.exists():
    os.environ['PATH'] = str(QMK_DISTRIB_DIR / 'bin') + os.pathsep + os.environ['PATH']

# Prepend any user-defined path prefix
if 'QMK_PATH_PREFIX' in os.environ:
    os.environ['PATH'] = os.environ['QMK_PATH_PREFIX'] + os.pathsep + os.environ['PATH']

milc.cli.milc_options(name='pqmk', version=__version__)
milc.EMOJI_LOGLEVELS['INFO'] = '{fg_blue}Ψ{style_reset_all}'

# These must happen after the milc.milc_options() call
import milc.subcommand.config  # noqa: E402, must come after milc.milc_options()


@milc.cli.entrypoint('CLI wrapper for running PQMK commands.')
def qmk_main(cli):
    """The function that gets run when there's no subcommand.
    """
    cli.print_help()


def run_cmd(*command):
    """Run a command in a subshell.
    """
    if 'windows' in milc.cli.platform.lower():
        safecmd = map(shlex.quote, command)
        safecmd = ' '.join(safecmd)
        command = [os.environ['SHELL'], '-c', safecmd]

    return subprocess.run(command)


# Python setuptools entrypoint
def main():
    """Setup the environment before dispatching to the entrypoint.
    """
    # Warn if they use an outdated python version
    if sys.version_info < (3, 10):
        print('Warning: Your Python version is out of date! Some subcommands may not work!')
        print('Please upgrade to Python 3.10 or later.')

    # Environment setup
    qmk_userspace = find_qmk_userspace()
    qmk_firmware = find_qmk_firmware()
    # Values inherited for the `qmk` command must not leak into the firmware; only the PQMK ones are exported.
    os.environ.pop('QMK_USERSPACE', None)
    os.environ.pop('PQMK_USERSPACE', None)
    if is_qmk_userspace(qmk_userspace):
        os.environ['PQMK_USERSPACE'] = os.environ['QMK_USERSPACE'] = str(qmk_userspace)
    os.environ['PQMK_HOME'] = os.environ['QMK_HOME'] = str(qmk_firmware)
    os.environ['ORIG_CWD'] = os.getcwd()

    import pqmk_cli.subcommands  # noqa: F401

    # Check out and initialize the firmware environment
    if is_qmk_firmware(qmk_firmware):
        # All subcommands are run relative to the firmware root to make it easier to use the right copy of the firmware.
        os.chdir(str(qmk_firmware))
        sys.path.append(str(qmk_firmware / 'lib/python'))

        try:
            import qmk.cli  # noqa: F401

        except ImportError as e:
            if qmk_firmware.name != 'pqmk_firmware':
                print('Warning: %s does not end in "pqmk_firmware". Do you need to set PQMK_HOME to "%s/pqmk_firmware"?' % (qmk_firmware, qmk_firmware))

            print('Error: %s: %s', (e.__class__.__name__, e))
            print_exc()
            sys.exit(1)

    # Call the entrypoint
    return_code = milc.cli()

    if return_code is False:
        exit(1)

    elif return_code is not True and isinstance(return_code, int):
        if return_code < 0 or return_code > 255:
            milc.cli.log.error('Invalid return_code: %d', return_code)
            exit(255)

        exit(return_code)

    exit(0)
