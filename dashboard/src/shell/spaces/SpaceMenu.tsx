// SPDX-License-Identifier: Apache-2.0
// The Space's name in the menu bar, and the menu it opens. SpacesWorkspace owns what the menu does and draws this
// into the bar (a portal), because the Space's page is inert while an app window is in front and the bar never is.
import { useEffect, useState, type ReactNode, type RefObject } from 'react';
import { Icon } from '@onemind/ui';
import { PanelPlace, useBarItem } from '../bar/barItem';
import { Group, Row } from '../bar/parts';

/** Closes the menu, gives the focus back to the Space's name, then acts: a dialog opened here returns there too. */
export type RunFromMenu = (action: () => void) => void;

export interface SpaceSaving {
  /** Why the last change was not saved. */
  error?: string;
  /** A change waits for the hub, or is on its way. */
  pending: boolean;
  /** The hub has been asked and has not answered yet. */
  saving: boolean;
}

const SLOW_MS = 1000;
function useSlow(active: boolean) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => setSlow(true), SLOW_MS);
    return () => {
      window.clearTimeout(timer);
      setSlow(false);
    };
  }, [active]);
  return active && slow;
}

export function SpaceMenu({ name, state, retry, reload, trigger, takeFocus, children }: {
  name: string;
  state: SpaceSaving;
  retry: () => void;
  reload: () => void;
  trigger: RefObject<HTMLButtonElement | null>;
  /** Set when the name left the bar with the focus on it (a reload from the hub): it takes the focus back. */
  takeFocus: RefObject<boolean>;
  children: (open: boolean, run: RunFromMenu) => ReactNode;
}) {
  const item = useBarItem('space', trigger);
  const { open, run } = item;
  const slow = useSlow(state.saving && !state.error);

  useEffect(() => {
    if (!takeFocus.current) return;
    takeFocus.current = false;
    trigger.current?.focus();
  }, [takeFocus, trigger]);

  const said = state.error ? 'Changes not saved' : state.pending ? 'Saving…' : 'Saved on hub';
  return <div className="dsk-space bar-item" {...item.root}>
    <button type="button" className="dsk-preview-control bar-button dsk-space-name" title={name}
      aria-label={`Space menu, current Space: ${name}${state.error ? ', changes not saved' : ''}`}
      data-unsaved={state.error ? '' : undefined} {...item.trigger}>
      {state.error && <Icon className="dsk-space-mark" name="alert" size={14} />}
      <span className="dsk-space-text">{name}</span>
    </button>
    {/* Always said to a screen reader; seen only while the hub is slow to answer. */}
    <span role="status" className={slow ? 'dsk-space-saving' : 'om-visually-hidden'}>{said}</span>
    {/* The panel can take the focus itself, so a click on a line of text, or on a button in Safari, does not close it. */}
    <PanelPlace open={open}><div className="bar-panel dsk-space-menu" data-width="menu" data-start-on-chosen="" role="group" aria-label="Space menu" {...item.panel}>
      {open && state.error && <Group label="Not saved">
        <p className="bar-text dsk-space-failed">Your last change was not saved. {state.error}</p>
        <Row icon="restart" first onClick={() => run(retry)}>Try again</Row>
        <Row icon="updates" onClick={() => run(reload)}>Reload from hub</Row>
      </Group>}
      {children(open, run)}
    </div></PanelPlace>
  </div>;
}
