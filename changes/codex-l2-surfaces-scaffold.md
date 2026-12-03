---
pr: pending
branch: codex/l2-surfaces-scaffold
---
Groundwork for the watch and car surfaces on the phone code base: a typed client and strict parser for the box glance API, the surface rules as code (Stop on a watch needs a hold, the car never offers Stop, voice never approves or stops), an honest registry that shows nothing until a surface is live, and an Expo config plugin that stays off unless ONEMIND_SURFACES is set (Android Auto gets the Car App Library and its app descriptor; Wear OS, Apple Watch and CarPlay only report). Adds the surfaces map to docs/learning and a road page in mobile/docs.
