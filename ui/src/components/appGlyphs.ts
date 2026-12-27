// SPDX-License-Identifier: Apache-2.0
import {
  AddressBookIcon, ArchiveIcon, ArrowCircleUpIcon, BellIcon, BooksIcon, CalculatorIcon, CalendarDotsIcon,
  ChalkboardIcon, ChartLineUpIcon, ChatCircleIcon, ChatTeardropTextIcon, ClockIcon, CloudSunIcon, CrosshairIcon, CubeFocusIcon,
  DesktopTowerIcon, EnvelopeIcon, FilmSlateIcon, FlowArrowIcon, FolderIcon, GearSixIcon,
  FolderSimpleStarIcon, GlobeIcon, GraphIcon, HeartIcon, HeartbeatIcon, HouseIcon, ImagesIcon, KanbanIcon, LightbulbIcon, LinkSimpleIcon, ListChecksIcon, MagnifyingGlassIcon, MapPinIcon,
  MapTrifoldIcon, MicrophoneIcon, MoonStarsIcon, NewspaperIcon, NotePencilIcon, OctagonIcon, PhoneIcon,
  PlugsConnectedIcon, PulseIcon, QuestionIcon, RadioIcon, RobotIcon, RssIcon,
  ScanIcon, SealCheckIcon, ShareNetworkIcon, SparkleIcon, SquaresFourIcon, StorefrontIcon, TerminalIcon,
  UsersThreeIcon, VaultIcon, VideoCameraIcon, WifiHighIcon, type Icon,
} from '@phosphor-icons/react';
import type { AppGlyphName } from './appGlyphNames';

// OneMind and manifest glyph names. An unknown name uses the catalogue fallback.
const GLYPHS = {
  AddressBook: AddressBookIcon,
  Bell: BellIcon,
  ChartLineUp: ChartLineUpIcon,
  ChatTeardropText: ChatTeardropTextIcon,
  FolderSimpleStar: FolderSimpleStarIcon,
  Globe: GlobeIcon,
  Lightbulb: LightbulbIcon,
  LinkSimple: LinkSimpleIcon,
  ListChecks: ListChecksIcon,
  MagnifyingGlass: MagnifyingGlassIcon,
  MoonStars: MoonStarsIcon,
  Octagon: OctagonIcon,
  Phone: PhoneIcon,
  PlugsConnected: PlugsConnectedIcon,
  Pulse: PulseIcon,
  Question: QuestionIcon,
  Radio: RadioIcon,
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
  Scan: ScanIcon,
  SealCheck: SealCheckIcon,
  ShareNetwork: ShareNetworkIcon,
  Sparkle: SparkleIcon,
  SquaresFour: SquaresFourIcon,
  Storefront: StorefrontIcon,
  Terminal: TerminalIcon,
  UsersThree: UsersThreeIcon,
  Vault: VaultIcon,
  VideoCamera: VideoCameraIcon,
  WifiHigh: WifiHighIcon,
} as const satisfies Record<AppGlyphName, Icon>;

export function isAppGlyph(name: string | null | undefined): name is AppGlyphName {
  return !!name && Object.hasOwn(GLYPHS, name);
}

export function appGlyph(name: string | null | undefined): Icon {
  return isAppGlyph(name) ? GLYPHS[name] : SquaresFourIcon;
}
