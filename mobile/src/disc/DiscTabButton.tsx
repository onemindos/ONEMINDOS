// SPDX-License-Identifier: Apache-2.0
// P1: the centre of the bottom bar. It replaces the old Ask tab button (UNIFIED-NAV 2.1): the disc is drawn from the
// live state, a tap opens OneMind (the sheet from the next PR; until it is mounted, the Ask tab), a hold talks or,
// while Stopped or Not reachable, opens that state's sheet. No gesture here can approve, stop or resume.
import type { BottomTabBarButtonProps } from '@react-navigation/bottom-tabs';
import { useState } from 'react';
import { OneMindSheet, type SheetProps } from '../sheet/OneMindSheet';
import { Disc } from './Disc';
import { DiscStateSheet } from './DiscStateSheet';
import { discAction } from './discState';
import { setDiscBus, useDiscBus } from './discBus';
import { useDisc } from './useDisc';

export interface DiscTabButtonProps extends Pick<BottomTabBarButtonProps, 'onPress'>, SheetProps {
  /** Push-to-talk (the talk view, #1524). Absent: a hold does nothing in the other states. */
  onTalk?: () => void;
  haptics?: boolean;
  animated?: boolean;
}

export function DiscTabButton({ onTalk, haptics, animated, ...sheet }: DiscTabButtonProps) {
  const disc = useDisc();
  const bus = useDiscBus();
  const [stateSheet, setStateSheet] = useState(false);
  const act = (gesture: 'tap' | 'hold') => {
    const a = discAction(gesture, disc.state, bus.sheetOpen, bus.speaking);
    if (a === 'silence') setDiscBus({ speaking: false }); // the audio only, never a Stop
    else if (a === 'state-sheet') setStateSheet(true);
    else if (a === 'close-sheet') setDiscBus({ sheetOpen: false });
    else if (a === 'open-sheet') setDiscBus({ sheetOpen: true });
    else if (a === 'talk') onTalk?.();
  };
  return (
    <>
      <Disc
        testID="tab-ask"
        state={disc.state}
        detail={disc.detail}
        mode={disc.signals.mode}
        progress={bus.movingIn}
        haptics={haptics}
        animated={animated}
        selected={bus.sheetOpen}
        onPress={() => act('tap')}
        onLongPress={() => act('hold')}
      />
      <OneMindSheet {...sheet} />
      <DiscStateSheet disc={disc} open={stateSheet} onClose={() => setStateSheet(false)} />
    </>
  );
}
