<!-- SPDX-License-Identifier: Apache-2.0 -->
# Packaging Python modules and applications

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FQExuiv6Q9A |
| Event and speaker | DebConf10 (from the archive link); speaker introduced as Piotr Ozarowski, of the Debian Python packaging teams |
| Length | 52 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — the rules for putting Python into .deb files still apply, but the tools shown (Python 2 era helpers) are obsolete |

## The answer first
This talk explains how Debian packages Python code, as of 2010 (Python 2.6, first Python 3). The tools are old, but three rules survive: name Python 3 packages python3-<module>, install into Debian's own directories, and put application code in a private directory. Our capability gateway is FastAPI, so this is background for packaging it as a .deb.

## What the talk says
- [01:30] Python 2 and Python 3 are treated as two separate languages with two separate stacks. [08:20] Python 3 binary packages get a "python3-" prefix, named after the importable module rather than the upstream project (unless the package ships several modules).
- [04:00] Tell users not to run easy_install as root: it makes a mess and cannot uninstall. For a missing package, "pypi-install" downloads from PyPI and builds a real .deb instead, so it can be removed cleanly. "py2dsc" turns a PyPI tarball into a Debian source package skeleton (more Python-aware than dh_make). The set of tools is called stdeb.
- [10:00] Packages declare which Python versions they support in the source control file. "pyversions" reads this and tells the build which versions to build extensions for. [21:00] Do not use "all"; set the lowest version you really tested.
- [13:30] Install files where Debian expects them. In Debian's Python 2.6 the default install prefix becomes /usr/local and the system Python looks in "dist-packages", while a Python compiled by the user keeps "site-packages", so the two no longer clash.
- [17:00] For applications (not libraries), install code into a private directory under /usr/share/<package>. This avoids polluting the shared module namespace, where common module names would collide.
- [19:00] Two older helpers (python-central, python-support) kept files in one place and made symlinks at install time. [27:00] He advises python-support as the usual choice (python-central only when sharing a namespace with other packages). Known problems: a Lenny-era bug left stale compiled .pyc files after upgrades [24:40], and update-python-modules is slow [30:00].
- [32:00] His new helpers dh_python2 and dh_python3 ship everything finished inside the package: no install-time steps, daemons can start from maintainer scripts. Cost: architecture-independent packages must be rebuilt when a new Python version is added (he says dh_python3 avoids this). They also translate upstream dependency metadata into Debian dependencies, with override files [39:30].
- [36:20] dh_python2 keeps the same file locations at build time and install time, so GDB finds debug files (it could not with python-support). Python files that are missing a compiled .pyc still run from source, so upgrades are fast [33:50].
- [50:30] Python 3 files must go in their own binary package, and python-support and python-central cannot handle Python 3, so dh_python3 is the only helper for it.
- [46:00] Coming Python changes (PEP 3147 "__pycache__", PEP 3149 version tags, PEP 384 stable ABI) would let one directory serve many Python versions.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Package the capability gateway as a .deb that installs its code in a private directory and uses debhelper's Python helper (dh_python3; pybuild is our note, not in the talk) | Adapt | Our own .deb packages, gateway | Private directory rule is from the talk [17:00]; it keeps names from clashing, and a .deb keeps the read-only root clean and removable (our note) |
| Never use pip as root on the box; if a Python library is missing, package it | Adapt | Image build, Debian native first | The talk warns against easy_install as root (messy, cannot uninstall) and offers pypi-install; applying it to pip and read-only images is our note |
| Name any Python library .deb python3-<module> | Take | Our own .deb packages | Debian policy from this talk |
| Python 2 helpers, python-support, python-central, pycentral fields | Not for us | none | Removed from Debian long ago (our note) |

## Debian packages, tools and commands named
- stdeb, pypi-install, py2dsc, dh_make
- dh_python2, dh_python3, python-support, python-central, update-python-modules, pyversions
- python-all, python-all-dev, python-dbg, debhelper, cdbs, dh sequencer
- pydist files, PEP 3147, PEP 3149, PEP 384; setuptools, easy_install, GDB

## One line from the talk
"Packaging Python applications and modules are not that scary after all."
