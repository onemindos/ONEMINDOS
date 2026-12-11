<!-- SPDX-License-Identifier: Apache-2.0 -->
# pypi2deb - how to convert Python library into Debian package

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=uC1cuqFiXlU |
| Event and speaker | DebConf17 (named in the archive link of the transcript header); speaker introduces himself as Piotr Zarowski from Poland |
| Length | 23 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a handy helper for packaging our own Python parts as .deb files, but old (2017) and not about the image itself |

## The answer first
The talk shows two tools that turn a Python library from PyPI (the Python download site) into a ready-made Debian source package. For OneMind this is a time-saver for packaging our Python capability gateway and any Python libraries it needs that Debian lacks. It does not change how we build the OS.

## What the talk says
- [00:30] Goal: stop writing a Debian package from scratch each time a new Python library must be packaged.
- [01:10] The tool grew out of an older one (called stdeb, an older converter that is no longer developed). The speaker wanted to convert whole repositories, so he wrote new scripts.
- [02:47] Two commands. One (py2dsp) makes a single Debian source package. The other (pypi2debian) converts a whole PyPI-style repository or a filtered part of it.
- [03:05] It reads PyPI metadata (home page, author, description, classifiers) and fills the Debian files with it. It handles Python 2, Python 3 and PyPy, and adds a documentation package when it finds Sphinx docs.
- [04:07] It plugs into normal Debian tooling (dh-python), reuses the Debian name if a library is already packaged, and guesses build dependencies.
- [04:47] It writes an ITP email (a "intent to package" announcement) but does not send it, so a human can review it first.
- [07:46] "Profiles" set team rules, for example the Debian Python Modules Team layout with git setup. Profiles for other teams exist but the speaker says they are probably out of date.
- [09:11] The whole-repository tool can hand its results to a builder such as sbuild: pointed at unstable it builds for unstable, and with a stable or derivative chroot it builds for that.
- [11:53] Customising: per-package overrides, Jinja templates for control, rules and the ITP mail, pre and post hook scripts, and (at [14:45]) a way to point at a private PyPI-compatible server.
- [07:11] It can also start from a tarball you already have, or from unpacked sources with a partly written debian directory, and fills in only what is missing.
- [09:41] You can filter by PyPI classifiers (for example only Linux-compatible projects). By default it makes one binary package per Python interpreter the upstream claims to support; an option limits it to Python 3 only.
- [19:44] Live demo: it detected both Python 2 and Python 3 packages, produced a full ITP mail, and the package built. The speaker admitted it still needs polish.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Try the tool to bootstrap .deb packaging for our own Python code | Watch | Our own .deb packages (capability gateway) | Useful starter; output still needs human review and modern Debian Python rules (our note: pybuild and dh-python are now the norm) |
| Use a private-index setting for our own Python kits | Not for us | Signed add-on kits | (our note) Kits are not built from a PyPI mirror; no need today |

## Debian packages, tools and commands named
- pypi2debian (package name pypi2deb, UNCERTAIN spelling), py2dsp
- stdeb (older, no longer developed)
- dh-python, python-debian library
- sbuild, git-dpm (UNCERTAIN: "git DPM"), git-buildpackage
- Jinja templates, Sphinx
- ITP email (intent to package bug)

## One line from the talk
"You don't have to do everything from scratch."
