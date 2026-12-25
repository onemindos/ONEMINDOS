// SPDX-License-Identifier: Apache-2.0
import {
  AddressBookIcon, ArchiveIcon, ArrowCircleUpIcon, BooksIcon, CalculatorIcon, CalendarDotsIcon,
  ChalkboardIcon, ChatCircleIcon, ClockIcon, CloudSunIcon, CrosshairIcon, CubeFocusIcon,
  DesktopTowerIcon, EnvelopeIcon, FilmSlateIcon, FlowArrowIcon, FolderIcon, GearSixIcon,
  GraphIcon, HeartIcon, HeartbeatIcon, HouseIcon, ImagesIcon, KanbanIcon, MapPinIcon,
  MapTrifoldIcon, MicrophoneIcon, NewspaperIcon, NotePencilIcon, RobotIcon, RssIcon,
  SealCheckIcon, ShareNetworkIcon, SparkleIcon, SquaresFourIcon, StorefrontIcon, TerminalIcon,
  UsersThreeIcon, VaultIcon, VideoCameraIcon, WifiHighIcon, type Icon,
} from '@phosphor-icons/react';

// Manifest icon names. The colors and the apps using them come from the gateway registry.
const GLYPHS = {
  AddressBook: AddressBookIcon,
  Archive: ArchiveIcon,
  ArrowCircleUp: ArrowCircleUpIcon,
  Books: BooksIcon,
  Calculator: CalculatorIcon,
  CalendarDots: CalendarDotsIcon,
  Chalkboard: ChalkboardIcon,
  ChatCircle: ChatCircleIcon,
  Clock: ClockIcon,
  CloudSun: CloudSunIcon,
  Crosshair: CrosshairIcon,
  CubeFocus: CubeFocusIcon,
  DesktopTower: DesktopTowerIcon,
  Envelope: EnvelopeIcon,
  FilmSlate: FilmSlateIcon,
  FlowArrow: FlowArrowIcon,
  Folder: FolderIcon,
  GearSix: GearSixIcon,
  Graph: GraphIcon,
  Heart: HeartIcon,
  Heartbeat: HeartbeatIcon,
  House: HouseIcon,
  Images: ImagesIcon,
  Kanban: KanbanIcon,
  MapPin: MapPinIcon,
  MapTrifold: MapTrifoldIcon,
  Microphone: MicrophoneIcon,
  Newspaper: NewspaperIcon,
  NotePencil: NotePencilIcon,
  Robot: RobotIcon,
  Rss: RssIcon,
  SealCheck: SealCheckIcon,
  ShareNetwork: ShareNetworkIcon,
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
