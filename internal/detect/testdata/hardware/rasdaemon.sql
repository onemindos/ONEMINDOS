-- SPDX-License-Identifier: Apache-2.0
-- The columns the collector reads are from rasdaemon 0.8.3 ras-record.c.
-- These test rows exercise numeric UTC offsets, old events, and a future event.
CREATE TABLE aer_event (id INTEGER PRIMARY KEY, timestamp TEXT);
CREATE TABLE mce_record (id INTEGER PRIMARY KEY, timestamp TEXT);
INSERT INTO aer_event (timestamp) VALUES
  ('2026-11-22 18:00:00 +0100'),
  ('2026-11-23 10:00:00 -0500'),
  ('2026-11-23 20:00:00 +0000');
INSERT INTO mce_record (timestamp) VALUES
  ('2026-11-22 08:00:00 +0000'),
  ('2026-11-23 12:00:00 +0530'),
  ('2026-11-23 17:00:00 +0000');
