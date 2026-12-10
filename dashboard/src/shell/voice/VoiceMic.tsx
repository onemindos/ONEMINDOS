// SPDX-License-Identifier: Apache-2.0
import type { KeyboardEvent, RefObject } from 'react';
import { Icon } from '@onemind/ui';
import type { PushToTalk } from './usePushToTalk';

/** The hold-to-talk button: pointer down starts, up or leaving stops; Space or Enter held does the same. */
export function VoiceMic({ talk, className, buttonRef }: {
  talk: PushToTalk; className?: string; buttonRef?: RefObject<HTMLButtonElement | null>;
}) {
  if (!talk.supported) return null;
  const hold = (e: KeyboardEvent) => { if ((e.code === 'Space' || e.code === 'Enter') && !e.repeat) { e.preventDefault(); talk.start(); } };
  const release = (e: KeyboardEvent) => { if (e.code === 'Space' || e.code === 'Enter') talk.stop(); };
  const label = talk.state === 'listening' ? 'Listening, let go to send' : talk.state === 'sending' ? 'Sending to the box' : 'Hold to talk (Alt V)';
  return (
    <button
      ref={buttonRef}
      type="button"
      className={className ?? 'dsk-runbar-mic'}
      aria-label={label}
      aria-pressed={talk.state === 'listening'}
      aria-keyshortcuts="Alt+V"
      disabled={talk.state === 'sending'}
      data-state={talk.state}
      title={label}
      onPointerDown={(e) => { e.preventDefault(); talk.start(); }}
      onPointerUp={talk.stop}
      onPointerLeave={talk.stop}
      onPointerCancel={talk.stop}
      onKeyDown={hold}
      onKeyUp={release}
    >
      <Icon name="microphone" size={16} />
    </button>
  );
}
