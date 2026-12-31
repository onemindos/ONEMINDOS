# Icon licence

The built-in screen, app and Settings icons are Phosphor Icons (https://phosphoricons.com), version 2.1.x, regular weight.

- Licence: MIT, Copyright (c) 2020 Phosphor Icons. MIT is compatible with this repository's Apache-2.0 licence.
- In the dashboard they come from the pinned npm package `@phosphor-icons/react` (bundled at build time, never fetched at run time).
- On the box desktop they are vendored SVG files in `os/rootfs/layers/desktop-pc/usr/share/onemind/icons/`, written by `scripts/vendor-desktop-icons.mjs` from the same package; the licence text ships next to them as `LICENSE`. The box's bar has its own in `icons/bar/`, drawn from the dashboard's components by `scripts/bar-icons.tsx`: Phosphor marks on the app tiles, Lucide (ISC) symbols; both licences are in `LICENSE`.
- Lucide (ISC) still draws the small interface symbols (chevrons, close, search field); those are not identity icons.
