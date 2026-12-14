---
pr: pending
branch: Zeus-Delacruz/relay-link-never-home
---
What comes through the owner's relay is treated as the internet, never as the home network: the relay link has its own address range (198.18.255.252/30), the gateway reads a peer there as public (so no password-only sign-in, invitations or box code from outside), it can never be a trusted proxy, and the box refuses a relay link address in a home, mesh or loopback range.
