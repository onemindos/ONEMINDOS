// SPDX-License-Identifier: Apache-2.0
import { uuid4, type components, type operations } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { useBuiltinClient } from '../registry';

type NearbyView = components['schemas']['NearbyView'];
type Change = operations['nearby.change']['requestBody']['content']['application/json'];

export function NearbyScreen() {
  const sdk = useBuiltinClient();
  const { account, principal } = useSignedIn();
  const me = account?.id ?? principal?.id;
  const view = usePoll(() => viaSdk(() => sdk.call<NearbyView>({ method: 'GET', path: '/v1/nearby-share' })), 4_000);
  const [busy, setBusy] = useState(false);
  const previous = useRef<{ body: string; key: string } | undefined>(undefined);
  const run = useRun();
  async function send(body: Change) {
    if (busy) return;
    setBusy(true);
    try {
      const signature = JSON.stringify(body);
      if (previous.current?.body !== signature) previous.current = { body: signature, key: uuid4() };
      const key = previous.current.key;
      const sent = await run(() => viaSdk(() => sdk.call<NearbyView>({
        method: 'POST', path: '/v1/nearby-share', body, headers: { 'Idempotency-Key': key },
      })), 'Could not update the file offer');
      if (sent) previous.current = undefined;
      await view.reload();
    } finally {
      setBusy(false);
    }
  }

  return <div className="dash-stack">
    <PageHeader title="Nearby Share" />
    <Load res={view} what="Nearby Share">{({ people, offers, max_file_bytes }) => <>
      <Card title="Offer a file">
        <p>Pick a file already in Files. The recipient chooses whether to save a copy to their Files Home. Offers last 10 minutes.</p>
        <form className="dash-stack" onSubmit={e => {
          e.preventDefault();
          const fields = new FormData(e.currentTarget);
          void send({ action: 'offer', to: String(fields.get('to')), root: String(fields.get('root')), path: String(fields.get('path')) });
        }}>
          <label>Recipient <select name="to" className="om-input" required>
            <option value="">Choose a recipient</option>
            {people.map(person => <option key={person.id} value={person.id}>{person.same_account ? 'Another sign-in on my account' : person.name}</option>)}
          </select></label>
          <label>Files space <select name="root" className="om-input">
            {me && <option value={`home:${me}`}>Home</option>}
            <option value="shared">Shared</option>
          </select></label>
          <label>File path <input name="path" className="om-input" required maxLength={4096} /></label>
          <p>Limit {(max_file_bytes / 1024 ** 2).toLocaleString()} MiB per file.</p>
          <div><Button type="submit" disabled={busy || !!view.error}>Offer file</Button> <Link to="/files">Browse Files</Link></div>
        </form>
      </Card>
      <Card title="File offers">
        {offers.length === 0 && <p>No file offers for this sign-in.</p>}
        {offers.map(offer => <div className="dash-row" key={offer.id}>
          <p>{offer.name} · {offer.incoming ? 'From' : 'To'} {offer.peer} · {offer.size.toLocaleString()} bytes</p>
          {offer.state === 'offered' ? offer.incoming ? <>
            <Button disabled={busy || !!view.error} onClick={() => void send({ action: 'accept', id: offer.id })}>Accept and save</Button>
            <Button variant="secondary" disabled={busy || !!view.error} onClick={() => void send({ action: 'decline', id: offer.id })}>Decline</Button>
          </> : <Button variant="secondary" disabled={busy || !!view.error} onClick={() => void send({ action: 'withdraw', id: offer.id })}>Withdraw</Button>
            : <p>{offer.saved_path ? <>In <Link to="/files">Files Home</Link> {offer.saved_path}</> : offer.state}</p>}
        </div>)}
      </Card>
    </>}</Load>
  </div>;
}
