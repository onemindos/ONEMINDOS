// SPDX-License-Identifier: Apache-2.0
// Settings > Appearance, "Sound output": says that OneMind cannot read the box's sound yet. It asks nothing and names no
// output or level, because the hub offers none. It goes away when the hub offers sound (`connect` in shell/bar/controls.ts).
import { useContext } from 'react';
import { Card } from '@onemind/ui';
import { ControlsContext, NOT_CONNECTED } from '../shell/bar/controls';

export function SoundCard() {
  if (useContext(ControlsContext).sound.connect) return null;
  return (
    <Card title="Sound output">
      <p>{NOT_CONNECTED}</p>
      <p className="om-hint">OneMind cannot tell yet which speakers or headphones this box uses, or how loud they are.</p>
    </Card>
  );
}
