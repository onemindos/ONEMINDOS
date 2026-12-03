// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { components, OneMind } from '@onemind/sdk';
import { sdkOf } from '../../api/client';
import { NearbyApp } from './NearbyApp';

jest.mock('@react-navigation/native', () => ({
  useFocusEffect: (effect: () => void) => jest.requireActual('react').useEffect(effect, [effect]),
}));
jest.mock('../../api/client', () => ({ ...jest.requireActual('../../api/client'), sdkOf: jest.fn() }));
jest.mock('../../session', () => ({ useSignedIn: () => ({ api: {}, principal: { id: 'recipient' } }) }));

it('claims the signed-in recipient’s file only after they tap Accept and save', async () => {
  const offer = {
    id: 'offer-a', name: 'Handbook.pdf', size: 99, peer: 'Neighbour', incoming: true,
    state: 'offered', expires_at: '2026-11-11T22:10:00Z', saved_path: null,
  } satisfies components['schemas']['NearbyOffer'];
  const view = { people: [{ id: 'recipient', name: 'Me', same_account: true }], offers: [offer], max_file_bytes: 67108864 };
  const call = jest.fn().mockResolvedValueOnce(view)
    .mockResolvedValueOnce({ ...view, offers: [{ ...offer, state: 'accepted', saved_path: '/Handbook.pdf' }] });
  jest.mocked(sdkOf).mockReturnValue({ call } as unknown as OneMind);
  await render(<NearbyApp />);
  expect(await screen.findByText('Handbook.pdf')).toBeOnTheScreen();
  expect(screen.getByRole('button', { name: 'Another sign-in on my account' })).toBeOnTheScreen();
  expect(call).toHaveBeenCalledTimes(1);
  await fireEvent.press(screen.getByRole('button', { name: 'Accept and save' }));
  expect(await screen.findByText('In Files Home at /Handbook.pdf')).toBeOnTheScreen();
  await waitFor(() => expect(call).toHaveBeenCalledWith({
    method: 'POST', path: '/v1/nearby-share', body: { action: 'accept', id: 'offer-a' },
    headers: { 'Idempotency-Key': expect.any(String) },
  }));
});
