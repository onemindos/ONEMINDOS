// SPDX-License-Identifier: Apache-2.0
import type { AppIconProps } from '@onemind/ui';
import { PROGRAM_LABELS, type BoxProgram } from './boxScreen';

const IDENTITIES = { browser: 'box-browser', terminal: 'terminal', files: 'box-files' } satisfies Record<BoxProgram, string>;

export function boxProgramIcon(program: BoxProgram): AppIconProps['app'] {
  return { id: IDENTITIES[program], name: PROGRAM_LABELS[program] };
}
