// SPDX-License-Identifier: Apache-2.0
import {
  Activity, Battery, Bluetooth, HeartPulse, LogOut, Power, RotateCcw, NotebookPen, Store, SunDim, Volume2, BatteryCharging, BatteryFull, BatteryLow, BatteryMedium, BatteryWarning, Bell, Check, ChevronRight,
  Clock, Copy, Minus, Square, DatabaseBackup, EthernetPort, ExternalLink, Gauge,
  Globe, Grid2x2, HardDrive, House, Info, Link2, Lock, Map, Menu, Mic, Monitor, Moon,
  Layers, MessagesSquare, Network, Plus, RadioTower, ScrollText, Smartphone, List, Zap, QrCode, RefreshCw, Search, Server, ShieldCheck, SlidersHorizontal,
  Sparkles, Sun, Trash2, TriangleAlert, UserRound, UsersRound, Wifi, WifiOff, X, type LucideIcon,
} from 'lucide-react';

const ICONS = {
  home: House,
  map: Map,
  apps: Grid2x2,
  approvals: ShieldCheck,
  activity: Activity,
  nodes: Server,
  backups: DatabaseBackup,
  updates: RefreshCw,
  bell: Bell,
  settings: SlidersHorizontal,
  user: UserRound,
  people: UsersRound,
  agent: Sparkles,
  check: Check,
  x: X,
  alert: TriangleAlert,
  info: Info,
  plus: Plus,
  chevron: ChevronRight,
  external: ExternalLink,
  sun: Sun,
  moon: Moon,
  lock: Lock,
  search: Search,
  link: Link2,
  network: Globe,
  qr: QrCode,
  clock: Clock,
  menu: Menu,
  monitor: Monitor,
  storage: HardDrive,
  gauge: Gauge,
  trash: Trash2,
  hub: Network,
  battery: Battery,
  'battery-full': BatteryFull,
  'battery-medium': BatteryMedium,
  'battery-low': BatteryLow,
  'battery-warning': BatteryWarning,
  'battery-charging': BatteryCharging,
  wifi: Wifi,
  'wifi-off': WifiOff,
  ethernet: EthernetPort,
  microphone: Mic,
  bluetooth: Bluetooth,
  health: HeartPulse,
  'sign-out': LogOut,
  power: Power,
  notes: NotebookPen,
  market: Store,
  restart: RotateCcw,
  brightness: SunDim,
  sound: Volume2,
  phone: Smartphone,
  layers: Layers,
  radio: RadioTower,
  messages: MessagesSquare,
  text: ScrollText,
  list: List,
  live: Zap,
  'window-minimise': Minus,
  'window-full': Square,
  'window-back': Copy,
} as const;

export type IconName = keyof typeof ICONS;
export const ICON_NAMES = Object.keys(ICONS) as IconName[];

export interface IconProps {
  name: IconName;
  /** px; default 20 */
  size?: number;
  /** Accessible name. Without it the icon is decorative and hidden from assistive tech. */
  label?: string;
  className?: string;
}

/** Shared styling for the interface icon sets. */
export function LucideGlyph({ glyph: Glyph, size = 20, label, className }: Omit<IconProps, 'name'> & { glyph: LucideIcon }) {
  return <Glyph
    className={className ? `om-icon ${className}` : 'om-icon'}
    size={size}
    strokeWidth={1.75}
    role={label ? 'img' : undefined}
    aria-label={label}
    aria-hidden={label ? undefined : true}
    focusable="false"
  />;
}

export function Icon({ name, ...props }: IconProps) {
  return <LucideGlyph glyph={ICONS[name]} {...props} />;
}
