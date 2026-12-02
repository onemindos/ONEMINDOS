# Hardware counter fixtures

Selected Linux hwmon and EDAC readings from the Apache-2.0
[Prometheus node exporter 1.9.0 sysfs fixture](https://github.com/prometheus/node_exporter/blob/v1.9.0/collector/fixtures/sys.ttar).
The fan file is placed at its sysfs class path, following the archive's
`sys/class/hwmon/hwmon3` link to its device directory.

`rasdaemon.sql` uses the two relevant columns of each
[rasdaemon 0.8.3 recording table](https://github.com/mchehab/rasdaemon/blob/v0.8.3/ras-record.c).
The event timestamps are synthetic boundary cases. The test reads the fixture with
the installed SQLite CLI and compares the database bytes before and after collection.
