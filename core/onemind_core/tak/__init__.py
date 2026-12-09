# SPDX-License-Identifier: Apache-2.0
"""TAK native (D-032): the gateway's Cursor-on-Target link to a TAK Server.

- cot.py: CoT XML (TAK Protocol version 0) encode, decode and the position rules, the same rules as the Go
  package internal/cot (the LAN multicast side). Both read the fixtures in internal/cot/testdata.
- enroll.py: the client certificate (the box CA, an imported .p12, or the TAK Server's own enrollment API) and
  the TLS context of the link.
- bridge.py: the link itself. Owner-approved, off by default: OneMind positions the owner picked go out as CoT,
  CoT from the TAK Server comes in as `tak` assets on the OneMind map. Nothing from TAK makes OneMind act.
"""
