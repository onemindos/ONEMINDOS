<!-- SPDX-License-Identifier: Apache-2.0 -->
# Predictable PRNG in the Vulnerable Debian OpenSSL Package

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Is0bhodVt3A |
| Event and speaker | DebConf8 (per the transcript header archive link, 2008). Speakers are not named in this clip. |
| Length | 7 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — only the question-and-answer tail of the talk survives; the main content is missing |

## The answer first
This seven-minute clip looks like the question-and-answer part after a talk on the 2008 Debian OpenSSL weak-key bug (the title says so; the clip itself never explains the bug). It is not the full talk, so it teaches little. The one lasting lesson (our note, from general knowledge of the bug) is that a small change in a crypto package can make keys guessable, so key checks should be automated.

## What the talk says
- [00:09] An audience member asks whether the detection plugin also checks Diffie-Hellman (a way for two sides to agree on a secret over an open line), not only certificates.
- [00:24] The asker says they collected about 1,500 bank certificates with weak keys (spoken as 1,499), and asks what other things, beyond the certificate, could be checked.
- [02:14] Answer: the public numbers in Diffie-Hellman are a prime P, a generator G and two public values. P is chosen by the server. If the server is the weak side, a check is possible. If only the client is weak, you cannot blacklist it.
- [03:28] A follow-up asks whether other values on the wire could be pre-computed, such as a network sniffer plugin watching for known weak values, which would be smaller than a list of all certificates for all CPU types.
- [04:00] The speaker says detection means brute force (the clip says "SSH plugin" here, UNCERTAIN, probably SSL) for each connection. With many connections in parallel most would go unchecked. A Wireshark plugin is fine because it works offline on a capture. A live demo shows it brute-forcing, with a progress bar promised later.
- [05:37] The asker notes that the browser add-on only spots weak certificates, not a weak OpenSSL on the other end. The speaker agrees a Diffie-Hellman check could be added but would be slow.
- [06:18] A member of the audience publicly says they still trust the Debian maintainer involved and think he did what a good maintainer should.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add an automated weak-key check to key and certificate creation on the box (modern tools exist; our note) | Watch | Key ceremony, LUKS, TLS, WireGuard key creation | The clip shows that finding weak keys after the fact means slow brute-force checks per connection |
| Do not patch crypto libraries in our own packages without review | Adapt (our note) | Our own .deb packages | Our note from general knowledge: the 2008 bug came from a Debian-local change to OpenSSL; this clip does not say so |
| Mine this clip for design detail | Not for us | none | Too short and mostly Q&A |

## Debian packages, tools and commands named
- openssl
- Wireshark (with a plugin for weak-key detection)
- Snort (network intrusion tool, suggested for a plugin)
- SSL/TLS (keys and handshakes discussed); "SSH" is also spoken once, UNCERTAIN

## One line from the talk
"If the server is weak, you can. If the client is weak, you can't."
