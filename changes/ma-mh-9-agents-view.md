---
pr: pending
branch: ma/mh-9-agents-view
---
Meta harness MH-9: Legacy Agents view v2. Agents in Legacy now read in two sections. "Asking to join" lists agents that asked to join and the unknown keys waiting in the lobby, each with its pairing code (lobby keys) and a trust badge (Verified, Claimed, not proven, or Unknown key). "Joined" groups agents by machine (the owner label in the agent's bus subjects; "Machine not reported" when the hub has none) and shows what each may do as Allowed (reads), Ask first (changes it may only request, each approved by a person) and Off grid (everything it was not granted). Physical actions are shown locked: a person always approves. Everything comes from the existing gateway routes through @onemind/sdk; no API change.
