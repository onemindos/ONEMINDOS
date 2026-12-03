// SPDX-License-Identifier: Apache-2.0
import { H1, Screen } from '../ui/bits';
import { MarketApps } from './AppsScreen';

/** The Market catalog on its own screen: what is installed and what can be installed. The launcher shows what you already have. */
export function MarketScreen() {
  return (
    <Screen testID="market">
      <H1>Market</H1>
      <MarketApps />
    </Screen>
  );
}
