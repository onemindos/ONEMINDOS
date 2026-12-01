// SPDX-License-Identifier: Apache-2.0

/** The Legacy mark. Pair it with a visible label when it identifies a control. */
export function LegacyMark({ size = 32 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <path fill="var(--brand-red, #e42332)" d="M16 1Q18 13 31 16Q18 19 16 31Q13 19 1 16Q13 13 16 1Z" />
  </svg>;
}
