// SPDX-License-Identifier: Apache-2.0
import { expect, it, vi } from 'vitest';
import { newSpacesDocument } from '../../test/spacesHub';
import { desktopFirst } from './desktopFirst';
import { selectSpace, type SpacesDocument } from './model';

function setup(stored: SpacesDocument, open?: string) {
  let etag = 1;
  const save = vi.fn(async (doc: SpacesDocument) => ({ spaces: doc, etag: `"${++etag}"` }));
  const api = desktopFirst({ get: async () => ({ spaces: stored, etag: '"1"' }), save }, () => open);
  return { api, save };
}
const ids = (doc: SpacesDocument) => doc.spaces.map(space => space.id);

it('puts Desktop first and opens it, and keeps a person where they were on a second read', async () => {
  const first = await setup(newSpacesDocument()).api.get();
  expect(ids(first.spaces)).toEqual(['desktop', 'overview', 'home']);
  expect(first.spaces.active_space_id).toBe('desktop');
  expect((await setup(newSpacesDocument(), 'home').api.get()).spaces.active_space_id).toBe('home');
  expect((await setup(newSpacesDocument(), 'gone').api.get()).spaces.active_space_id).toBe('desktop');
});

it('never tells the hub about Desktop, and sends nothing when only Desktop was opened', async () => {
  const { api, save } = setup(newSpacesDocument());
  const { spaces, etag } = await api.get();
  expect((await api.save(spaces, etag)).spaces).toBe(spaces);
  expect(save).not.toHaveBeenCalled();

  const home = await api.save(selectSpace(spaces, 'home'), etag);
  expect(save).toHaveBeenLastCalledWith(newSpacesDocument({ active_space_id: 'home' }), '"1"');
  expect(home.spaces.active_space_id).toBe('home');

  const back = await api.save({ ...selectSpace(home.spaces, 'desktop'), classic_desktop: true }, home.etag);
  expect(save).toHaveBeenLastCalledWith(newSpacesDocument({ active_space_id: 'home', classic_desktop: true }), '"2"');
  expect(back.spaces.active_space_id).toBe('desktop');
});

it('leaves a hub that has the Desktop itself alone', async () => {
  const own = newSpacesDocument();
  own.spaces.push({ ...own.spaces[1]!, id: 'desktop', name: 'Desktop' });
  const { api, save } = setup(own);
  expect((await api.get()).spaces).toBe(own);
  await api.save(own, '"1"');
  expect(save).toHaveBeenCalledWith(own, '"1"');
});
