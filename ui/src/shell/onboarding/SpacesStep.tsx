// SPDX-License-Identifier: Apache-2.0
// "Make your first Space" (founder decision 2026-12-02: Spaces in the first run). Optional: pick a
// starter Space or kit, or skip. The place saved in the address step becomes the Space's place, so the
// Space and the map point at the same site. The host saves it (PUT /v1/me/spaces); this step only chooses.
import { useId } from 'react';
import { cx } from '../../lib/cx';
import { ShellIcon } from '../icons';

export interface SpaceKitChoice {
  id: string;
  name: string;
  description: string;
}

export interface SpacesStepProps {
  kits: SpaceKitChoice[];
  value?: string;
  /** The place's name when one has a position; undefined when the map has no place yet. */
  placeName?: string;
  /** The place is saved on the box as a site (only then can a Space name it). */
  placeSaved: boolean;
  /** What the box holds after the save. */
  saved?: { name: string; placed: boolean };
  onChange: (kitId: string | undefined) => void;
}

export function SpacesStep({ kits, value, placeName, placeSaved, saved, onChange }: SpacesStepProps) {
  const legend = useId();
  if (saved) {
    return (
      <div className="oms-note om-tone-ok" role="status">
        <ShellIcon name="check" size={16} />
        <span>
          Saved on this box: <strong>{saved.name}</strong> is your first Space{saved.placed ? <>, and its place is {placeName ? <strong>{placeName}</strong> : 'your place'} on the map</> : ''}. Switch Spaces with the name in the bar at the top.
        </span>
      </div>
    );
  }
  return (
    <>
      <fieldset className="oms-fieldset" aria-labelledby={legend}>
        <legend id={legend} className="oms-label">Starter Spaces</legend>
        <div className="oms-space-kits">
          {kits.map((k) => (
            <label key={k.id} className={cx('oms-space-kit', value === k.id && 'oms-on')}>
              <input type="radio" name="oms-space-kit" value={k.id} checked={value === k.id} onChange={() => onChange(k.id)} />
              <span className="oms-space-kit-name">{k.name}</span>
              <span className="oms-space-kit-body">{k.description}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <p className="om-hint">
        <ShellIcon name="globe" size={14} />{' '}
        {placeName && placeSaved
          ? <>Its place will be <strong>{placeName}</strong>, the place on your map.</>
          : placeName
            ? <>Your place is on the setup map only, so this Space starts without a place. Add one later from the Map.</>
            : <>Your map has no position yet, so this Space starts without a place. Add one later from the Map.</>}
      </p>
      {value && (
        <button type="button" className="oms-linkbtn" onClick={() => onChange(undefined)}>Clear the choice</button>
      )}
    </>
  );
}
