// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { Markdown } from './Markdown';

it('renders authored Markdown as headings, lists, emphasis, code and explicit links', () => {
  const source = [
    '# Plan',
    '',
    '- **Water** in the mornings.',
    '- Check the `valve`.',
    '',
    '[Reference](https://example.org/reference)',
  ].join('\n');
  render(<Markdown source={source} />);
  expect(screen.getByRole('heading', { name: 'Plan' })).toBeInTheDocument();
  expect(screen.getAllByRole('listitem')).toHaveLength(2);
  expect(screen.getByText('Water').tagName).toBe('STRONG');
  expect(screen.getByText('valve').tagName).toBe('CODE');
  expect(screen.getByRole('link', { name: 'Reference' })).toHaveAttribute('href', 'https://example.org/reference');
});

it('never renders raw HTML, automatic requests, or active URL schemes from a note', () => {
  const source = [
    '<iframe src="https://example.org/frame"></iframe>',
    '',
    '![Remote picture](https://example.org/image)',
    '',
    '[Unsafe](jAvA&#x73;cript:document.domain)',
    '[Data](data:text/html,hello)',
    '<script>document.domain</script>',
  ].join('\n');
  const { container } = render(<Markdown source={source} />);
  expect(container.querySelector('img,iframe,script')).toBeNull();
  expect(screen.getByText('Remote picture')).toBeInTheDocument();
  expect(screen.queryByRole('link')).not.toBeInTheDocument();
});
