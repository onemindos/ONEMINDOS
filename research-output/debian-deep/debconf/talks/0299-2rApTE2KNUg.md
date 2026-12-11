<!-- SPDX-License-Identifier: Apache-2.0 -->
# The New Architecture for Printing and Scanning on Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=2rApTE2KNUg |
| Event and speaker | DebConf23 (from the archive link in the transcript header); the speaker says he leads the Open Printing project and works in Canonical's desktop team; his name is not clearly given in the transcript (the host's thanks is garbled) |
| Length | 50 minutes |
| Area | desk |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — printing is a side topic for a hub/worker/leaf box; the only lesson is that driverless network printing needs no drivers, which suits a read-only root |

## The answer first
CUPS (the Linux print system) is moving to a design with no printer description files (PPDs) and no printer drivers on the computer. Printers describe themselves over the network (driverless IPP), and old printers are served by small "printer applications". For OneMind this means that if a box ever prints, plain CUPS with driverless printers is enough. Scanning is in the title but is not covered.

## What the talk says
- [03:03] CUPS has worked the same way for over 20 years: each printer needs a queue plus a PPD file (a text file listing the printer's options), and non-PostScript printers also need a driver filter program.
- [07:28] The goal is to drop PPDs. PostScript was replaced by PDF as the standard job format in 2006 (PDF is safer, it is not a programming language). PPDs also cannot hold number or text options ([08:47]).
- [10:04] IPP (Internet Printing Protocol) driverless printing lets a printer announce its own abilities. He says nearly all printers on sale now work this way, so no driver is needed.
- [11:21] CUPS 3.x will not support PPDs or manually made queues, and the CUPS snap already works without them because a snap's files cannot be changed. He says CUPS 3 should be fully out about a year after the talk (end of 2024 at [48:54]). This also suits sandboxed and unchangeable (immutable) systems ([13:34]).
- [13:55] Old or special printers get a "printer application": a small program that pretends to be a driverless network printer and converts jobs for the real device.
- [17:12] Printer setup tools (GNOME Control Center, KDE settings, system-config-printer, cups-browsed) and print dialogs all need updating. GNOME's is nearly done through a student project; KDE needs help; system-config-printer is in maintenance mode ([28:55]).
- [31:14] Most print dialogs use very old CUPS interfaces and so cannot see driverless printers. cups-browsed's workaround of creating permanent queues stops working with CUPS 3.x. Dialogs must not read PPD files from /etc/cups; sandboxed apps cannot reach that path anyway ([34:11]).
- [36:49] To stop depending on every desktop, print dialogs will talk to "common print dialog backends" (small modules over D-Bus, one per print technology), so a new printing service can be added without changing each app.
- [40:05] For Debian the needs are: the CUPS 3 library, a user-level local server (printing only, no web page; [47:56]), an optional sharing server for print servers, and printer-application packages. CUPS filters and cups-browsed are no longer needed. Ghostscript or Poppler stay for now, to be replaced later by Michael Sweet's PDF library (transcript says "PDF.io", UNCERTAIN; [41:43]).
- [42:37] Four retrofit printer applications (PostScript, Ghostscript, Gutenprint, HPLIP) wrap the old drivers and cover around 10,000 models, built on libcupsfilters and libppd. Ubuntu ships these as snaps, not Debian packages, so Debian would need to build its own, though he has made Debian packages of the libraries that exist in Ubuntu ([43:24]).
- [45:48] Raw print queues are also going away with no answer yet; he asks for a bug report with the reason.
- [48:21] Asked about Debian 13, he assumes (not being a Debian developer) that the next Debian release will use CUPS 3.x, and that Ubuntu 25.04 is the first to do so.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| If a role needs printing, ship plain CUPS with driverless IPP only, no driver packages | Adapt | Wayland desktop, kiosk mode (optional) | The talk says driverless printers need no drivers; the benefit for our read-only image is our note |
| Do not plan around CUPS 3 or printer applications yet; check which CUPS version Debian 13 ships | Watch | Debian 13 package choice | The talk predicts CUPS 3 for the next Debian but it was not out when given (our note) |
| Printing and scanning on hub, worker, leaf roles | Not for us | Core image | (our note) No printing need on headless roles |

## Debian packages, tools and commands named
- cups, cups-browsed, cups-filters, libcupsfilters, libppd, system-config-printer
- Ghostscript, Poppler, Gutenprint, HPLIP, PostScript printer application
- GNOME Control Center, KDE printer settings, GTK and Qt print dialogs
- lighttpd (mentioned for the CUPS web page, UNCERTAIN; he also says the web page needs no libraries beyond CUPS)
- lpadmin, lpinfo, lpstat (command-line printer tools; transcript spells the last "LPSTART", UNCERTAIN)
- Snap packaging of CUPS (Ubuntu side)

## One line from the talk
"CUPS 3.x will not support PPD files anymore." [11:21]
