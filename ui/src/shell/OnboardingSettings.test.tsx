// SPDX-License-Identifier: Apache-2.0
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { Onboarding } from './Onboarding';
import { emptyDraft } from './firstRun';

const BACKUPS = 'backups' as const;

it('awaits real settings persistence before summary, preserves failures for retry, and never claims protection', async () => {
  const user = userEvent.setup();
  let resolve!: () => void;
  const save = vi.fn().mockRejectedValueOnce(new Error('Hub unavailable')).mockImplementationOnce(() => new Promise<void>((r) => { resolve = r; }));
  const finish = vi.fn();
  render(<Onboarding apps={[]} initialStep={BACKUPS} initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', ownerName: 'Owner', passkey: 'registered', backup: { destination: 'later', kitSaved: false } }} onSaveSettings={save} onFinish={finish} />);
  expect(screen.queryByRole('button', { name: /Download emergency kit/ })).toBeNull();
  await user.click(screen.getByRole('button', { name: /Finish setup/ }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Hub unavailable');
  expect(screen.queryByRole('heading', { level: 2, name: 'Your place is ready' })).toBeNull();
  await user.click(screen.getByRole('button', { name: /Finish setup/ }));
  expect(screen.getByRole('button', { name: /Saving/ })).toBeDisabled();
  expect(finish).not.toHaveBeenCalled();
  await act(async () => resolve());
  expect(screen.getByRole('heading', { level: 2, name: 'Your place is ready' })).toBeInTheDocument();
  expect(screen.getByText(/does not enable backups/)).toBeInTheDocument();
  expect(screen.queryByText(/emergency kit saved/)).toBeNull();
  await user.click(screen.getByRole('button', { name: /Go to Home/ }));
  expect(finish).toHaveBeenCalledTimes(1);
});

it('offers only actual matching destinations and clears the binding when the choice changes', async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockResolvedValue(undefined);
  render(<Onboarding apps={[]} initialStep={BACKUPS} initial={{ ...emptyDraft('UTC'), boxName: 'home-hub' }} backupDestinations={[{ id: 'dst_0123456789abcdef', kind: 'usb', label: 'Existing disk' }, { id: 'dst_fedcba9876543210', kind: 's3', label: 'Bucket' }]} onSaveSettings={save} onFinish={() => {}} />);
  await user.selectOptions(screen.getByLabelText('Existing backup destination'), 'dst_0123456789abcdef');
  expect(screen.queryByRole('option', { name: 'Bucket' })).toBeNull();
  await user.click(screen.getByRole('radio', { name: /Decide later/ }));
  await user.click(screen.getByRole('button', { name: /Finish setup/ }));
  expect(save).toHaveBeenCalledWith(expect.objectContaining({ backup: { destination: 'later', destinationId: undefined, kitSaved: false } }));
});

it('requires an existing destination or an explicit decision to configure backups later', async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockResolvedValue(undefined);
  render(<Onboarding apps={[]} initialStep={BACKUPS} initial={{ ...emptyDraft('UTC'), boxName: 'home-hub' }}
    onSaveSettings={save} onFinish={vi.fn()} />);

  await user.click(screen.getByRole('button', { name: 'Finish setup' }));
  expect(screen.getByRole('alert')).toHaveTextContent('Choose an existing backup destination or select Decide later.');
  expect(save).not.toHaveBeenCalled();
  expect(screen.getByRole('combobox', { name: 'Existing backup destination' })).toHaveAccessibleDescription(/Choose Decide later/);

  await user.click(screen.getByRole('radio', { name: /Decide later/ }));
  await user.click(screen.getByRole('button', { name: 'Finish setup' }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    backup: { destination: 'later', destinationId: undefined, kitSaved: false },
  }));
  expect(await screen.findByRole('heading', { name: 'Your place is ready' })).toBeVisible();
});

it('rejects a stale destination and accepts a matching current one', async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockResolvedValue(undefined);
  const id = 'dst_fedcba9876543210';
  render(<Onboarding apps={[]} initialStep={BACKUPS}
    initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', backup: { destination: 'usb', destinationId: 'dst_0123456789abcdef', kitSaved: false } }}
    backupDestinations={[{ id, label: 'Existing disk', kind: 'usb' }]} onSaveSettings={save} onFinish={vi.fn()} />);

  await user.click(screen.getByRole('button', { name: 'Finish setup' }));
  expect(screen.getByRole('alert')).toHaveTextContent('Choose an existing backup destination or select Decide later.');
  expect(save).not.toHaveBeenCalled();
  await user.selectOptions(screen.getByRole('combobox', { name: 'Existing backup destination' }), id);
  await user.click(screen.getByRole('button', { name: 'Finish setup' }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    backup: { destination: 'usb', destinationId: id, kitSaved: false },
  }));
});

it('places the backup recovery action inside the full-screen backup step', async () => {
  const recover = vi.fn();
  render(<Onboarding apps={[]} initialStep={BACKUPS}
    backupRecoveryAction={<button type="button" onClick={recover}>Open recovery</button>}
    onSaveSettings={async () => {}} onFinish={() => {}} />);
  await userEvent.setup().click(screen.getByRole('button', { name: 'Open recovery' }));
  expect(recover).toHaveBeenCalledOnce();
});

it('submits the issued kit and wizard settings through separate forms', async () => {
  const user = userEvent.setup();
  const confirm = vi.fn().mockResolvedValue(undefined);
  const save = vi.fn().mockResolvedValue(undefined);
  const kit = { state: 'issued' as const, positions: [2, 4], issue: vi.fn(), confirm };
  const { container } = render(<Onboarding apps={[]} initialStep={BACKUPS}
    initial={{ ...emptyDraft('UTC'), boxName: 'home-hub' }} kit={kit} onSaveSettings={save} onFinish={vi.fn()} />);

  // A browser parsing the markup must retain both submit buttons' own forms.
  const parsed = new DOMParser().parseFromString(container.innerHTML, 'text/html');
  const [confirmButton, finishButton] = [...parsed.querySelectorAll<HTMLButtonElement>('button[type="submit"]')];
  expect(confirmButton?.form).toBeInstanceOf(HTMLFormElement);
  expect(finishButton?.form).toBeInstanceOf(HTMLFormElement);
  expect(confirmButton?.form).not.toBe(finishButton?.form);

  await user.type(screen.getByRole('textbox', { name: 'Group 2' }), 'ABCD');
  await user.type(screen.getByRole('textbox', { name: 'Group 4' }), 'EFGH{Enter}');
  expect(confirm).toHaveBeenCalledExactlyOnceWith({ 2: 'ABCD', 4: 'EFGH' });
  expect(save).not.toHaveBeenCalled();
  await user.click(screen.getByRole('radio', { name: /Decide later/ }));
  await user.click(screen.getByRole('button', { name: 'Finish setup' }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    backup: { destination: 'later', destinationId: undefined, kitSaved: false },
  }));
  expect(await screen.findByRole('heading', { name: 'Your place is ready' })).toBeVisible();
});

it('a wizard opened with an issued, unconfirmed kit can still skip it and finish, or re-issue', async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockResolvedValue(undefined);
  const finish = vi.fn();
  const issue = vi.fn().mockResolvedValue({ groups: ['ABCD', 'EFGH', 'JKLM'], check: 'QRST', text: 'KIT', positions: [1, 3] });
  const kit = { state: 'issued' as const, positions: [2, 4], issue, confirm: vi.fn() };
  render(<Onboarding apps={[]} initialStep={BACKUPS} initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', ownerName: 'Owner', passkey: 'registered', backup: { destination: 'later', kitSaved: false } }} kit={kit} onSaveSettings={save} onFinish={finish} />);
  await user.click(screen.getByRole('button', { name: /Finish setup/ }));
  expect(screen.getByRole('alert')).toHaveTextContent('Create and confirm your emergency kit first');
  await user.click(screen.getByRole('button', { name: /I lost my copy/ }));
  expect(await screen.findByLabelText('Owner recovery key')).toBeInTheDocument();
  expect(issue).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole('button', { name: 'Skip for now' }));
  await user.click(screen.getByRole('button', { name: /Finish setup/ }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Your place is ready' })).toBeInTheDocument();
  expect(screen.getByText(/skipped for now/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /Go to Home/ }));
  expect(finish).toHaveBeenCalledTimes(1);
});
it('continues from box name without creating another owner or requiring a passkey', async () => {
  render(<Onboarding apps={[]} ownerConfigured initial={{ boxName: 'home-hub', timeZone: 'UTC', ownerName: 'Dana' }} onSaveSettings={async () => {}} onFinish={() => {}} />);
  // Build the map: a welcome first, then the place; the owner step stays skipped.
  expect(screen.getByRole('heading', { name: 'Welcome to OneMind' })).toBeVisible();
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'Start' }));
  expect(await screen.findByRole('heading', { name: 'Name your place' })).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Draw my map' }));
  expect(await screen.findByRole('heading', { name: 'Where is your place?' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Become the owner' })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Skip' }));
  // Without a way to save a Space, the Spaces step is not shown; the look comes next.
  expect(await screen.findByRole('heading', { name: 'Make it yours' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Become the owner' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Make your first Space' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Create passkey' })).toBeNull();
});
