// SPDX-License-Identifier: Apache-2.0
import {
  ArrowRight, BookOpen, Box, Cloud, CodeXml, Command, CornerDownLeft, Download, Eye,
  FileText, FingerprintPattern, Folder, Globe, HardDrive, Heart, Inbox, KeyRound,
  ListChecks, MessageSquareText, Palette, Radar, Radio, Smartphone, SquarePlay, Undo2, Wallet, WifiOff, Workflow,
} from 'lucide-react';
import { Icon, ICON_NAMES, LucideGlyph, type IconName, type IconProps } from '../components/Icon';

const EXTRA = {
  folder: Folder,
  play: SquarePlay,
  note: FileText,
  tasks: ListChecks,
  chat: MessageSquareText,
  flow: Workflow,
  radar: Radar,
  code: CodeXml,
  heart: Heart,
  wallet: Wallet,
  book: BookOpen,
  radio: Radio,
  command: Command,
  inbox: Inbox,
  enter: CornerDownLeft,
  arrow: ArrowRight,
  key: KeyRound,
  disk: HardDrive,
  cloud: Cloud,
  download: Download,
  offline: WifiOff,
  globe: Globe,
  undo: Undo2,
  brush: Palette,
  passkey: FingerprintPattern,
  box: Box,
  eye: Eye,
  phone: Smartphone,
} as const;

export type ExtraIconName = keyof typeof EXTRA;
export type ShellIconName = IconName | ExtraIconName;
export const SHELL_ICON_NAMES: ShellIconName[] = [...ICON_NAMES, ...Object.keys(EXTRA) as ExtraIconName[]];

export interface ShellIconProps extends Omit<IconProps, 'name'> {
  name: ShellIconName;
}

function isExtra(name: ShellIconName): name is ExtraIconName {
  return Object.hasOwn(EXTRA, name);
}

export function ShellIcon({ name, ...props }: ShellIconProps) {
  return isExtra(name) ? <LucideGlyph glyph={EXTRA[name]} {...props} /> : <Icon name={name} {...props} />;
}
