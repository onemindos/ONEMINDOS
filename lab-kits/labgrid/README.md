<!-- SPDX-License-Identifier: Apache-2.0 -->
# Latitude 5540 hardware lab

This kit supports the daily-task suite in the [release pipeline](../../docs/leap/PIPELINE.md). The coordinator records who has reserved the laptop. The exporter tells it which tools are available for that laptop. A client reserves the place before using those tools. This base setup registers the place without hardware drivers.

## Set up CT 120

Use the Debian 13 template on the Proxmox host. Create an unprivileged container named `labgrid` in the lab pool with one core, 1 GiB of memory, a 4 GiB disk and one DHCP interface on `vmbr0`. Use `pct enter 120` over the existing host SSH connection. Keep the container off the tailnet and leave router port forwarding off.

Run the following inside the container after copying this directory there. Debian packages supply both labgrid services. Labgrid 26.0 uses an unauthenticated gRPC connection, so the coordinator listens only inside CT 120. Mosquitto also listens on loopback. SSH from the host into the container is unnecessary when using `pct enter`.

```sh
systemctl mask --now ssh.service ssh.socket ser2net.service
systemctl mask labgrid-coordinator.service labgrid-exporter.service mosquitto.service
printf '%s\n' 'deb https://deb.debian.org/debian trixie-backports main' \
  > /etc/apt/sources.list.d/labgrid-backports.list
apt-get update
apt-get install --no-install-recommends labgrid-coordinator/trixie-backports \
  labgrid-exporter/trixie-backports labgrid-client/trixie-backports \
  python3-labgrid/trixie-backports mosquitto
install -Dm644 coordinator.conf /etc/systemd/system/labgrid-coordinator.service.d/listen.conf
install -Dm644 exporter.yaml /etc/labgrid/exporter.yaml
install -Dm644 mosquitto.conf /etc/mosquitto/conf.d/labgrid.conf
systemctl unmask labgrid-coordinator.service labgrid-exporter.service mosquitto.service
systemctl enable --now labgrid-coordinator.service labgrid-exporter.service mosquitto.service
labgrid-client -p latitude-5540 create
```

Use the supplied environment file to confirm the place exists. The coordinator saves place definitions periodically in its working directory. Store the coordinator's state in the container.

```sh
systemctl is-active labgrid-coordinator labgrid-exporter mosquitto
ss -lnt '( sport = :20408 or sport = :1883 )'
labgrid-client -c env.yaml -p latitude-5540 show
```

Expect three active services, both sockets on `127.0.0.1`, and a place named `latitude-5540`. Stop the services with `systemctl disable --now labgrid-exporter labgrid-coordinator mosquitto` if retiring the lab.

The [Debian backports packages](https://packages.debian.org/source/trixie-backports/labgrid) supply the kit's labgrid version. The [26.0 coordinator source](https://github.com/labgrid-project/labgrid/blob/v26.0/labgrid/remote/coordinator.py) documents the listen option.
