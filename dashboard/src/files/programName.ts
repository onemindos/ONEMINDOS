// SPDX-License-Identifier: Apache-2.0
const NOISE = /^(setup|install|installer|win|win32|win64|windows|mac|macos|osx|linux|x64|x86|amd64|arm64|aarch64|portable|latest|release|stable|v?\d+[a-z]?\d*)$/i;

/** The program's name in an installer's file name, for the Market's search: "vlc-3.0.21-win64.exe" gives "vlc". */
export function programName(file: string): string {
  const stem = file.replace(/\.[^.]*$/, '') || file;
  const words = stem.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const kept = words.filter((w) => !NOISE.test(w));
  return (kept.length ? kept : words).join(' ');
}
