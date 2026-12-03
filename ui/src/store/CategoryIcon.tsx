// SPDX-License-Identifier: Apache-2.0
import {
  ChevronLeft, Copy, EyeOff, Funnel, RotateCcw, Square, SquareTerminal, Trash2,
} from 'lucide-react';
import { LucideGlyph } from '../components/Icon';
import { ShellIcon, type ShellIconName } from '../shell/icons';

const SHELL = {
  home: 'home',
  folder: 'folder',
  play: 'play',
  note: 'note',
  tasks: 'tasks',
  chat: 'chat',
  agent: 'agent',
  flow: 'flow',
  lock: 'lock',
  activity: 'activity',
  radar: 'radar',
  code: 'code',
  heart: 'heart',
  wallet: 'wallet',
  book: 'book',
  radio: 'radio',
  sparkle: 'agent',
  grid: 'apps',
  download: 'download',
  eye: 'eye',
  box: 'box',
} as const satisfies Record<string, ShellIconName>;

const STORE = {
  copy: Copy,
  eyeOff: EyeOff,
  stop: Square,
  restart: RotateCcw,
  trash: Trash2,
  terminal: SquareTerminal,
  filter: Funnel,
  chevronLeft: ChevronLeft,
} as const;

export type CategoryIconName = keyof typeof SHELL | keyof typeof STORE;

export function CategoryIcon({ name, size = 20, label }: { name: CategoryIconName; size?: number; label?: string }) {
  if (Object.hasOwn(SHELL, name)) return <ShellIcon name={SHELL[name as keyof typeof SHELL]} size={size} label={label} />;
  return <LucideGlyph glyph={STORE[name as keyof typeof STORE]} size={size} label={label} />;
}
