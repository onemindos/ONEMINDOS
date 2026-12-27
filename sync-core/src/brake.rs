// SPDX-License-Identifier: Apache-2.0
/// This many deletions in ten minutes always wait for a person.
const LIMIT: usize = 100;
/// From this many on, the share of all files counts too.
const MIN_BATCH: usize = 10;
/// "More than one part in four" of what is remembered.
const QUARTER: usize = 4;

#[derive(Clone, Copy, Debug)]
pub struct Deletion {
    /// The same content still sits at another path (a move): it does not count.
    pub content_elsewhere: bool,
    /// Nobody said it was deleted; it is only absent from a list.
    pub missing_from_list_only: bool,
}

#[derive(Debug, PartialEq, Eq)]
pub enum Decision {
    Go,
    Hold(&'static str),
}

/// `remembered` is the number of files remembered now. `recent` is the number of
/// deletions of the last ten minutes that counted; those files are no longer in
/// `remembered`. A hold covers every deletion of the round, never the copies.
pub fn check(remembered: usize, recent: usize, planned: &[Deletion]) -> Decision {
    use Decision::*;
    if planned.is_empty() {
        return Go;
    }
    if planned.iter().any(|d| d.missing_from_list_only) {
        return Hold("The file is missing from a list. Its deletion is unconfirmed.");
    }
    let count = recent.saturating_add(planned.iter().filter(|d| !d.content_elsewhere).count());
    let at_start = remembered.saturating_add(recent);
    if count >= LIMIT {
        Hold("At least 100 files would be removed in ten minutes.")
    } else if count >= MIN_BATCH && count > remembered / QUARTER {
        Hold("More than a quarter of the files would be removed.")
    } else if at_start >= 2 && count >= at_start {
        Hold("All remembered files would be removed.")
    } else {
        Go
    }
}
