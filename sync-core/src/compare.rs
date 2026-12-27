// SPDX-License-Identifier: Apache-2.0
/// SHA-256 of a file's content.
pub type Hash = [u8; 32];

/// What both sides had after the last sync.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Remembered {
    Nothing,
    File(Hash),
    Folder,
}

/// What one side has now.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Seen {
    /// Not known yet: an unreadable folder, a busy file, a hash the hub has not made.
    Unknown,
    /// A link, a device or anything else that is neither file nor folder.
    Other,
    Absent,
    File(Hash),
    Folder,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Action {
    Wait,
    Park,
    Settled,
    Download {
        replacing: bool,
    },
    Upload {
        replacing: bool,
    },
    /// Save the forgotten path BEFORE renaming here. Compare again next pass.
    KeepBoth,
    DeleteOnHub,
    SetAsideHere,
    RemoveEmptyFolderOnHub,
    RemoveEmptyFolderHere,
    MakeFolderHere,
    MakeFolderOnHub,
}

/// The table in README.md, first match wins. It is the only place that decides.
pub fn decide(remembered: Remembered, here: Seen, hub: Seen) -> Action {
    use {Action::*, Remembered as R, Seen::*};
    match (here, hub) {
        (Unknown, _) | (_, Unknown) => Wait,
        (Other, _) | (_, Other) => Park,
        (Absent, Absent) | (Folder, Folder) => Settled,
        (File(_), Folder) | (Folder, File(_)) => Park,
        (File(a), File(b)) if a == b => Settled,
        (File(a), File(_)) if remembered == R::File(a) => Download { replacing: true },
        (File(_), File(b)) if remembered == R::File(b) => Upload { replacing: true },
        (File(_), File(_)) => KeepBoth,
        (Absent, File(b)) if remembered == R::File(b) => DeleteOnHub,
        (Absent, File(_)) => Download { replacing: false },
        (File(a), Absent) if remembered == R::File(a) => SetAsideHere,
        (File(_), Absent) => Upload { replacing: false },
        (Absent, Folder) if remembered == R::Folder => RemoveEmptyFolderOnHub,
        (Absent, Folder) => MakeFolderHere,
        (Folder, Absent) if remembered == R::Folder => RemoveEmptyFolderHere,
        (Folder, Absent) => MakeFolderOnHub,
    }
}
