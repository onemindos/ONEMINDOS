<!-- SPDX-License-Identifier: Apache-2.0 -->
# Linux Capabilities

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YFgkNq4Mc6w |
| Event and speaker | DebConf12 (from the archive link in the transcript header); speaker name not stated in the talk |
| Length | 36 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear primer on giving programs one small power instead of full root; directly useful for our daemons and a hardened image |

## The answer first
Linux capabilities split "root" into about 35 small powers. A program can be given only the one it needs, such as opening a network port below 1024, instead of running as full root. For OneMind this is a cheap hardening step for our Go daemon, gateway and network tools, and the talk lists the traps.

## What the talk says
- [01:06] Classic Unix is all or nothing: root can do everything, a normal user nothing. The setuid bit (run a file as its owner) gives full power for a moment. Capabilities allow far finer control.
- [02:25] Example: ping only needs to open a raw network socket. With that single capability it needs no setuid bit.
- [04:40] Capabilities exist in the kernel since 2.2 and became practical around 2.6.24 (UNCERTAIN, garbled in the transcript). They are stored as extended file attributes, so they do not work on filesystems without those (the talk names NFS).
- [05:09] Tools: getcap and setcap (set or read a file's capabilities), plus the libcap-ng-utils set (netcap, filecap, pscap) to see which running processes and files hold capabilities.
- [08:58] Wireshark is a good case: give only the capture helper (dumpcap) the sniffing capability, so a normal user can capture without running the whole big parser as root.
- [12:31] Each process has a permitted set (the toolbox), an effective set (in hand) and a third set for what a new program may receive. A PAM module (libpam-cap) can hand capabilities to a login user.
- [15:07] A small Python web server using libcap-ng drops all capabilities except binding low ports. If it is hacked, the attacker gets very little.
- [18:05] Traps: some capabilities equal root (ignoring file permission checks, changing file owners, killing processes). Programs not written for them can open holes. A file with capabilities does not show in a normal listing, so a backdoor is hard to spot.
- [18:33] File capabilities live in the file system, so a package upgrade that replaces the file loses them and they must be set again; common tools such as cp and mv do not carry extended attributes.
- [27:11] Anyone who can run a file with a capability gets that capability, so execute permission must be restricted for tools like tcpdump.
- [29:30] If a file has both the setuid bit and capabilities, the kernel uses the less privileged one, so a package could keep setuid as a fallback where extended attributes are missing.
- [24:48] Debian packages set them by running setcap in post-install scripts, which is clumsy; a proper packaging tool is missing. Fedora 15 removed setuid bits; Ubuntu planned to follow. Debian worry: extended attributes fail on some filesystems.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Give our daemon and tools only the capabilities they need (for example binding a low port); prefer systemd unit settings for this (our note) | Adapt | Go daemon, capability gateway, greetd/kiosk services | Smaller damage if a service is hacked |
| Add an image-build check that lists setuid files and files with capabilities and compares to an allow-list | Take | Image build, CVE and SBOM gate | The talk shows file capabilities are invisible to normal tools |
| Check that read-only root and A/B updates keep extended attributes | Take | RAUC images, squashfs/ext4 root | Capabilities live in extended attributes and can be lost on copy or upgrade; which image formats keep them is (our note) |
| Keep capabilities of k3s app pods in Market kit review | Watch | Market kits | Same idea applies to container capabilities (our note) |

## Debian packages, tools and commands named
- getcap, setcap (package not named; libcap2-bin in Debian, our note)
- libcap-ng-utils (netcap, filecap, pscap), libcap-ng Python bindings
- libpam-cap
- wireshark (dumpcap), tcpdump, ping, mount
- setuid bit, extended attributes, SELinux, AppArmor mentioned

## One line from the talk
"We would like to be more precise than that."
