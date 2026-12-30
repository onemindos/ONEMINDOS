// SPDX-License-Identifier: Apache-2.0
// One icon set for every built-in screen, app and Settings section: Phosphor Icons (MIT licence, compatible with
// Apache-2.0; see icons/LICENSE-ICONS.md). One weight (regular), one grid, so the dock, the launcher, the Settings list
// and the box desktop's bar read as one family. Bundled from the pinned npm package at build time: no runtime fetch.
// Each id has its own glyph (no two screens share one). The same glyphs are vendored as SVG files for the box desktop
// (os/rootfs/layers/desktop-pc/usr/share/onemind/icons, made by scripts/vendor-desktop-icons.mjs).
import {
  ArchiveIcon, ArrowCircleUpIcon, BellIcon, BellRingingIcon, BookOpenIcon, BrowsersIcon, CalendarCheckIcon, CameraIcon,
  ChartLineIcon, ClockIcon, CloudArrowUpIcon, CompassIcon, CpuIcon, DatabaseIcon, DesktopIcon,
  DevicesIcon, EyeIcon, FingerprintIcon, FirstAidKitIcon, FlowArrowIcon, FolderIcon, GaugeIcon, GearSixIcon,
  GlobeHemisphereWestIcon, GlobeIcon, GraphIcon, HardDriveIcon, HardDrivesIcon, HeartbeatIcon, HouseIcon, ImagesIcon, InfoIcon,
  KeyIcon, LayoutIcon, ListChecksIcon, LockKeyIcon, MagnifyingGlassIcon, MapTrifoldIcon, MonitorPlayIcon, NotePencilIcon, PlugsIcon,
  PulseIcon, PuzzlePieceIcon, RobotIcon, SealCheckIcon, ShareNetworkIcon, ShieldCheckIcon, ShieldStarIcon, SlidersIcon,
  SparkleIcon, SquaresFourIcon, StopCircleIcon, StorefrontIcon, TerminalWindowIcon, TextAaIcon, ToolboxIcon, TrashIcon,
  ToggleLeftIcon, TranslateIcon, UserCirclePlusIcon, UsersThreeIcon, VaultIcon, VideoCameraIcon, WifiHighIcon, WrenchIcon, RadioIcon,
  type Icon,
} from '@phosphor-icons/react';

/** Screen ids (dashboard/src/screens/<id>) and app ids that have an identity of their own. */
export const SCREEN_GLYPHS = {
  home: HouseIcon, overview: LayoutIcon, spaces: SquaresFourIcon, map: MapTrifoldIcon, approvals: SealCheckIcon,
  files: FolderIcon, market: StorefrontIcon, backups: ArchiveIcon, machines: HardDrivesIcon, fabric: GraphIcon,
  legacy: RobotIcon, apps: SquaresFourIcon, installed: PuzzlePieceIcon, settings: GearSixIcon, trash: TrashIcon,
  notes: NotePencilIcon, terminal: TerminalWindowIcon, browser: BrowsersIcon, updates: ArrowCircleUpIcon, activity: PulseIcon,
  network: WifiHighIcon, storage: DatabaseIcon, usage: GaugeIcon, alerts: BellRingingIcon, search: MagnifyingGlassIcon,
  ask: SparkleIcon, agents: RobotIcon, automation: FlowArrowIcon, photos: ImagesIcon, cameras: VideoCameraIcon,
  vault: VaultIcon, modes: SlidersIcon, stop: StopCircleIcon, nodes: HardDrivesIcon, 'add-machine': UserCirclePlusIcon,
  devices: DevicesIcon, health: HeartbeatIcon, troubleshoot: WrenchIcon, library: BookOpenIcon, tips: CompassIcon,
  graph: GraphIcon, 'file-sharing': ShareNetworkIcon, migrate: CloudArrowUpIcon, plugins: PlugsIcon,
  dashboards: ChartLineIcon, work: ListChecksIcon, world: GlobeHemisphereWestIcon, studio: ToolboxIcon,
  display: MonitorPlayIcon, 'desktop-apps': DesktopIcon, connectors: PlugsIcon, 'control-hub': SlidersIcon,
  feed: BellIcon, spatial: CameraIcon, tak: CompassIcon, calendar: CalendarCheckIcon,
  oneradio: RadioIcon,
  // The box's own programs on its own screen (WO-75): the browser has the glyph of the box's bar.
  'box-browser': BrowsersIcon, 'box-files': HardDriveIcon,
} as const satisfies Record<string, Icon>;

/** Settings sections (ui/src/settings SETTINGS_SECTIONS ids). */
export const SETTINGS_GLYPHS = {
  accessibility: EyeIcon, appearance: TextAaIcon, desktop: DesktopIcon, region: TranslateIcon, 'default-apps': BrowsersIcon,
  account: UserCirclePlusIcon, users: UsersThreeIcon, ai: SparkleIcon, agents: RobotIcon, security: ShieldCheckIcon,
  'sign-in-keys': FingerprintIcon, 'lock-screen': LockKeyIcon, verification: ShieldStarIcon, 'standing-approvals': CalendarCheckIcon,
  permissions: KeyIcon, 'activity-monitor': CpuIcon, devices: DevicesIcon, network: WifiHighIcon, storage: DatabaseIcon,
  time: ClockIcon, recovery: FirstAidKitIcon, care: HeartbeatIcon, backups: ArchiveIcon, updates: ArrowCircleUpIcon,
  notifications: BellIcon, automation: FlowArrowIcon, apps: SquaresFourIcon, about: InfoIcon,
  'file-sharing': ShareNetworkIcon, 'plugin-keys': PuzzlePieceIcon, 'optional-features': ToggleLeftIcon,
} as const satisfies Record<string, Icon>;

export const DEFAULT_GLYPH: Icon = GlobeIcon;
export const LOCK_GLYPH: Icon = LockKeyIcon;

export function screenGlyph(id: string): Icon | undefined {
  return Object.hasOwn(SCREEN_GLYPHS, id) ? SCREEN_GLYPHS[id as keyof typeof SCREEN_GLYPHS] : undefined;
}

export function settingsGlyph(id: string): Icon | undefined {
  return Object.hasOwn(SETTINGS_GLYPHS, id) ? SETTINGS_GLYPHS[id as keyof typeof SETTINGS_GLYPHS] : undefined;
}
