<!-- SPDX-License-Identifier: Apache-2.0 -->
# QGIS and Debian: Making Geospatial Data Accessible Through Free Software

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YQjPsRIo4KM |
| Event and speaker | DebConf25 (per the archive link in the transcript header); speaker introduces herself as Ana Oliveira, a Brazilian biologist and environmental consultant |
| Length | 20 min |
| Area | net |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a community and teaching story with no build, update or boot content; lowered from 2 because the only use is a pointer to the Debian GIS packages behind an offline map |

## The answer first
The talk shows QGIS (a free map and geographic data program) on Debian, used to teach schoolteachers in Brazil about local climate. It gives OneMind one real lead: the Debian GIS team already maintains the map data libraries we would need for an offline map. There is no technical recipe for building an image.

## What the talk says
- [02:12] QGIS is a free geographic information system (GIS) that reads, analyses and draws maps from many data types. Its upstream is a large community backed by a foundation.
- [03:03] The Debian GIS team keeps geospatial packages working in Debian. It maintains GDAL (reads and converts map data and changes coordinate systems) and PostGIS (map data inside a PostgreSQL database).
- [03:37] The team runs continuous integration tests across several CPU architectures. The speaker links this to reproducible results for science and public policy.
- [04:31] Debian's popularity-contest (opt-in install statistics) shows QGIS use grew until about 2020, then levelled off.
- [05:33] Her reasons for the plateau: a big upstream change from version 2 to 3 broke plugins; Debian was slow to package new releases; Flatpak, Snap and AppImage grew and are invisible to popcon; some users moved to Python libraries or web tools.
- [06:44] Lessons she draws: keep high-demand tools in Debian, work closely with upstream during big transitions, measure users beyond popcon, and document workflows to bring in new helpers.
- [09:24] Her training project teaches about 500 public school teachers in a small city to use Debian and QGIS, plus Python scripts, some written with an AI assistant, to map local heat islands and water infiltration. The hardest part was poor local data, not the software [11:15].
- [18:28] In the Q and A she says school computers in Brazil are weak and come with Windows that cannot run QGIS well, so Debian is the way to make it run.
- [12:20] Ways to help: report bugs upstream, translate, join the Debian GIS mailing list, review merge requests on Salsa, test packages.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Check the Debian GIS package set (gdal, postgis, qgis; proj is our addition) before choosing map tools for the offline map | Adapt | Offline map, Market kits | House rule: Debian native first; the team already tests on several architectures (which ones is not stated in the talk) |
| Do not rely on popcon-style counts for our own usage data; plan our own opt-in health stats | Watch | Update health checks, telemetry | Her point that other install paths hide users applies to boxes too |
| Note that old PCs plus Debian is a real use case for teaching | Watch | Old x86 PC support | Confirms demand for light Debian on weak hardware |

## Debian packages, tools and commands named
- qgis, gdal, postgis (PostGIS)
- popularity-contest (popcon), Salsa (Debian GitLab), Weblate, Flatpak, Snap, AppImage
- DeepSeek (AI assistant named for script help; spelling UNCERTAIN)

## One line from the talk
"the biggest challenge was not the software"
