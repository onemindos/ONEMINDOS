// SPDX-License-Identifier: Apache-2.0
import {
  AddressBookIcon, ArchiveIcon, ArrowCircleUpIcon, CalendarDotsIcon, CrosshairIcon,
  CubeFocusIcon, DesktopTowerIcon, FlowArrowIcon, FolderIcon, GearSixIcon, GraphIcon,
  HeartbeatIcon, HeartIcon, HouseIcon, ImagesIcon, KanbanIcon, MapTrifoldIcon, NotePencilIcon,
  RobotIcon, RssIcon, SealCheckIcon, SparkleIcon, SquaresFourIcon, StorefrontIcon,
  TerminalIcon, UsersThreeIcon, VaultIcon, VideoCameraIcon, WifiHighIcon, type Icon,
} from '@phosphor-icons/react';

// Manifest icon names. The colors and the apps using them come from the gateway registry.
const GLYPHS = {
  AddressBook: AddressBookIcon,
  Archive: ArchiveIcon,
  ArrowCircleUp: ArrowCircleUpIcon,
  CalendarDots: CalendarDotsIcon,
  Crosshair: CrosshairIcon,
  CubeFocus: CubeFocusIcon,
  DesktopTower: DesktopTowerIcon,
  FlowArrow: FlowArrowIcon,
  Folder: FolderIcon,
  GearSix: GearSixIcon,
  Graph: GraphIcon,
  Heart: HeartIcon,
  Heartbeat: HeartbeatIcon,
  House: HouseIcon,
  Images: ImagesIcon,
  Kanban: KanbanIcon,
  MapTrifold: MapTrifoldIcon,
  NotePencil: NotePencilIcon,
  Robot: RobotIcon,
  Rss: RssIcon,
  SealCheck: SealCheckIcon,
  Sparkle: SparkleIcon,
  Storefront: StorefrontIcon,
  Terminal: TerminalIcon,
  UsersThree: UsersThreeIcon,
  Vault: VaultIcon,
  VideoCamera: VideoCameraIcon,
  WifiHigh: WifiHighIcon,
} as const satisfies Record<string, Icon>;

export function appGlyph(name: string | null | undefined): Icon {
  return name && Object.hasOwn(GLYPHS, name) ? GLYPHS[name as keyof typeof GLYPHS] : SquaresFourIcon;
}
