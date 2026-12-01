<!-- SPDX-License-Identifier: Apache-2.0 -->
# F8 Boards on Excalidraw

F8 uses the MIT-licensed Excalidraw 0.18.1 editor in the dashboard. Its canvas
opens on demand. The npm lock pins the editor and the dependency updates needed
for the dashboard's React version and production security scan.
[Tagged licence](https://github.com/excalidraw/excalidraw/blob/v0.18.1/LICENSE) ·
[Release notes](https://github.com/excalidraw/excalidraw/releases/tag/v0.18.1)

The gateway stores each drawing as a versioned D0 record. The record body is
portable Excalidraw JSON within the D0 64 KiB body limit. Board titles and
drawing text can be searched by people who can read the record. The native
phone app draws a read-only vector preview from the same record.

All fonts load from the box. The editor's MIT notice and the fonts' separate
notices ship with the dashboard assets. Older boards that ask for Liberation
Sans receive the bundled Nunito face in its place because the package's legacy
Liberation 1.05 file lacks a verified redistribution licence for this use.
[Upstream font assets](https://github.com/excalidraw/excalidraw/tree/v0.18.1/packages/excalidraw/fonts) ·
[Self-hosting fonts](https://github.com/excalidraw/excalidraw/blob/v0.18.1/packages/excalidraw/README.md)

The first release stores vector shapes and text. It keeps the public library,
linked content and images out of saved boards. Opening and editing a board
requires a connection to the person's own hub and works without internet.
