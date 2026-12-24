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
* Profile firmware for SH68F90 keyboards with `pqmk profile`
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

## Profiling

[mcc51](https://github.com/postqmk/mcc51) keeps code that runs often fast, and makes the rest small. `pqmk profile` finds out which code that is: it builds the firmware, runs it in the [keebsim](https://github.com/postqmk/keebsim) simulator while idle, typing and showing each lighting effect, and stores the result next to the keyboard as `mcc51.profile`.

    pqmk profile -kb royal_kludge/rk87/sink87g_rgb -km default -km wireless -km pqp
    pqmk profile -kb royal_kludge/rk87/sink87g_rgb -km default -km wireless -km pqp --compare

Training images can be larger than normal firmware because the compiler disables outlining to count each block separately. On the RK87 and Sink87G, use firmware with the SH68F90 training limit for the full PQP build. If you keep the temporary files with `--keep`, use the training images only in the simulator.

The second command compares flash use and foreground polls per second with and without the stored profile. The Sink87G samples switches separately in an interrupt. If a function has changed, mcc51 reports it and falls back to estimates for that function. Refresh the profile after substantial changes.

Profiling requires mcc51 0.2.0 or later and `keebsim`. Put both on your `PATH` or set `MCC51` and `KEEBSIM` to their executable paths. For a keyboard unknown to keebsim, pass a board file with `--board`. Building with a stored profile only requires the compiler toolchain.

## Building

We follow PEP517, you can install using [build](https://pypi.org/project/build/):

Setup:

    python3 -m pip install --group dev

Build:

    python3 -m build

You can read more about working with PEP517 packages in the [Python Packaging User Guide](https://packaging.python.org/guides/distributing-packages-using-setuptools/#packaging-your-project).

## License

MIT, like the QMK CLI it is forked from. See [LICENSE](LICENSE).
