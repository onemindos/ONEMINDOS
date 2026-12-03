// SPDX-License-Identifier: Apache-2.0
// P1: the centre of the bottom bar. It replaces the old Ask tab button (UNIFIED-NAV 2.1): the disc is drawn from the
// live state, a tap opens OneMind (the sheet from the next PR; until it is mounted, the Ask tab), a hold talks or,
// while Stopped or Not reachable, opens that state's sheet. No gesture here can approve, stop or resume.
import type { BottomTabBarButtonProps } from '@react-navigation/bottom-tabs';
import { useState } from 'react';
import type { GestureResponderEvent } from 'react-native';
import { Disc } from './Disc';
import { DiscStateSheet } from './DiscStateSheet';
import { discAction } from './discState';
import { setDiscBus, useDiscBus } from './discBus';
import { useDisc } from './useDisc';

export interface DiscTabButtonProps extends Pick<BottomTabBarButtonProps, 'onPress'> {
  /** Open the OneMind sheet. Without a host, the press falls through to the tab's own press (the Ask tab). */
  onOpenSheet?: () => void;
  onCloseSheet?: () => void;
  /** Push-to-talk (the talk view, #1524). Absent: a hold does nothing in the other states. */
  onTalk?: () => void;
  haptics?: boolean;
  animated?: boolean;
}

export function DiscTabButton({ onPress, onOpenSheet, onCloseSheet, onTalk, haptics, animated }: DiscTabButtonProps) {
  const disc = useDisc();
  const bus = useDiscBus();
  const [stateSheet, setStateSheet] = useState(false);
  const act = (gesture: 'tap' | 'hold', e: GestureResponderEvent) => {
    const a = discAction(gesture, disc.state, bus.sheetOpen, bus.speaking);
    if (a === 'silence') setDiscBus({ speaking: false }); // the audio only, never a Stop
    else if (a === 'state-sheet') setStateSheet(true);
    else if (a === 'close-sheet') onCloseSheet?.();
    else if (a === 'open-sheet') (onOpenSheet ? onOpenSheet() : onPress?.(e as never));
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
        onPress={(e) => act('tap', e)}
        onLongPress={(e) => act('hold', e)}
      />
      <DiscStateSheet disc={disc} open={stateSheet} onClose={() => setStateSheet(false)} />
    </>
  );
}
