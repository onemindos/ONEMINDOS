---
pr: pending
branch: Zeus-Delacruz/lab-walk
---
Lab walk (test/lab-walk): a nightly read-only walk of the lab hub from the R530. It calls every simple GET route of the hub's OpenAPI spec and opens every dashboard page in a headless robot browser, refuses any request that could change the hub, files each new failure as one deduplicated lab-walk issue on the OMOS project, and writes a short morning summary. The workflow stays off until DevOps adds the R530 runner and its credential.
