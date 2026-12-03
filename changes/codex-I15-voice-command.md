---
pr: pending
branch: codex/I15-voice-command
---
Push-to-talk for the Run bar and the Ask bar. Hold the mic button or Alt V (15 s at most) and the dashboard sends the clip to the new POST /v1/voice/command, which reuses the local Whisper client with a prompt built from the palette titles and returns text only. The Run bar resolves the words with the same resolver as typed text: a screen opens, a change shows the plan card (marked as heard) and files POST /v1/actions with input voice, which waits in Approvals. Saying approve or confirm is refused in the dashboard, and the gateway refuses an approve call that says it came by voice or gesture. The audio is held in memory for one transcription and never written to disk.
