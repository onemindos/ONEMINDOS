// SPDX-License-Identifier: Apache-2.0
pub(crate) const MAX_NAME: usize = 255;
const MAX_PATH: usize = 4096;
/// The engine's own folder at the root. It never syncs.
const OWN_FOLDER: &str = ".onemind-sync";

/// Separators, control characters and the three private-use ranges. The hub also refuses
/// code points Unicode has not assigned. That list changes with each Unicode version, so
/// it is left to the hub, whose 422 `invalid_path` means "refused", never "absent".
pub(crate) fn forbidden(c: char) -> bool {
    c.is_control()
        || matches!(c, '/' | '\\' | '\u{e000}'..='\u{f8ff}' | '\u{f0000}'..='\u{ffffd}' | '\u{100000}'..='\u{10fffd}')
}

pub(crate) fn valid_name(name: &str) -> bool {
    name.len() <= MAX_NAME
        && !name.trim().is_empty()
        && !matches!(name, "." | "..")
        && !name.chars().any(forbidden)
}

/// A path of an entry inside the synced folder. A bad one is refused, never repaired: the
/// root itself, a leading, trailing or double `/`, and `.` or `..` are all bad.
#[derive(Clone, Debug, Eq, Hash, Ord, PartialEq, PartialOrd)]
pub struct RelPath(String);

impl RelPath {
    pub fn new(path: &str) -> Option<Self> {
        let mut parts = path.split('/');
        (path.len() <= MAX_PATH
            && parts.next() != Some(OWN_FOLDER)
            && path.split('/').all(valid_name))
        .then(|| Self(path.to_owned()))
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}
