// SPDX-License-Identifier: Apache-2.0
// Only the names. The icons themselves are in appGlyphs.ts, which needs @phosphor-icons/react; the browser tests in
// tests/e2e read appIdentity.ts, and through it this file, without that package.
export const APP_GLYPH_NAMES = [
  'AddressBook', 'Bell', 'ChartLineUp', 'ChatTeardropText', 'FolderSimpleStar', 'Globe', 'Lightbulb', 'LinkSimple',
  'ListChecks', 'MagnifyingGlass', 'MoonStars', 'Octagon', 'Phone', 'PlugsConnected', 'Pulse', 'Question', 'Radio',
  'Archive', 'ArrowCircleUp', 'Books', 'Calculator', 'CalendarDots', 'Chalkboard', 'ChatCircle', 'Clock', 'CloudSun',
  'Crosshair', 'CubeFocus', 'DesktopTower', 'Envelope', 'FilmSlate', 'FlowArrow', 'Folder', 'GearSix', 'Graph',
  'Heart', 'Heartbeat', 'House', 'Images', 'Kanban', 'MapPin', 'MapTrifold', 'Microphone', 'Newspaper', 'NotePencil',
  'Robot', 'Rss', 'Scan', 'SealCheck', 'ShareNetwork', 'Sparkle', 'SquaresFour', 'Storefront', 'Terminal',
  'UsersThree', 'Vault', 'VideoCamera', 'WifiHigh',
] as const;

export type AppGlyphName = typeof APP_GLYPH_NAMES[number];
