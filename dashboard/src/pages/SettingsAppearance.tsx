// SPDX-License-Identifier: Apache-2.0
// Settings > Appearance: theme and layout are saved per person in this browser and change nothing on the box;
// the owner also gets the switch for the box's own screen (KioskCard).
import { AppearanceSettings, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { DisplayCard } from './DisplayCard';
import { KioskCard } from './KioskCard';
import { DockOrderSection, HomeTilesSection } from './SettingsAppearanceLayout';
import { LanguagePicker } from './LanguagePicker';
import { SoundCard } from './SoundCard';
import { href } from '../shell/routes';

export function SettingsAppearance() {
  return (
    <>
      <PageHeader title="Appearance" lede="Theme pack, highlight, wallpaper, dock and layout are saved for you only and change nothing on the box. The owner also chooses what the box's own screen shows." />
      <AppearanceSettings />
      <DockOrderSection />
      <HomeTilesSection />
      <LanguagePicker />
      <p><Link to={href.setting('lock-screen')}>Lock screen settings</Link></p>
      <KioskCard />
      <DisplayCard />
      <SoundCard />
    </>
  );
}
