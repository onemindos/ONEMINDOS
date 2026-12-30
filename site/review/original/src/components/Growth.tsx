// SPDX-License-Identifier: Apache-2.0
import { PRODUCT_NAME } from '../brand.mjs';
import { useState } from 'react';
import { DirectionAwareTabs } from './ui/direction-aware-tabs';
import { Village } from './Village';

const stages = [
  ['Home', 'Developer build', 'Start with a computer you own.',
    `${PRODUCT_NAME} runs your apps on a mini PC. You choose and approve where backups go.`,
    'Explore backups', 'docs/concepts/backups/'],
  ['Homestead', 'In development', 'Reach the greenhouse.',
    'Another computer can join the hub as a node. Imagine checking greenhouse readings from the house. The goal is to keep decisions close to the plants, even when the internet goes down.',
    'How machines connect', 'docs/concepts/fabric/'],
  ['Village', 'Long-term vision', 'Share a signal with a neighbor.',
    'Imagine growers sharing a summary of local conditions while the raw readings stay on each property. Each site would decide what to share. Connecting multiple sites is still a work in progress.',
    'See what works today', 'docs/'],
];

export default function Growth() {
  const [stage, select] = useState(0);
  const tabs = stages.map(([label, status, title, text, link, path]) => ({
    label,
    content: <div className="stack">
      <p className="eyebrow">{status}</p>
      <h3>{title}</h3>
      <p className="sub">{text}</p>
      <a href={import.meta.env.BASE_URL + path}>{link}</a>
    </div>,
  }));
  return (
    <div className="story-grid">
      <figure className="property">
        <Village scale={stage}/>
        <figcaption>{[
          'Family photos can stay on your drive.',
          'A second computer brings the greenhouse into your network.',
          'A shared summary could travel between sites. Raw readings stay local.',
        ][stage]}</figcaption>
      </figure>
      <DirectionAwareTabs tabs={tabs} activeTab={stage} onChange={select}/>
      <noscript>{tabs.slice(1).map(t => <div key={t.label}><h3>{t.label}</h3>{t.content}</div>)}</noscript>
    </div>
  );
}
