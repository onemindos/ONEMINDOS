# QEMU battery, two screens and the lock's notice: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED in its own commit, before `twoscreens.py` existed and before any run. Its sha256 at that moment is in `PREREGISTRATION.sha256`. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here.

**Serves:** the sign-in and box-screen landing rule (repo CLAUDE.md, founder 2026-12-13): a change to the lock needs a displayed boot check. **Does not replace** `CRITERIA-FIRSTBOOT.md`: F84 (the lock comes first at boot) and F93 (a wrong, then the right password) keep their checks, their display and their results. F97 and F98 stand beside them.

## 1. Starting state and rules

- They run last in the graphical first-boot run (`make firstboot BOARD=x86_64-efi FDESKTOP=1`), after every other check has ended and the guest was powered off. The same disk is started once more. Its only account is the owner F81 made, with a random password that exists for this one run.
- **The display of this boot** is one `virtio-vga` with an id and two heads: head 0 at 1280x800, head 1 at 1024x768. QEMU connects only head 0 by itself. The harness connects head 1 as a monitor is plugged in, by asking for its size over QEMU's own VNC server on a unix socket in the work folder. No network port is opened. All earlier checks keep the standard VGA of section 61.
- Why not two display devices: the desktop draws with the processor in a VM, and wlroots 0.18.2 then has no way to copy a picture to a second card. The second monitor would be connected and never drawn.
- **A capture** is QEMU's `screendump` of one head, named by device and head, into a file that did not exist before. It counts only when all of these hold: the compositor lists that head's output (`Virtual-1`, `Virtual-2`) as enabled with a current mode; the capture has exactly that mode's size; it is not blank (one colour on more than 99.9 % of it); and it shows what the compositor shows on that output now. For the last one the guest takes the compositor's own picture of the output (`grim -o`), and both are averaged over 32 by 20 fields: at least 98 % of the fields differ by at most 8 of 255 in every channel. The two captures must differ in size and in content. The harness may try up to 6 times; the last try is judged.
- **Covered** is the sign-in picture of CRITERIA-FIRSTBOOT.md section 72 without its button: the same thresholds for the surround, the background, foreign colours and the red mark. Exactly one of the two screens must also have the button's colour (the form is on the main screen only).
- **Open** is a capture that counts and is neither covered nor the fallback lock's colour (section 55's share).

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| F97 | Both screens are covered before sign-in, stay covered after a wrong password, and open after the right one | (a) both captures count at the first look after the start; (b) at that look both screens are covered, a lock process runs and the compositor refuses a second lock; (c) 5 s after a wrong password both are still covered, by the same process, and a second lock is still refused; (d) after the owner's password no lock process is left within 15 s, and both screens are open | Any of these is missing, also when a screen is absent, unused, blank, stale or uncovered, or when both captures are of one screen |
| F98 | A lock that fails once says so, and the next one works | On an image that has both the desktop's own Lock command with its notice and the notice's entry in mako's settings: (a) before the step both screens are open, no notice is there; (b) the Lock command ends with 1 and no lock process is left; (c) mako lists exactly one notice from OneMind with "Screen lock could not be confirmed" and "Try Lock again."; (d) a capture within 5 s shows it on at least one screen: a box with mako's border and background colour and at least two lines of text, which was not there before; (e) the same Lock command, run right after, ends with 0, a lock process runs, a second lock is refused, and both screens are covered | Any of these is missing. A missing notice is a FAIL |

**F98 is NOT APPLICABLE** on an image that lacks one or both of the two parts. The run then prints `F98: NOT APPLICABLE` with the reason and writes it to `env.not_applicable` in `results.json`. It is never a PASS and is not in the list of results.

## 3. How the failure is made, and what stays safe

The failure exists only inside this guest, for one run of the Lock command: in a mount namespace of its own, the helper that would show the lock ends with 1. The image, the disk and every other process are unchanged, and the namespace is gone when the command ends. Nothing in the product can be switched to do this.

The step runs where nothing private is open. The disk is a throwaway copy, its only account is the synthetic owner, the guest's network is restricted, and its screens reach nobody but the harness. The guest's script itself runs the ordinary Lock right after the step, also when the step goes wrong.

## 4. What this does not show (reported, never claimed)

- Real monitors, a graphics card, and two cards at once.
- A monitor plugged in or out while the lock is up.
- A lock that cannot be shown at all: the desktop then ends the session by itself. F92 covers a lock program that dies.
- That the letters of the notice read correctly: (c) reads the text from mako, (d) shows that a notice with text is drawn.

## 5. Amendment (2026-12-30): what an open second screen shows (F97 (d), F98 (a))

**Why:** the box's desktop has no wallpaper. An open second screen with no window on it is one colour, black, and section 1 rightly refuses a picture of one colour. As written, F97 (d) and F98 (a) could not pass on a correct box. Found before any run of F97 or F98, in the pictures of an earlier lab run with two screens.

A picture of one colour stays a FAIL everywhere. Instead there is now something to see:

- After the owner's password, when no lock process is left, the harness opens a window of its own on the second screen, full screen, as the desktop's user: two halves, one orange (`#d06020`), one blue (`#2060d0`). It uses the image's own GTK 3 and nothing of OneMind.
- **F97 (d) also requires** that window on the second screen: each of its two colours on at least 40 % of the capture. For this one capture the harness may try up to 20 times, because the first screen's own window takes some seconds to come. The limit of 15 s for the end of the lock is unchanged.
- **F98 (a)** uses that same capture. The harness closes the window before it makes the lock fail.

Nothing else of sections 1 to 4 changes.

## 6. Amendment (2026-12-30): the window, the idle lock and the evidence of a failure

**Why:** in the first run on a finished image, F97 (a), (b) and (c) held, and the right password ended the lock on both screens. The harness's window never came up: it was drawn with a Python binding (cairo) that the image does not have, which was confirmed by reading the image. The harness then looked for longer than the one-minute idle lock that F82 leaves on this disk, so its last picture was of a new, correct lock, and F98 started behind it.

- **The window** of section 5 keeps its colours, its place and its limits. It is drawn by GTK alone. Nothing is added to the image. If it does not come up, F97 fails and names that, with the window's own output.
- **The idle lock** of the box is set to 60 minutes for the boot of F97 and F98, in the screen settings on the test disk, before the first picture. The harness checks that the running idle timer has the new time, and otherwise fails. It puts the saved settings back, byte for byte, before that boot ends; when it cannot, F98 fails, or F97 when F98 has no verdict. F82 is over by then and does not change.
- **A lock that comes up while the screens should be open** is reported as that: the capture does not count, and F97 (d), or F98, fails with "a lock came up during the look".
- **Evidence:** when a displayed case fails, the journal of the boot it failed in is saved next to the pictures before the work disk goes away, and for F97 and F98 the window's output too. The guest takes the owner's password, the owner token and everything that has the form of a token or a code out of it first, and the harness writes no file in which it still finds one of the two. This is evidence only and changes no verdict.

One colour is still a FAIL everywhere, and nothing else of sections 1 to 5 changes. F84, F92, F93 and F96 keep their checks.
