<!-- SPDX-License-Identifier: Apache-2.0 -->
# F6 Documents office engine

2026-12-01 · Build decision for Lane F, applying D-001, D-007 and D-035.
The existing WOPI host is tracked in [#675](https://github.com/onemindos/ONEMINDOS/issues/675).

## Decision

Use LibreOffice as the document engine. For browser editing use Collabora Online's
open WOPI integration with a separately built and pinned service. Keep the Documents
app and the WOPI host in OneMind. Keep original files in Files, including their
current permissions, version checks and backups. An owner setting picks the office
provider, with editing off until the service is available.

| Option | Distribution and licence | Weight on a 16 GB box |
| --- | --- | --- |
| LibreOffice with Collabora Online | LibreOffice is distributed under MPL 2.0. It accepts new contributions under both MPL 2.0 and LGPL 3.0+. Debian 13 has LibreOffice Writer, including a headless package. Collabora's source is primarily MPL 2.0. Review the selected build's notices and third-party components before shipping. | Collabora estimates about 1 GB for the service plus 50 MB per user, which puts four users at about 1.2 GB before workload spikes. Set an initial 2 GiB budget for the trial and measure it. |
| ONLYOFFICE Docs Community | The DocumentServer source is AGPL 3.0. It could run separately, subject to the same service and source-distribution review as other copyleft engines. | The Linux guide specifies 2 GB as the absolute minimum, 4 GB RAM for its smallest concurrent-user tier, 40 GB storage and at least 4 GB swap. That reserves more room on a box also running k3s, the gateway, and local apps. |

These are vendor sizing figures, not measurements on a OneMind box. The selected
engine still has to pass a one-user and a four-user open, edit and save trial on
the 16 GB R530 profile. Record gateway and editor memory during the trial, then
verify that a second writer cannot overwrite the first writer's edit.

## Lane E handoff

Lane E's E6.5 owns opening the editor and its gateway launch path. Its gateway
integration can use the short-lived file token already issued by
`POST /v1/files/wopi/tokens`. Files remains the source of truth. Do not store the
token in Documents records or put it in URLs copied to the clipboard. Keep the
editor on the box or its mesh and restrict where it can reach back to WOPI.
Offline use means clients and the box need only their local network. Opening a
local editor needs no outside account.

Use a maintained open Collabora revision with a reviewed licence manifest and
digest through the engine register. The vendor describes the prebuilt CODE edition
as a rolling development release. It can inform lab work, while deployment requires
an eligible pinned build and the WOPI save test. Headless LibreOffice alone can
convert files but supplies no browser editor.

Sources: [LibreOffice licences](https://www.libreoffice.org/licenses/),
[Debian 13 Writer](https://packages.debian.org/trixie/libreoffice-writer),
[Collabora source](https://github.com/CollaboraOnline/online.mirror),
[Collabora sizing and edition policy](https://www.collaboraonline.com/faqs/),
[ONLYOFFICE licence](https://github.com/ONLYOFFICE/DocumentServer/blob/master/LICENSE),
[ONLYOFFICE Linux sizing](https://helpcenter.onlyoffice.com/docs/installation/community/linux/sys-reqs).
