// SPDX-License-Identifier: Apache-2.0
import { programName } from './programName';

it.each([
  ['vlc-3.0.21-win64.exe', 'vlc'], ['Firefox Setup 140.0.exe', 'Firefox'], ['signal-desktop_7.2.0_amd64.deb', 'signal desktop'],
  ['setup.exe', 'setup'], ['tool', 'tool'], ['7zip.exe', '7zip'], ['.exe', 'exe'],
])('finds the program in %s', (file, name) => expect(programName(file)).toBe(name));
