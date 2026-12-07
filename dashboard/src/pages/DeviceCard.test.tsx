// SPDX-License-Identifier: Apache-2.0
// One name for the box: the owner's name is the title, the network name is shown as its address (lab review N1).
import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { DeviceCard } from './DeviceCard';
import { aboutText, networkAddress } from '../lib/aboutText';

const node = { node_id: 'n1', hostname: 'onemind-kkt6er', board: 'x86_64-efi', status: 'online', uptime_s: 3600, mem_total_mb: 8192, disk_total_gb: 100, disk_free_gb: 50 };

it('titles the card with the owner\'s name and shows the network name as the address', () => {
  render(<DeviceCard name="omos-hub" version="0.1.1" node={node as never} onLogOut={vi.fn()} />);
  expect(screen.getByRole('heading', { name: 'omos-hub' })).toBeInTheDocument();
  expect(screen.getByText('Address')).toBeInTheDocument();
  expect(screen.getByText('onemind-kkt6er.local')).toBeInTheDocument();
});

it('leaves the address out when the box reports no host name', () => {
  render(<DeviceCard name="omos-hub" node={{ ...node, hostname: undefined } as never} onLogOut={vi.fn()} />);
  expect(screen.queryByText('Address')).toBeNull();
});

it('does not double the .local suffix, and the copied support text says Address, not Hostname', () => {
  expect(networkAddress('box.local')).toBe('box.local');
  expect(networkAddress('box')).toBe('box.local');
  expect(networkAddress(null)).toBeUndefined();
  const text = aboutText({ hub_node_id: 'n1', node_count: 1, nodes: [node as never] } as never, false);
  expect(text).toContain('Address: onemind-kkt6er.local');
  expect(text).not.toContain('Hostname');
});
