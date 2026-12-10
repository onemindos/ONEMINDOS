// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react-native';
import { AppRoot } from '../../App';
import { mockDeps } from '../test/mockHub';

jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
jest.mock('expo-sharing', () => ({ getSharedPayloads: () => [], getResolvedSharedPayloadsAsync: async () => [], clearSharedPayloads: jest.fn() }));

it('reopens the same request from Home after visiting Decided', async () => {
  await render(<AppRoot deps={mockDeps('owner-demo')} />);
  await fireEvent.press(await screen.findByRole('button', { name: 'Review and decide' }));
  expect(await screen.findByTestId('deny-act-0001')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('segment-Decided'));
  expect(await screen.findByTestId('decided-act-0000')).toBeTruthy();

  await fireEvent.press(screen.getByRole('button', { name: /^(Home|Spaces)(,|$)/ }));
  await fireEvent.press(await screen.findByRole('button', { name: 'Review and decide' }));
  expect(await screen.findByTestId('deny-act-0001')).toBeTruthy();
  expect(screen.queryByTestId('decided-act-0000')).toBeNull();
});
