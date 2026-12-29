// SPDX-License-Identifier: Apache-2.0
// Settings > Appearance, "Sound output": says that this page does not show the box's sound yet. It asks nothing and names no
// output or level. It goes away when the page can show the sound (`connect` in shell/bar/controls.ts).
import { useContext } from 'react';
import { Card } from '@onemind/ui';
import { ControlsContext, NOT_CONNECTED } from '../shell/bar/controls';

export function SoundCard() {
  if (useContext(ControlsContext).sound.connect) return null;
  return (
    <Card title="Sound output">
      <p>{NOT_CONNECTED}</p>
      <p className="om-hint">This page cannot show yet which speakers or headphones this box uses, or how loud they are.</p>
    </Card>
  );
}
