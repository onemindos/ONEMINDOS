<!-- SPDX-License-Identifier: Apache-2.0 -->
# Yubikey hands on: how to create, store and use GPG subkeys stored on your Yubikey

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xGsixSh6sC4 |
| Event and speaker | DebConf19 (from the archive link in the transcript header). Speaker's name not stated; he says his company (heard as "Infomaniak", UNCERTAIN; the talk does not say what the company does) sponsored the YubiKeys |
| Length | 48 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — a live rehearsal of putting keys on a YubiKey, with the real mistakes people make; directly useful for the next time we run our key ceremony (the first one is already done) |

## The answer first

This is a live workshop: make a GPG key, split it into three subkeys, back everything up, move the subkeys onto a YubiKey, and then use the YubiKey to sign and to log in over SSH.
For OneMind the value is the list of traps shown on stage: forgetting to back up one key, losing the only copy when saving, mixing up the two PINs, and the desktop's own key helper getting in the way.
The single most useful thing: add these traps to the checklist for our next ceremony (a renewal or a new key holder), and decide on purpose whether each of our keys is made inside the YubiKey (no copy exists) or made outside and backed up (a copy exists).

## What the talk says

- [00:00] The speaker's company gave out YubiKeys two years running. He treats a YubiKey simply as a hardware token (a small USB device that holds secret keys so they never sit on the computer). He would prefer its firmware were open.
- [01:16] Step one, on a throwaway virtual machine: create a master key (the main identity key) with GPG, using RSA and no expiry date. More name and email identities can be added to it.
- [03:52] Step two: using GPG's expert mode, add three subkeys (smaller working keys tied to the master): one to authenticate (log in), one to sign, one to encrypt. Each is 4096-bit RSA and expires after one year.
- [06:08] GPG had already made one encryption subkey by default, so there are now two. Other people's software will pick the newer one with the expiry date.
- [06:49] Step three: export backups before anything else. Each secret subkey to its own file, the secret master key, and the public key. The public export always contains master and subkeys together.
- [10:36] paperkey turns the secret key into a printable page of text with a checksum on each line, so it can be typed or scanned back in even with a few errors. Keep the paper somewhere safe and far away.
- [12:26] The audience spots that he forgot to back up one subkey. He fixes it. Others note the master export already contains the subkeys; he still likes separate files.
- [14:09] At his company the whole GPG folder lives on the new employee's own USB stick, and the machine used to generate keys is offline and holds nothing afterwards.
- [15:05] Step four: move the subkeys to the YubiKey. Install scdaemon (the GnuPG smart card helper). Check the card with GPG's card status. In key edit mode, select each subkey and send it to the matching slot (authentication, signature, encryption). The card holds only secret halves; every computer still needs your public key.
- [18:10] The big trap: after moving keys to the card, choosing "save" deletes the secret subkeys from the computer's keyring. Without a backup they then exist only on the card. He says many people were caught by this, himself included. He quits without saving, copies the keyring to the backup, and only then deletes the secret keys from the laptop.
- [22:10] Change both PINs from the factory defaults. The user PIN is typed in daily use. The admin PIN is for changing the card. He tests by signing a file with and without the YubiKey plugged in.
- [25:24] SSH login with the YubiKey: turn on SSH support in the GPG agent's settings file and point SSH at the agent's socket. On a desktop, the desktop's own SSH and keyring helpers grab that role first and must be switched off. His live demo fails on the virtual machine and works on his own laptop.
- [32:56] The "force signature PIN" setting makes the card ask for the PIN on every signature. He suggests it, above all if you forward your GPG agent to a remote server, where that server's administrator could otherwise use your key to sign. He adds that it is tiresome for people who sign many packages, and he leaves his own setting unchanged in the demo.
- [35:48] Too many wrong user PINs: reset with the admin PIN. Too many wrong admin PINs: the card must be wiped and its keys are lost, which is why off-card backups in two places matter. After a truly lost YubiKey, an audience member advises making new subkeys.
- [38:25] Changing a subkey's expiry date needs the master key, not the YubiKey. Then the public key must be published again. He was once locked out of uploading to Debian because the updated key had not reached Debian's keyring. His workaround: sign with the master key until the new subkeys are in the keyring.
- [41:49] Extras: the YubiKey's challenge-response slot (HMAC-SHA1) can unlock a KeePassXC password database and, by his own written tutorial (pointed to, not shown), a LUKS-encrypted disk. He says a colleague (name heard as "Guilhem", UNCERTAIN) told him there are better GPG-based ways to unlock LUKS. [45:25] In questions he says the master key cannot be put on the YubiKey (our note: this is his statement; verify before relying on it), and that scdaemon is the only extra package needed on top of GnuPG.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add the talk's traps to the checklist for the next ceremony: both default PINs changed, admin PIN lockout wipes the card, test a signature with the key plugged in and unplugged | Take | YubiKey key ceremony (repeat runs: renewal, new key holder) | These are the mistakes made live on stage by an experienced person. (our note) Our first ceremony ran on 2026-12-06; compare its written record against this list |
| Write down, per key, whether it is made inside the YubiKey or made outside and moved in | Take | Key ceremony, update-signing key procedure | The talk makes keys on a computer, so backups exist. (our note) Our root keys were made inside the YubiKeys with no copy (D-031), relying on three keys in three places. Both are valid; mixing them up by accident is not |
| Keep "force signature PIN" (and touch; our note) on any YubiKey that signs | Take | Release signing | The talk's point: one PIN entry should not unlock unlimited signatures. (our note) Our root keys already ask for PIN and touch every time; check the same holds for any future GPG-type key |
| Use paperkey for any GPG secret that must survive on paper | Adapt | Recovery kit | Printable with line checksums, shown in the demo. (our note) It is a Debian package and fits our "download and print" kit idea, for GPG-type secrets only |
| If we sign our apt repository with GPG, keep the master key offline and put only a signing subkey on a YubiKey, with a planned yearly expiry renewal | Adapt | Our .deb repository and kits | The talk shows the renewal needs the offline master key and a re-publish, and what happens when that is forgotten |
| Unlocking the box's disk with a YubiKey challenge-response slot | Watch | LUKS2 unlock, recovery | The talk only points to a tutorial for this. (our note) We unlock by TPM. Debian 13's systemd can enrol a security key for LUKS2 natively, which is cleaner than a custom script; a possible recovery option |
| Keep running the ceremony on an offline machine that stores nothing, never on a normal desktop session | Take | Key ceremony | The speaker's company makes keys on a machine cut off from the internet, with the key folder on the person's own USB stick. His SSH demo also broke because desktop key helpers took over. (our note) Our ceremony already runs offline |

## Debian packages, tools and commands named

- gnupg (gpg) — the encryption and signing tool used throughout — part of a default Debian install, per the talk
- scdaemon — GnuPG's smart card helper, needed to talk to the YubiKey — installed with apt in the talk
- dirmngr — GnuPG's network helper — mentioned in questions as possibly needed
- paperkey — prints a secret key as checksummed text — used in the demo
- gpg-agent — background helper that holds keys and can act as the SSH agent — configured in the talk
- ssh, ssh-add, ssh-agent — the login tool and its key helpers — standard tools
- GNOME Keyring and the MATE desktop — desktop pieces that take over the SSH agent role — named as the obstacle
- YubiKey personalisation GUI — used to set the challenge-response slot — not named precisely (UNCERTAIN)
- KeePassXC (heard as "kipasexy") — password manager unlocked with the YubiKey — named as used
- LUKS — Linux disk encryption — unlock by YubiKey shown only as a pointer to a tutorial
- keyring.debian.org — Debian's developer key server — where updated keys must be sent
- VirtualBox — the virtual machine used for the demo — not a recommendation

## Open questions and things to verify

- The talk is from 2019 and uses 4096-bit RSA. (our note) Newer YubiKeys and GnuPG support elliptic-curve keys such as ed25519; check what our ceremony uses.
- The employer name is a caption guess. UNCERTAIN. The speaker's name is never given.
- The exact gpg-agent setting line for SSH support is not clear in the captions. UNCERTAIN.
- The factory default PINs are read out in the talk; they are public knowledge but must be changed, and may differ by slot type.
- The LUKS unlock method is only pointed to, not shown; the speaker says he was told a better GPG-based way exists but does not describe it.
- The talk never covers touch-to-sign, key attestation (proof a key was made inside the device), or the non-GPG slot type. (our note) Our ceremony relies on those, so they need other sources.
- (our note) The talk's "back up the secret, then move it" model conflicts with a strict "the secret never exists outside the YubiKey" model. Flag for the founder which model applies to which OneMind key.

## One line from the talk

"If you don't want this to happen you do quit and not save."
