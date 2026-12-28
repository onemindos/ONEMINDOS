<!-- SPDX-License-Identifier: Apache-2.0 -->
# App names and icons

The desktop has one front door for apps (D-016). The shared browser UI reads OneMind app names, glyphs and gradient colours from `ui/src/components/appIdentity.ts`. Each glyph meets 3:1 contrast against both ends of its gradient. Apps that supply an image keep it. An app without an image gets a glyph and colour based on its category. The shell still reads availability and permissions from the existing screen registry and gateway.

## Debian

Debian 13 supplies labwc 0.8.3-1 for the native desktop and Chromium 156.0.8078.79-1~deb13u1 for the box browser. These tiles are part of the shared OneMind page because it must also render in the browsers on phones, tablets and other computers.

## Security

The app identity lists presentation data. The gateway still controls the available apps and their actions. The tile renderer validates image sources and uses a local glyph when an image fails to load.
