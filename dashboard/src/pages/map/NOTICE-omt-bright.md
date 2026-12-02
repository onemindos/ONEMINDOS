<!-- SPDX-License-Identifier: Apache-2.0 -->
# Notices for `onemind-omt-bright.json`

`onemind-omt-bright.json` is derived from **OSM Bright (GL style)** of the OpenMapTiles project,
<https://github.com/openmaptiles/osm-bright-gl-style>, commit `563b249f7ae71528b1f1e327cb9c019d0dda4c50`
(the upstream `style.json` has sha256 `f22ea32155549fb694581d3623ecbb32edea68f599e19861f06b4c62d1d524ce`).

What OneMind changed: `glyphs` and `sprite` point at this box (`/map-assets/`), the tile source is a placeholder
(`pmtiles://PACK`) that the map screen replaces with the installed archive, the MapTiler URLs are gone, and the
`Noto Sans Bold` font is replaced by `Noto Sans Medium` (the weights in the pinned glyph set). Nothing else was edited.

## Code licence: BSD 3-Clause

Copyright (c) 2024, MapTiler.com & OpenMapTiles contributors.
Copyright (c) 2014, Mapbox.
All rights reserved. Modifications by MapTiler.com & OpenMapTiles contributors.
Derived from "Mapbox Open Styles" <https://github.com/mapbox/mapbox-gl-styles>.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
following conditions are met:

* Redistributions of source code must retain the above copyright notice, this list of conditions and the following
  disclaimer.
* Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following
  disclaimer in the documentation and/or other materials provided with the distribution.
* Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote
  products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

## Design licence: CC-BY 4.0 (OpenMapTiles)

The map is styled from OpenMapTiles data with the CC-BY 4.0 design licence
<https://github.com/openmaptiles/openmaptiles/blob/master/LICENSE.md>. A map that uses this style must visibly credit
**© OpenMapTiles** and **© OpenStreetMap contributors**: the style's source attribution carries both, and MapLibre
shows it in the corner of the map. The look derives from OSM Bright of Mapbox Open Styles (CC-BY 3.0).

## Fonts and sprites

Glyphs: Noto Sans from `protomaps/basemaps-assets` at `028c18f713baecad011301ff7a69acc39bcc2ae7`, SIL Open Font
License 1.1 (shipped as `/map-assets/fonts/OFL.txt`). Sprites: the same repository, MIT. The sprite has no icons for
some OSM Bright points of interest, which then draw without an icon. Licence of the upstream OSM Bright sprite:
UNVERIFIED, so it is not used.
