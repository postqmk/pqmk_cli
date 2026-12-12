# PQMK CLI

> A program to help users work with [PQMK](https://github.com/postqmk/pqmk_firmware), the post-QMK keyboard firmware. No lattices were harmed.

`pqmk` is a fork of the [QMK CLI](https://github.com/qmk/qmk_cli). It works the same way and takes the same subcommands, but it keeps its own settings, so it can be installed next to the `qmk` command without either affecting the other:

| | `qmk` | `pqmk` |
|---|---|---|
| Config file | `~/.config/qmk/qmk.ini` | `~/.config/pqmk/pqmk.ini` |
| Firmware location | `QMK_HOME`, default `~/qmk_firmware` | `PQMK_HOME`, default `~/pqmk_firmware` |
| Userspace | `QMK_USERSPACE`, default `~/qmk_userspace` | `PQMK_USERSPACE`, default `~/pqmk_userspace` |
| `setup` / `clone` default | `qmk/qmk_firmware` (`master`) | `postqmk/pqmk_firmware` (`main`) |

The PQMK firmware still uses the `QMK_*` names internally; `pqmk` exports `QMK_HOME` and `QMK_USERSPACE` from its own values, and never reads the ones set for `qmk`. Both commands share QMK's toolchain distribution directory.

## Features

* Interact with your PQMK tree from any location
* Use `pqmk clone` to pull down a PQMK fork
* Set up your build environment with `pqmk setup`
* Use `pqmk console` to get debugging information from your keyboard(s)
* Check that your environment is correctly set up with `pqmk doctor`
* Integrates with the firmware for additional functionality:
    * `pqmk compile`
    * `pqmk info`
    * `pqmk flash`
    * `pqmk lint`
    * ...and many more!

## Installing

`pqmk` isn't on PyPI yet. Install it from a checkout, for example with [pipx](https://pipx.pypa.io/):

    pipx install /path/to/pqmk_cli

If the firmware's Python requirements are already installed system-wide (for example because `qmk` is installed through your distribution), add `--system-site-packages` so `pqmk` can use them.

Then:

    pqmk setup

## Building

We follow PEP517, you can install using [build](https://pypi.org/project/build/):

Setup:

    python3 -m pip install --group dev

Build:

    python3 -m build

You can read more about working with PEP517 packages in the [Python Packaging User Guide](https://packaging.python.org/guides/distributing-packages-using-setuptools/#packaging-your-project).

## License

MIT, like the QMK CLI it is forked from. See [LICENSE](LICENSE).
