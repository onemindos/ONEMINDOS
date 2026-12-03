// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { BuiltinRecord, OneMindApi } from '../../api/client';
import { ApiError } from '../../api/types';
import { useSignedIn } from '../../session';
import { parseTags, RecordDetail, RecordEditor, RecordList, saveProblem } from './RecordsApp';

const mockNav = { push: jest.fn(), replace: jest.fn(), goBack: jest.fn() };
jest.mock('@react-navigation/native', () => ({
  useNavigation: () => mockNav,
  useFocusEffect: (cb: () => void | (() => void)) => jest.requireActual('react').useEffect(cb, [cb]),
}));
jest.mock('../../session', () => ({ useSignedIn: jest.fn() }));
jest.mock('../../data', () => ({ useHubData: () => ({ builtinApps: [] }) }));

const rec = (over: Partial<BuiltinRecord> = {}): BuiltinRecord => ({
  id: 'r1', kind: 'note', title: 'Field notes', body: 'Body text', tags: ['field'], author: 'me', shared_roles: [], version: 4,
  deleted: false, created_at: 't', updated_at: 't', place_id: null, node_id: null, ...over,
}) as BuiltinRecord;
const signedIn = (api: Partial<OneMindApi>) => jest.mocked(useSignedIn).mockReturnValue({ api } as unknown as ReturnType<typeof useSignedIn>);

beforeEach(() => jest.clearAllMocks());

describe('list, search and empty state', () => {
  it('says what is missing and how to add the first one, with no sample records', async () => {
    signedIn({ builtinRecords: jest.fn(async () => ({ records: [] })) });
    await render(<RecordList appId="notes" name="Notes" kinds={['note']} />);
    expect(await screen.findByText('No notes yet')).toBeTruthy();
    expect(screen.getByText(/Use New to add the first one/)).toBeTruthy();
    await fireEvent.press(screen.getByText('New'));
    expect(mockNav.push).toHaveBeenCalledWith('BuiltinApp', { id: 'notes', recordId: 'new' });
  });

  it('asks the box to search, and says so when nothing matches', async () => {
    const builtinRecords = jest.fn(async (_a: string, _c?: string, q?: string) => ({ records: q ? [] : [rec()] }));
    signedIn({ builtinRecords });
    await render(<RecordList appId="notes" name="Notes" kinds={['note']} />);
    expect(await screen.findByText('Field notes')).toBeTruthy();
    expect(builtinRecords).toHaveBeenLastCalledWith('notes', undefined); // no search argument for a plain list
    await fireEvent.changeText(screen.getByLabelText('Search notes'), 'zebra');
    expect(await screen.findByText('No notes match "zebra"')).toBeTruthy();
    expect(builtinRecords).toHaveBeenLastCalledWith('notes', undefined, 'zebra');
  });

  it('opens a record from its row', async () => {
    signedIn({ builtinRecords: jest.fn(async () => ({ records: [rec()] })) });
    await render(<RecordList appId="notes" name="Notes" kinds={[]} />);
    await fireEvent.press(await screen.findByRole('button', { name: 'Field notes' }));
    expect(mockNav.push).toHaveBeenCalledWith('BuiltinApp', { id: 'notes', recordId: 'r1' });
    expect(screen.queryByText('New')).toBeNull();
  });
});

describe('edit', () => {
  it('saves an edit with the version it started from and shows the saved record', async () => {
    const updateBuiltinRecord = jest.fn(async (_a: string, _i: string, b: { title: string }) => rec({ title: b.title, version: 5 }));
    signedIn({ builtinRecord: jest.fn(async () => rec()), updateBuiltinRecord, deleteBuiltinRecord: jest.fn() });
    await render(<RecordDetail appId="notes" recordId="r1" kinds={['note']} />);
    await fireEvent.press(await screen.findByText('Edit'));
    await fireEvent.changeText(screen.getByLabelText('Title'), '  Renamed  ');
    await fireEvent.changeText(screen.getByLabelText('Tags'), 'a, b , a');
    await fireEvent.press(screen.getByText('Save'));
    await waitFor(() => expect(updateBuiltinRecord).toHaveBeenCalledWith('notes', 'r1', { kind: 'note', title: 'Renamed', body: 'Body text', tags: ['a', 'b'], version: 4 }));
    expect(await screen.findByText('Renamed')).toBeTruthy();
  });

  it('does not overwrite a record that changed on the box: it says what to do and keeps the text', async () => {
    const updateBuiltinRecord = jest.fn(async () => { throw new ApiError(409, 'stale_precondition', 'record changed'); });
    signedIn({ builtinRecord: jest.fn(async () => rec()), updateBuiltinRecord });
    await render(<RecordDetail appId="notes" recordId="r1" kinds={['note']} />);
    await fireEvent.press(await screen.findByText('Edit'));
    await fireEvent.changeText(screen.getByLabelText('Text'), 'my words');
    await fireEvent.press(screen.getByText('Save'));
    expect(await screen.findByText(/changed on the box after you opened it/)).toBeTruthy();
    expect(screen.getByDisplayValue('my words')).toBeTruthy();
  });

  it('makes one new record per form even when Save is pressed twice, then opens it', async () => {
    const createBuiltinRecord = jest.fn(async () => rec({ id: 'new1' }));
    signedIn({ createBuiltinRecord });
    await render(<RecordEditor appId="notes" kinds={['note']} />);
    expect(screen.getByRole('button', { name: 'Save' }).props.accessibilityState.disabled).toBe(true); // needs a title
    await fireEvent.changeText(screen.getByLabelText('Title'), 'Hello');
    await fireEvent.press(screen.getByText('Save'));
    await waitFor(() => expect(mockNav.replace).toHaveBeenCalledWith('BuiltinApp', { id: 'notes', recordId: 'new1' }));
    const [, body, key] = createBuiltinRecord.mock.calls[0] as unknown as [string, object, string];
    expect(body).toEqual({ kind: 'note', title: 'Hello', body: '', tags: [] });
    expect(key).toMatch(/^[0-9a-f-]{36}$/);
  });
});

describe('delete', () => {
  it('asks first, then deletes at the version it read and goes back', async () => {
    const deleteBuiltinRecord = jest.fn(async () => undefined);
    signedIn({ builtinRecord: jest.fn(async () => rec()), deleteBuiltinRecord });
    await render(<RecordDetail appId="notes" recordId="r1" kinds={['note']} />);
    await fireEvent.press(await screen.findByText('Delete'));
    expect(deleteBuiltinRecord).not.toHaveBeenCalled();
    await fireEvent.press(screen.getAllByText('Delete').at(-1)!);
    await waitFor(() => expect(deleteBuiltinRecord).toHaveBeenCalledWith('notes', 'r1', 4));
    expect(mockNav.goBack).toHaveBeenCalled();
  });

  it('keeps the record when the person says keep it', async () => {
    const deleteBuiltinRecord = jest.fn();
    signedIn({ builtinRecord: jest.fn(async () => rec()), deleteBuiltinRecord });
    await render(<RecordDetail appId="notes" recordId="r1" kinds={['note']} />);
    await fireEvent.press(await screen.findByText('Delete'));
    await fireEvent.press(screen.getByText('Keep it'));
    expect(deleteBuiltinRecord).not.toHaveBeenCalled();
    expect(screen.queryByText('Delete this record from your box?')).toBeNull();
  });
});

describe('helpers', () => {
  it('parses tags the way the box takes them', () => {
    expect(parseTags(' a,b ,, a ,')).toEqual(['a', 'b']);
    expect(parseTags('x'.repeat(80))[0]).toHaveLength(64);
    expect(parseTags(Array.from({ length: 30 }, (_, i) => `t${i}`).join(','))).toHaveLength(20);
  });
  it('explains failures in plain words', () => {
    expect(saveProblem(new ApiError(403, 'permission_denied', 'x'))).toBe('Your role cannot change this record.');
    expect(saveProblem(new ApiError(0, 'network', 'x'))).toMatch(/Nothing was saved/);
    expect(saveProblem(new Error('boom'))).toBe('Could not save this record.');
  });
});
