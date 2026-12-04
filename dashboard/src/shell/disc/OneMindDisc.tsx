// SPDX-License-Identifier: Apache-2.0
import { DISC_READER, DISC_WORD, type DiscState } from './disc';
import './disc.css';

/**
 * The ring around the OneMind logo. One state, one shape (notch, gap, dot, dotted ring, arc), so colour is never the
 * only signal; the state is also spoken. No number, ever. `children` is the logo inside the ring.
 */
export function OneMindDisc({ state, size = 44, showWord = false, children }: { state: DiscState; size?: number; showWord?: boolean; children?: React.ReactNode }) {
  return (
    <span className="om-disc" data-state={state} style={{ width: size, height: size }} role="img" aria-label={DISC_READER[state]}>
      <svg viewBox="0 0 44 44" aria-hidden="true">
        <circle className="ring" cx="22" cy="22" r="19" pathLength="360" />
        <circle className="part dots" cx="22" cy="22" r="19" pathLength="360" />
        <circle className="part arc" cx="22" cy="22" r="19" pathLength="360" />
        <circle className="part gap" cx="22" cy="22" r="19" pathLength="360" />
        <circle className="part dot" cx="22" cy="9" r="2.6" />
        <rect className="part notch" x="18.5" y="5" width="7" height="7" />
      </svg>
      <span className="om-disc-inner">{children}</span>
      {showWord && <span className="om-disc-word">{DISC_WORD[state]}</span>}
    </span>
  );
}
