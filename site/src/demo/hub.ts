// SPDX-License-Identifier: Apache-2.0
import { change, requests, sample, screens, type Item, type Screen, type Status } from './model';

const find = <T extends HTMLElement = HTMLElement>(selector: string) => document.querySelector<T>(selector)!;
const all = (selector: string) => document.querySelectorAll<HTMLElement>(selector);
const heading = find('main h1');
const review = find<HTMLButtonElement>('#review');
const eventTemplate = find<HTMLTemplateElement>('#event');
let session = sample();
let current: Screen = 'overview';

function feedback(text: string) {
  find('#notice').textContent = text;
}

function renderHistory() {
  for (const list of all('[data-history]')) {
    list.replaceChildren();
    for (const entry of session.history.slice(0, Number(list.dataset.history) || undefined)) {
      const row = eventTemplate.content.cloneNode(true) as DocumentFragment;
      const hour = Math.floor(entry.minute / 60) % 24;
      const minutes = String(entry.minute % 60).padStart(2, '0');
      const time = row.querySelector('time')!;
      time.dateTime = String(hour).padStart(2, '0') + ':' + minutes;
      time.textContent = (hour % 12 || 12) + ':' + minutes + (hour < 12 ? ' AM' : ' PM');
      row.querySelector('button')!.dataset.go = entry.screen;
      row.querySelector<HTMLElement>('[data-icon="' + entry.icon + '"]')!.hidden = false;
      row.querySelector('.event-text')!.textContent = entry.text;
      list.append(row);
    }
  }
}

function render() {
  const { status } = session;
  const pending = (Object.keys(status) as Item[]).filter(item => status[item] === 'pending');
  for (const count of all('[data-count]')) count.textContent = String(pending.length);
  find('nav [data-count]').classList.toggle('sr-only', pending.length === 0);
  find('#app-count').textContent = status.ntfy === 'approved' ? '6' : '5';
  for (const element of all('[data-when]')) {
    element.hidden = !element.dataset.when!.split(' ').some(condition => {
      const [item, state] = condition.split(':');
      return status[item as Item] === state;
    });
  }
  for (const card of all('[data-item]')) {
    const state = status[card.dataset.item as Item];
    card.hidden = state === 'available';
    card.classList.toggle('settled', state !== 'pending');
  }
  const first = find<HTMLElement>('#approvals [data-item]:not([hidden],.settled)')?.dataset.item as Item | undefined;
  find('.attention').classList.toggle('settled', !first);
  find('#priority h3').textContent = first ? requests[first].title + '?' : 'You’re all caught up';
  find('#priority p').textContent = first === 'note' ? 'Legacy noticed a rise in Bay 2 humidity.'
    : first === 'ntfy' ? 'You requested a notification app for your home hub.'
    : status.ntfy === 'available' ? 'Try adding a notification app for greenhouse alerts.' : 'Your decisions are in Activity.';
  delete review.dataset.open;
  delete review.dataset.go;
  if (first) {
    review.dataset.open = first;
    review.setAttribute('aria-haspopup', 'dialog');
    review.querySelector('span')!.textContent = 'Review request';
  } else {
    review.removeAttribute('aria-haspopup');
    review.dataset.go = status.ntfy === 'available' ? 'market' : 'activity';
    review.querySelector('span')!.textContent = status.ntfy === 'available' ? 'Explore Market' : 'View decisions';
  }
  renderHistory();
}

function go(screen: Screen, focus = true) {
  current = screen;
  for (const panel of all('main section')) panel.hidden = panel.id !== screen;
  heading.textContent = screens[screen];
  find('#back').hidden = screen === 'overview';
  find('.ask').hidden = screen !== 'overview';
  find('.counter').hidden = screen !== 'approvals';
  const active = screen === 'greenhouse' ? 'overview' : screen === 'ntfy' ? 'apps' : screen;
  for (const button of all('nav button')) {
    if (button.dataset.go === active) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
  find('main').scrollTop = 0;
  if (focus) heading.focus({ preventScroll: true });
}

function ask(id?: string) {
  for (const question of all('#legacy [data-ask]')) {
    const selected = question.dataset.ask === id;
    question.setAttribute('aria-pressed', String(selected));
    find('#' + question.dataset.ask).hidden = !selected;
  }
  if (id) find('#' + id).scrollIntoView({ block: 'nearest' });
}

function update(item: Item, next: Exclude<Status, 'available'>) {
  const event = change(session, item, next);
  if (!event) return;
  // Keep the request just made or decided in view, including on a short phone.
  find('#approvals').prepend(find('[data-item="' + item + '"]'));
  render();
  go('approvals');
  const count = find('[data-count]').textContent;
  feedback(`${event.text} · ${count} pending`);
}

document.addEventListener('click', event => {
  const button = (event.target as Element).closest('button');
  if (!button) return;
  const action = button.dataset;
  const dialog = button.closest('dialog');
  if (dialog) dialog.close();
  if (action.open) {
    // Native modal semantics keep keyboard focus inside until Close or Escape.
    button.focus({ preventScroll: true });
    const id = action.open === 'trust' ? 'trust' : 'review-' + action.open;
    find<HTMLDialogElement>('#' + id).showModal();
  } else if (action.request) {
    update(action.request as Item, 'pending');
  } else if (action.decide) {
    update(action.decide as Item, action.outcome as 'approved' | 'declined');
  } else if (action.ask) {
    if (current !== 'legacy') go('legacy');
    ask(action.ask);
  } else if (action.go) {
    go(action.go as Screen);
  } else if (button.id === 'back') {
    go('overview');
  } else if (button.id === 'reset') {
    session = sample();
    ask();
    render();
    go('overview');
    feedback('Demo reset · 1 pending');
  }
});

render();
go('overview', false);
find('#fallback').hidden = true;
for (const part of all('#reset, main, nav')) part.hidden = false;
