// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { useSignedIn } from '../../session';

export default function CalculatorScreen() {
  const { token } = useSignedIn();
  const gateway = useGateway(token);
  const [expression, setExpression] = useState('');
  const [answer, setAnswer] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  return <>
    <PageHeader title="Calculator" />
    <Card title="Arithmetic">
      <form className="dash-stack" onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setAnswer(undefined);
        setError(undefined);
        try {
          const result = await viaSdk(() => gateway.call<components['schemas']['Calculation']>({
            method: 'GET', path: '/v1/calculator?' + new URLSearchParams({ expression }),
          }));
          setAnswer(result.result);
        } catch (err) {
          setError(err instanceof Error ? err.message : 'Could not calculate.');
        } finally {
          setBusy(false);
        }
      }}>
        <label>Expression <input className="om-input" value={expression} maxLength={160} autoComplete="off"
          onChange={(e) => setExpression(e.target.value)} /></label>
        <p>Use +, −, *, /, % for remainder, and parentheses. Type - for minus.</p>
        <Button type="submit" disabled={busy || !expression.trim()}>Calculate</Button>
        {answer !== undefined && <output aria-live="polite">{answer}</output>}
        {error && <p role="alert">{error}</p>}
      </form>
    </Card>
  </>;
}
