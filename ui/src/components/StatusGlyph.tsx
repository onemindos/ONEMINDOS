// SPDX-License-Identifier: Apache-2.0
// One small shape per meaning, so state is never carried by colour alone (WCAG 1.4.1) and two
// different states never share an outline: ok = check, warn = triangle, bad = cross,
// info = "i", neutral/offline = dash, unknown = dashed ring with "?", progress = open arc.
// Unknown is never shaped like ok, and stale (triangle) is never shaped like offline (dash).
import { CircleCheck, CircleMinus, CircleQuestionMark, CircleX, Info, LoaderCircle, Sparkles, TriangleAlert } from 'lucide-react';
import type { Tone } from '../tokens/tokens';
import { cx } from '../lib/cx';

export type GlyphKind = Tone | 'unknown' | 'progress';

const GLYPHS = {
  ok: CircleCheck,
  warn: TriangleAlert,
  bad: CircleX,
  info: Info,
  agent: Sparkles,
  neutral: CircleMinus,
  unknown: CircleQuestionMark,
  progress: LoaderCircle,
} as const;

export interface StatusGlyphProps {
  kind: GlyphKind;
  /** 14 to 16 px in list rows. */
  size?: number;
  /** Spin the progress arc. Stops under prefers-reduced-motion. */
  spin?: boolean;
  className?: string;
}

/** Decorative: the state is always also written as a word next to it. */
export function StatusGlyph({ kind, size = 16, spin = false, className }: StatusGlyphProps) {
  const tone: Tone = kind === 'unknown' ? 'neutral' : kind === 'progress' ? 'info' : kind;
  const Glyph = GLYPHS[kind];
  return <Glyph
    className={cx('om-glyph', `om-tone-${tone}`, `om-glyph-${kind}`, spin && kind === 'progress' && 'om-glyph-spin', className)}
    size={size}
    strokeWidth={2}
    aria-hidden="true"
    focusable="false"
  />;
}
