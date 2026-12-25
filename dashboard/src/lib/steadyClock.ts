// SPDX-License-Identifier: Apache-2.0
// A clock that never runs backwards. The clock of a computer can be set back while a page is open (the network
// corrects one that ran ahead). Every time the page noted before that is then later than "now", and "who came
// last" has a wrong answer. Whatever the page compares is noted on this clock; what it shows goes through wallTime().

let ahead = 0; // how far this clock is ahead of the computer's: the sum of all steps back
let lastWall = 0;
let lastRun = 0;

/** Now, in ms. The same as Date.now() until the computer's clock is set back; then it runs on. */
export function steadyNow(): number {
  const wall = Date.now();
  const run = performance.now(); // counts real time, whatever the clock is set to
  if (wall < lastWall) ahead += lastWall - wall + Math.max(0, Math.round(run - lastRun));
  lastWall = wall;
  lastRun = run;
  return wall + ahead;
}

/** What the computer's clock, as it is set now, showed at that moment: for ages and times on the screen. */
export function wallTime(steady: number): number {
  steadyNow(); // notices a step back that came just now
  return steady - ahead;
}
