// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Markdown, NoteMarkdown } from './Markdown';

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

it('draws a checklist from the marks in the text and says which line was pressed', async () => {
  const source = ['Before', '', '- [ ] milk <b>now</b>', '- [x] **eggs**', '  - [ ] brown', '- tea', '', '```', '- [ ] code', '```', '', '[ ] no item'].join('\n');
  const onTick = vi.fn();
  const { rerender } = render(<NoteMarkdown source={source} onTick={onTick} />);
  const boxes = screen.getAllByRole('checkbox');
  expect(boxes.map((box) => (box as HTMLInputElement).checked)).toEqual([false, true, false]);
  await userEvent.setup().click(screen.getByRole('checkbox', { name: 'eggs' }));
  expect(onTick.mock.calls).toEqual([[4]]);
  expect(screen.getByRole('checkbox', { name: 'eggs' })).toBeChecked(); // The text decides, not the box.
  rerender(<NoteMarkdown source={source} />);
  expect(screen.getAllByRole('checkbox').every((box) => (box as HTMLInputElement).disabled)).toBe(true);
});

it('lets no text of a note make a box or an attribute of its own', () => {
  const { container } = render(<NoteMarkdown onTick={() => {}} source={'- [ ] a" onclick="x\n\n<li data-sourcepos="1:1-1:1">[ ] b\n\n`<li data-sourcepos="1:1-1:1">[ ] c`'} />);
  expect(screen.getAllByRole('checkbox')).toHaveLength(1);
  expect(container.querySelector('[onclick]')).toBeNull();
});
