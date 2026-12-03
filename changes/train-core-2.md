---
pr: pending
branch: train/core-2
---
Core train 2 rescues core and security pull requests that sat in no merge queue: security updates now ask first by default (REL-02, #1342), the gateway's Python standard library is compiled at install to cut idle memory (#1195), log viewer, plugin input and passkey counter fixes (#1169, #1170, #1171), monthly repeats no longer drift from the 31st and the repeat time zone can be changed (#1176), the Kanidm decisions D-030 with the 1.12.1 pin (#1163), the Dell install kit (#1164), and faster, cached CI (#1180, #1181). The disk recovery key now follows the same serial-console rule as the owner token: it reaches a serial port only with the onemind.secrets-serial credential, `secrets_serial = yes` in onemind.conf, or the existing kernel word onemind.recovery_key=serial.
