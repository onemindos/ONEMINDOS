// SPDX-License-Identifier: Apache-2.0
import { useContext, useId, useRef, useState, type FormEvent, type RefObject } from 'react';
import { useNavigate } from 'react-router';
import { Button, Dialog, LegacyMark, PageHeader } from '@onemind/ui';
import { openUrl } from '../../data/adapters';
import { useHub } from '../../data/hub';
import { openAppOrSay } from '../../lib/openApp';
import { useSignedIn } from '../../session';
import { useShell } from '../Shell';
import { href } from '../routes';
import { SpacesInfoContext } from '../spacesInfo';
import './ask.css';

const normalize = (value: string) => value.trim().replace(/\s+/g, ' ').toLocaleLowerCase();

function askIntent(value: string) {
  const query = normalize(value);
  const app = query.startsWith('open ');
  const space = /^(?:switch to|go to) /.test(query);
  return { name: query.replace(/^(?:open|switch to|go to|show) /, ''), scope: app ? 'app' : space ? 'space' : 'either' };
}

function AskForm({ focus, onOpened }: { focus?: RefObject<HTMLInputElement | null>; onOpened?: () => void }) {
  const { api, mock } = useSignedIn();
  const { apps } = useHub();
  const { nav } = useShell();
  const fieldId = useId();
  const info = useContext(SpacesInfoContext);
  const navigate = useNavigate();
  const [value, setValue] = useState('');
  const [error, setError] = useState('');

  function open(path: string) {
    onOpened?.();
    navigate(path);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { name, scope } = askIntent(value);
    if (!name) return;

    if (scope !== 'app') {
      const space = info?.spaces.find(space => [space.name, space.id].some(item => normalize(item) === name));
      if (space) {
        open(`/spaces?show=${encodeURIComponent(space.id)}`);
        return;
      }
      if (scope === 'space') {
        setError(info ? 'No Space matches that name.' : 'Spaces is not connected yet.');
        return;
      }
    }
    const app = !mock && apps.data?.find(app => app.installed && [app.name ?? '', app.id].some(item => normalize(item) === name));
    if (app) {
      if (app.browser) open(href.browser(app.id));
      else {
        const url = openUrl(app);
        if (url) {
          openAppOrSay(api, app.name ?? app.id, url);
          onOpened?.();
        } else open(href.manage(app.id));
      }
      return;
    }

    const screen = nav.find(screen => (
      [screen.label, screen.id, screen.id === 'map' ? 'OneMap' : ''].some(item => normalize(item) === name)
    ));
    if (screen) {
      open(screen.href);
      return;
    }
    if (name === 'legacy') {
      open('/legacy');
      return;
    }

    if (mock) {
      setError('Legacy is not connected yet. Enter an app or Space name.');
      return;
    }
    onOpened?.();
    navigate('/legacy', { state: { askDraft: value.trim(), placeId: info?.placeId } });
  }

  return <form className="ask-bar" onSubmit={submit}>
    <div className="ask-bar-entry">
      <LegacyMark size={24} />
      <label className="om-visually-hidden" htmlFor={fieldId}>Ask Legacy or open anything</label>
      <input id={fieldId} ref={focus} type="search" value={value} placeholder="Ask Legacy or open anything"
        onChange={event => { setValue(event.currentTarget.value); setError(''); }} />
      <Button type="submit" size="sm">Open</Button>
    </div>
    <p className="om-hint"><strong>Legacy sees:</strong> {info?.name ?? 'Desktop'}, panels {info?.panels.length ? info.panels.join(', ') : 'none'}</p>
    {error && <p role="status">{error}</p>}
  </form>;
}

export function AskBar({ onClose }: { onClose: () => void }) {
  const focus = useRef<HTMLInputElement>(null);
  return <Dialog open title="Ask" size="lg" onClose={onClose} initialFocus={focus}>
    <AskForm focus={focus} onOpened={onClose} />
  </Dialog>;
}

export function AskPage() {
  return <div className="dash-stack"><PageHeader title="Ask" /><AskForm /></div>;
}
