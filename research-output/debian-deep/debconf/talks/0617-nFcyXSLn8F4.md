<!-- SPDX-License-Identifier: Apache-2.0 -->
# Hardening Debian, automated with Ansible

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=nFcyXSLn8F4 |
| Event and speaker | MiniDebConf Online Brazil 2020 (from the archive listing); speaker Ricardo Carreiro, a trainer and consultant at a Brazilian company he calls "For Linux" (name as heard; spelling UNCERTAIN) |
| Length | 51 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible); the talk is in Brazilian Portuguese |
| Worth for OneMind | 2 — a clear, simple demo of hardening with a benchmark checklist, but aimed at hand-managed servers, not image-built boxes |

## The answer first
The talk shows how to harden a Debian 10 (Buster) server by turning off services it does not need. It uses the CIS Debian benchmark as the checklist and Ansible to apply it. For OneMind the useful part is the checklist idea. The Ansible part is a poor fit for a read-only image.

## What the talk says
- [06:26] Hardening means leaving only what the machine needs running, so there are fewer open doors. There is no fixed recipe; it depends on what the server does.
- [08:43] News of break-ins at Brazilian public bodies is used to show why. He says hardening would not have stopped them, but it helps limit damage.
- [10:11] Do not switch off security tools such as SELinux just because they are annoying; learn to set them up properly. UNCERTAIN: the caption is garbled and the second tool name is not clear.
- [12:24] Start from the CIS benchmark (Center for Internet Security, a non-profit that publishes security checklists).
- [20:27] The Debian benchmark covers unused filesystems, sudo, secure boot settings, warning banners, which services run, firewall rules, logging, SSH, PAM (login rules), and file permissions on password files.
- [22:52] Each benchmark item has a reason, how to audit it, and how to fix it. Some items are marked "scored" (the recommended ones that need extra attention).
- [15:13] Ansible (written in Python) describes the wanted state in YAML playbooks and runs over SSH; Vagrant with VirtualBox (at 16:10 and 18:41) gave him a throwaway Debian 10 test machine.
- [32:28] Demo: one role with a list of services (avahi, cups, DHCP, LDAP, bind, Apache and similar; some names UNCERTAIN) set to stopped and disabled. On the first run they show "changed" (35:29); on the second run "ok" (38:16), because the service module is idempotent (safe to repeat, changes nothing if already right).
- [44:46] Testing: a dry-run flag (--check, found live after -t failed) shows what would change without doing it; Molecule (45:37) tests that a role is idempotent.
- [47:15] Ansible keeps no memory of past runs; it checks the machine every time.
- [39:17] Do not follow the benchmark to the letter. It is a reference to adapt to the real environment and company policy; keep what you need running.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use the CIS Debian benchmark as a review checklist for our image, item by item | Adapt | Image build and security review | (our note) On a read-only image we remove or mask services at build time, not with a live playbook. |
| Run Ansible on boxes in the field | Not for us | Box configuration | (our note) Our boxes get changes through signed A/B updates; live config drift is what we avoid. |
| Add a "no unneeded service listening" check to the QEMU boot tests | Adapt | Boot test battery | Same idea as his service check, done once per image. (our note) |

## Debian packages, tools and commands named
- ansible, ansible-playbook, ansible-galaxy, molecule
- vagrant, VirtualBox
- Debian 10 "Buster" as the test guest
- Services disabled in the demo: avahi-daemon, cups, slapd, a DHCP server, bind, apache (some names UNCERTAIN)
- CIS Debian benchmark (not a package)

## One line from the talk
None used (the talk is in Portuguese; the speaker closes by urging people to automate everything they can).
