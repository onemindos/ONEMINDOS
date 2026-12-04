---
pr: pending
branch: fabric/callout-xkey-plan
---
Plan only, nothing built: docs/security/nats-callout-xkey.md describes how to encrypt the NATS auth callout's requests and answers with xkey (issue #1221, first drafted in PR #1222). It is re-pointed at the callout main has today, MH-5 for agents in core/onemind_core/agent_callout.py behind ONEMIND_FABRIC_NATS_AUTH_CALLOUT, instead of #1199's files. It names the key next to the callout's seeds, the natsconf render change, the responder step in CalloutService, the PyNaCl dependency, the tests and the risks. The nats-server details stay UNVERIFIED until checked against v2.15.3.
