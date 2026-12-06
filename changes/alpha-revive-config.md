---
pr: pending
branch: alpha/revive-config
---
Box recovery bundles reach the owner. `onemind box export` files an owner-approved export of an encrypted .omb file of the box settings (the printed kit always opens it, an optional passphrase too, signed by the owner-certified export key), `onemind box download` saves it once, `onemind box inspect` shows field by field what an import would change, and `onemind box import` files a plan-bound box.import approval that writes the box name, time zone and update policy only after the owner approves with step-up. The kit key and passphrase stay in memory and never reach the action, audit or events. `onemind backup copy certify` now also certifies the export key for these bundles. The settings export no longer fails on a backup destination detail it never exports, and box bundles carry the new app rollback update settings.
