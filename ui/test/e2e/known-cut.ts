// SPDX-License-Identifier: Apache-2.0
// What does not fit its window yet: the page, the width of the window, and what is cut (pages-fit.spec.ts).
//
// Like known-a11y.ts this list is a ratchet, not a waiver:
//   * anything cut that is not listed here fails the test;
//   * a listed line that is no longer cut fails too, so it is deleted in the pull request that repairs it.
// Never on this list: Settings, Approvals, Market, Files, Plugins, Backups, Network, People, Home, Overview, Appearance.
export interface KnownCut {
  page: string;
  width: number;
  /** The start of the finding, as the test prints it. */
  what: string;
}

export const KNOWN_CUT: KnownCut[] = [];
