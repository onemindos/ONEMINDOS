// SPDX-License-Identifier: MIT
// Adapted from @cult-ui/direction-aware-tabs (see LICENSE). Keep the active
// segment and directional transition, but let the parent drive the scene.
import type { ReactNode } from 'react';
import { motion, useReducedMotion } from 'motion/react';
import { useState } from 'react';

type Props = {
  tabs: { label: string; content: ReactNode }[];
  activeTab: number;
  onChange: (id: number) => void;
};

export function DirectionAwareTabs({ tabs, activeTab, onChange }: Props) {
  const [direction, setDirection] = useState(0);
  const calm = useReducedMotion();
  return (
    <div className="scale-switch">
      <div className="flex gap-1 p-1 rounded-full bg-(--raise)" role="group" aria-label="Choose a scale">
        {tabs.map(({ label }, id) => (
          <button key={label} type="button" aria-pressed={activeTab === id}
            className="relative flex-1 cursor-pointer rounded-full py-3"
            onClick={() => {
              setDirection(id > activeTab ? 1 : -1);
              onChange(id);
            }}>
            {activeTab === id && (
              <motion.span layoutId="scale-bubble" className="absolute inset-0 rounded-full bg-(--text)"
                transition={calm ? { duration: 0 } : { duration: 0.22, ease: 'easeOut' }} />
            )}
            <span className="relative">{label}</span>
          </button>
        ))}
      </div>
      <div aria-live="polite" aria-atomic="true">
        <motion.div key={activeTab} initial={calm || !direction ? false : { x: 20 * direction, opacity: 0 }}
          animate={{ x: 0, opacity: 1 }} transition={{ duration: calm ? 0 : 0.22, ease: 'easeOut' }}>
          {tabs[activeTab].content}
        </motion.div>
      </div>
    </div>
  );
}
