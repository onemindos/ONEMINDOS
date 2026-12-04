---
pr: pending
branch: devices/one-registry
---
Unifies the two device registries into one. Devices from the bridge intake (lane J1) and from the device door PUT /v1/integration-devices (lane J3) now live in one table with one record shape, so GET /v1/integrations/devices, the Fabric, GET /v1/integration-devices (map, Devices panel, Legacy) and the CoT feed for TAK all show the same devices. The bridge intake projects each accepted device value into the registry; the door refuses an id another integration holds (409 device_id_taken); approved device.command entries wait in the device's outbox. An idempotent migration at gateway start brings existing J3 rows and the devices J1 read from bridge values into the one table. Routes, scopes, security rules and operation ids are unchanged.
