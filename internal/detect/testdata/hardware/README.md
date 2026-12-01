# Hardware counter fixtures

Selected Linux hwmon and EDAC readings from the Apache-2.0
[Prometheus node exporter 1.9.0 sysfs fixture](https://github.com/prometheus/node_exporter/blob/v1.9.0/collector/fixtures/sys.ttar).
The fan file is placed at its sysfs class path, following the archive's
`sys/class/hwmon/hwmon3` link to its device directory.
