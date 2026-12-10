// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import { AppState, Text } from 'react-native';
import type { GeoSite } from '../api/types';
import { currentPosition, requestLocationPermission } from '../device/location';
import { useSignedIn } from '../session';
import { ArrivalCard } from './ArrivalCard';
import { savePlaces, loadPlaces } from './store';
import { tagText } from './arrival';

const mockNavigate = jest.fn();
jest.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: mockNavigate }) }));
jest.mock('../session', () => ({ useSignedIn: jest.fn() }));
let mockActions: unknown[] | undefined;
jest.mock('../data', () => ({ useHubData: () => ({ actions: mockActions }) }));
jest.mock('../device/location', () => ({ currentPosition: jest.fn(), requestLocationPermission: jest.fn() }));
let mockScan: ((text: string) => void) | undefined;
jest.mock('./PlaceTagScanner', () => ({
  PlaceTagScanner: ({ onCode }: { onCode: (t: string) => void }) => { mockScan = onCode; return null; },
}));

const anchor = (lat: number, lon: number) => ({ x: 0, y: 0, lat, lon });
const barn = { id: 'barn', name: 'Barn', anchors: [anchor(40, -75), anchor(40.0005, -75), anchor(40, -74.9994)], floors: [], areas: [], address: null } as unknown as GeoSite;
const house = { ...barn, id: 'house', name: 'House' } as GeoSite;
const slot = (tab: string) => ({ tabs: [tab], active_tab: 0 });
const spaces = { version: 1, active_space_id: 'main', spaces: [
  { id: 'main', name: 'Main', place_id: null, kind: 'panels', layout: 'one', slots: [slot('files')] },
  { id: 'barn-space', name: 'Barn', place_id: 'barn', kind: 'panels', layout: 'grid', slots: ['health', 'approvals', 'backups', 'files'].map(slot) },
] };

function signIn(sites: GeoSite[] | undefined, hubUrl = 'http://192.168.1.5:8080') {
  jest.mocked(useSignedIn).mockReturnValue({
    api: { sites: sites && (async () => sites) },
    connection: { hubUrl },
  } as unknown as ReturnType<typeof useSignedIn>);
}
const view = () => <ArrivalCard spaces={spaces.spaces as never} panelContent={(id) => <Text>{`content:${id}`}</Text>} panelLabel={(id) => `label:${id}`} />;

beforeEach(async () => {
  AppState.currentState = 'active';
  mockNavigate.mockReset();
  mockActions = [];
  await savePlaces({ watch: [] });
});

it('shows the place card on the home network with the first three panels of that place Space', async () => {
  signIn([barn]);
  await render(view());
  expect(await screen.findByText('You are at Barn')).toBeTruthy();
  expect(screen.getByText('You are on your home network, at Barn.')).toBeTruthy();
  expect(screen.getByText('content:health')).toBeTruthy();
  expect(screen.getByText('content:backups')).toBeTruthy();
  expect(screen.queryByText('content:files')).toBeNull(); // only three
  expect(screen.getByText('Nothing is waiting for you here.')).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: 'Open Barn Space' }));
  expect(mockNavigate).toHaveBeenCalledWith('Tabs', { screen: 'Spaces', params: { space: 'barn-space' } }, { pop: true });
});

it('draws nothing for a box with no places, and no card away from the network', async () => {
  signIn([]);
  await render(view());
  await waitFor(() => expect(useSignedIn).toHaveBeenCalled());
  expect(screen.queryByTestId('places')).toBeNull();
  signIn([barn, house]); // two places: the network alone cannot say which
  await render(view());
  expect(await screen.findByText('Your places')).toBeTruthy();
  expect(screen.queryByTestId('arrival-card')).toBeNull();
});

it('lists what needs the person at this place only, and Review opens Needs you', async () => {
  signIn([barn]);
  mockActions = [
    { id: 'a1', state: 'awaiting_approval', type: 'app.remove', params: { app_id: 'ntfy', place_id: 'barn' } },
    { id: 'a2', state: 'awaiting_approval', type: 'app.remove', params: { app_id: 'other', place_id: 'house' } },
    { id: 'a3', state: 'awaiting_approval', type: 'app.remove', params: { app_id: 'none' } },
  ];
  await render(view());
  await screen.findByText('You are at Barn');
  expect(screen.getByText('Remove ntfy')).toBeTruthy();
  expect(screen.queryByText('Remove other')).toBeNull();
  await fireEvent.press(screen.getByRole('button', { name: 'Review Remove ntfy' }));
  expect(mockNavigate).toHaveBeenCalledWith('Tabs', { screen: 'Approvals', params: expect.objectContaining({ id: 'a1' }) }, { pop: true });
  expect(screen.queryByRole('button', { name: /approve/i })).toBeNull(); // the card never approves
});

it('arrives by scanning a place tag, says no to foreign tags, and leaves when asked', async () => {
  signIn([barn, house], 'https://box.example.com');
  await render(view());
  await fireEvent.press(await screen.findByRole('button', { name: 'Scan a place tag' }));
  await act(async () => mockScan!('https://example.com/not-ours'));
  expect(screen.getByText('That is not a OneMind place tag.')).toBeTruthy();
  await fireEvent.press(screen.getByRole('button', { name: 'Scan a place tag' }));
  await act(async () => mockScan!(tagText('barn')));
  expect(await screen.findByText('You are at Barn')).toBeTruthy();
  expect((await loadPlaces()).tag?.siteId).toBe('barn');
  await fireEvent.press(screen.getByRole('button', { name: 'I have left' }));
  expect(screen.queryByTestId('arrival-card')).toBeNull();
  expect((await loadPlaces()).tag).toBeUndefined();
});

it('says so when a tag is for a place the box does not have', async () => {
  signIn([barn], 'https://box.example.com');
  await render(view());
  await fireEvent.press(await screen.findByRole('button', { name: 'Scan a place tag' }));
  await act(async () => mockScan!(tagText('ghost')));
  expect(screen.getByText('This tag is for a place your box does not have.')).toBeTruthy();
});

it('notices a place by location only after the person allows it, and keeps the position on the phone', async () => {
  signIn([barn, house], 'https://box.example.com');
  jest.mocked(requestLocationPermission).mockResolvedValue('Allowed');
  jest.mocked(currentPosition).mockResolvedValue({ latitude: 40.00025, longitude: -74.9997, accuracyMeters: 8, timestamp: 1 });
  await render(view());
  expect(currentPosition).not.toHaveBeenCalled(); // off until the person opts in
  await fireEvent.press(await screen.findByRole('button', { name: 'Notice when I am near Barn' }));
  expect(await screen.findByText('You are at Barn')).toBeTruthy();
  expect(screen.getByText(/your phone checked, nothing was sent/)).toBeTruthy();
  expect((await loadPlaces()).watch).toEqual(['barn']);
});

it('tells the person when location is off and does not watch', async () => {
  signIn([barn, house], 'https://box.example.com');
  jest.mocked(requestLocationPermission).mockResolvedValue('Denied');
  await render(view());
  await fireEvent.press(await screen.findByRole('button', { name: 'Notice when I am near House' }));
  expect(await screen.findByText(/Location is off for OneMind/)).toBeTruthy();
  expect((await loadPlaces()).watch).toEqual([]);
});

it('keeps one line about what still waits at a place after leaving', async () => {
  signIn([barn], 'https://box.example.com');
  await savePlaces({ watch: [], tag: { siteId: 'barn', at: Date.now() } });
  mockActions = [{ id: 'a1', state: 'awaiting_approval', type: 'app.remove', params: { app_id: 'ntfy', place_id: 'barn' } }];
  await render(view());
  await screen.findByText('You are at Barn');
  await fireEvent.press(screen.getByRole('button', { name: 'I have left' }));
  expect(screen.getByText('Still waiting at Barn: 1 decision')).toBeTruthy();
});
