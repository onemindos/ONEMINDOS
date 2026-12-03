// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react-native';
import { BoardPreview, boardPreview } from './BoardPreview';

const shape = { id: 'point', type: 'text', x: -5, y: 20, width: 110, height: 28, angle: 0, text: 'Workshop map' };

it('reads the stored portable record and rejects non-finite or external shapes', async () => {
  const body = JSON.stringify({ type: 'excalidraw', version: 2, elements: [
    shape, { ...shape, id: 'bad', width: Infinity }, { ...shape, id: 'iframe', type: 'iframe' },
  ], appState: { viewBackgroundColor: 'url(https://example.invalid)' } });
  expect(boardPreview(body)).toEqual({ background: '#ffffff', elements: [shape] });
  expect(boardPreview('invalid')).toBeUndefined();
  await render(<BoardPreview body={body} />);
  expect(screen.getByLabelText('Board drawing')).toBeTruthy();
  expect(screen.getByText('Board preview. Open the dashboard to edit.')).toBeTruthy();
});

it('reports unreadable and empty boards honestly', async () => {
  const page = await render(<BoardPreview body="bad" />);
  expect(screen.getByText('This board could not be read.')).toBeTruthy();
  await page.rerender(<BoardPreview body='{"type":"excalidraw","version":2,"elements":[]}' />);
  expect(screen.getByText('This board is empty.')).toBeTruthy();
});
