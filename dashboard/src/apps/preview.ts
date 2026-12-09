// SPDX-License-Identifier: Apache-2.0
/** First readable line of a record body, stripped of Markdown marks, for a list preview. */
export function previewLine(body: string, max = 140): string | undefined {
  const line = body.split('\n').map((l) => l.replace(/^[\s>#*\-+\d.]+/, '').replace(/[*_`~[\]]/g, '').trim()).find(Boolean);
  if (!line) return undefined;
  return line.length > max ? `${line.slice(0, max - 1)}…` : line;
}
