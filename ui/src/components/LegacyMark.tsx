// SPDX-License-Identifier: Apache-2.0

/** The four red sections and open cross of the Legacy AI brand mark. */
export function LegacyMark({ size = 32 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 100 100" aria-hidden="true" focusable="false">
    <path fill="#ff2934" d="M47 0v47H0l34-13ZM53 0l13 34 34 13H53ZM0 53h47v47L34 66ZM53 53h47L66 66l-13 34Z" />
  </svg>;
}
