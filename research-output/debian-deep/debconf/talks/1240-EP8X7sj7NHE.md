<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rethinking monitoring with Prometheus

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=EP8X7sj7NHE |
| Event and speaker | DebConf15 (named in the archive link of the transcript header); speaker introduces himself as Martin Ferrari, "Tincho", a Debian maintainer of the Prometheus packages |
| Length | 45 min |
| Area | sys |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how to watch a box with Prometheus; the talk is an early 2015 intro, so details are dated |

## The answer first
Prometheus is a monitoring tool that collects many numbers over time from every program, stores them cheaply, and alerts on what users feel (such as slow answers), not on whether each service is up. For OneMind it is a strong model for box health checks and for deciding when a rollback should trigger. The talk is an early introduction, so use the ideas and check current Debian packages before building anything.

## What the talk says
- [01:35] Prometheus is not Nagios. Old tools give three states (ok, warning, bad), which is too coarse to explain why something broke. Prometheus keeps rich numbers instead.
- [03:56] "Instrumentation" means putting small counters and timers inside your own programs. This lets you watch the inside of a service, not only whether it answers from outside. Cloud tools do this for you but you do not own the data.
- [05:29] Prometheus is a store for time series (numbers sampled every few seconds). Data is cheap to collect, so the advice is: collect everything first, decide uses later, and look back weeks or months.
- [10:40] It uses "pull": the server fetches a plain-text page, usually at a web path called /metrics, from each target. This is simple to build and lets several servers watch the same thing with no change on the target. A "push gateway" exists for short batch jobs that cannot stay running.
- [13:19] The "node exporter" reports host health (CPU, memory, disk, network) from the kernel. You can add your own numbers by dropping a text file written by a cron job.
- [17:03] Each number has a name plus labels (for example which CPU, which mode). A query language works on labels directly and can compute rates, sums and groupings; graphs and HTML "consoles" come from the same queries.
- [24:49] An alert is just a query plus a wait time. The built-in "up" value is 1 when a target answers and 0 when not. The speaker says to alert on user-visible trouble such as high latency, not on every daemon being down.
- [12:43] The Debian package runs out of the box and monitors itself; the speaker added the node exporter and the command-line client as recommended packages, so a fresh install watches its own machine with no setup.
- [34:54] Maintenance state at the time: the main server was stable, but the alert manager was not yet production ready. A test copy ran on an Atom PC with 2 GB RAM until he forgot to cap memory use and the machine ran out of memory (no swap) [36:15]; memory is tuned by how much is kept in memory.
- [37:03] "Federation" (new then): small servers watch subsets and a top server pulls only chosen summary numbers, so the load spreads.
- [07:15] Go packaging pain: Go builds static binaries, so library packaging means packaging source; he packaged roughly 15 to 20 dependencies over months, and the server still had a release-critical bug blocking testing at the time. His rule at [41:27]: reusable libraries become separate Debian packages; tiny or very specific ones stay embedded.
## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Expose box health as plain-text metrics and scrape locally; reuse Debian's prometheus-node-exporter | Adapt | Box health checks, RAUC health-checked rollback, k3s (our note) | Numbers beat yes/no checks for deciding if an update is healthy (our note: confirm package names in Debian 13) |
| Alert on what the user feels (slow API, failed approval flow), not on each daemon | Take | Capability gateway, kiosk, alerts to the founder | Talk: alert on what users see, not each daemon. Fewer noisy alerts for a non-technical owner (our note) |
| Use a text-file drop for custom numbers from our Go daemon or cron jobs | Take | Go daemon and CLI | Simple, no new service (our note: the textfile collector is in the node exporter) |
| Full central Prometheus plus federation on every small box | Watch | Hub vs leaf roles | The talk shows memory use needs tuning (an Atom with 2 GB ran out); fit for old PCs is our note |

## Debian packages, tools and commands named
- prometheus (server, packaged by the speaker for Debian unstable at the time)
- node exporter (host metrics), push gateway, alert manager
- exporters named: JMX, StatsD bridge, collectd bridge, SNMP exporter, a log-to-metrics exporter (name UNCERTAIN)
- promdash (dashboard tool, Rails app, Docker image)
- LevelDB (index storage), Docker, Nagios, Graphite, Sensu, Consul, etcd, ZooKeeper (mentioned for comparison or discovery)

## One line from the talk
"Prometheus is not Nagios."
