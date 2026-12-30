// SPDX-License-Identifier: Apache-2.0
//! The engine sees the world only through these three interfaces: the box (`Hub`), the synced
//! folder (`Folder`) and what it remembers (`Memory`). Nothing here runs. `tests/support` has
//! pretend versions; the real ones pass the same checks.
//!
//! Every call can fail, and a failed call may still have taken effect (the answer was lost).
//! Content is streamed. Times are nanoseconds since 1970 and never decide which version wins.

use crate::compare::{Action, Hash, Remembered};
use crate::path::RelPath;
use std::collections::BTreeMap;
use std::io::Read;

// ---- the box ----

/// The version of an entry on the hub that the engine saw. A folder has no hash.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Version {
    pub revision: u64,
    pub hash: Option<Hash>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum HubKind {
    /// No hash means "the hub has not read the file yet", never "different".
    File {
        size: u64,
        hash: Option<Hash>,
    },
    Folder,
    /// A link or anything else.
    Other,
}

/// One entry of the change list, at its latest state.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct HubEntry {
    /// Stays with the entry when it moves. A moved entry is listed only at its new path.
    pub id: String,
    /// `Err` holds a name that `RelPath` refuses. It is listed as refused, never as absent.
    pub path: Result<RelPath, String>,
    pub revision: u64,
    pub kind: HubKind,
    pub deleted: bool,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Page {
    pub entries: Vec<HubEntry>,
    /// The hub's newest revision.
    pub revision: u64,
    /// Where to go on, now if there is `more`, otherwise next time.
    pub cursor: String,
    pub more: bool,
}

/// What an upload is. Size and hash travel with the bytes, so that the hub can refuse content
/// that is not what the engine decided about.
pub struct Outgoing<'a> {
    pub size: u64,
    pub hash: Hash,
    pub bytes: &'a mut dyn Read,
}

/// The entry as it is on the hub after a change.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Landed {
    pub id: String,
    pub revision: u64,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum HubError {
    /// The hub has something else there, or nothing, or something where nothing was expected.
    /// Nothing was changed.
    Stale,
    SignedOut,
    /// No answer. The call may have taken effect.
    Unreachable,
    Refused(String),
    Full,
    NotEmpty,
    /// The cursor is too old, or newer than the hub. Start again without one.
    ListAgain,
    /// The bytes to send could not be read to the end or do not have the stated size and hash.
    /// Nothing was changed.
    BadContent,
}

pub trait Hub {
    /// Which box this is.
    fn identity(&mut self) -> Result<String, HubError>;
    /// Without a cursor: every live entry, and no deletions on its first page.
    fn changes(&mut self, cursor: Option<&str>) -> Result<Page, HubError>;
    /// The content now. It may be newer than the change list: check the hash.
    fn read(&mut self, path: &RelPath) -> Result<Box<dyn Read + '_>, HubError>;
    /// `replaces: None` means that nothing is there. The folder above must exist.
    fn commit(
        &mut self,
        path: &RelPath,
        replaces: Option<Version>,
        content: Outgoing<'_>,
    ) -> Result<Landed, HubError>;
    /// A file goes to the hub's Trash. A folder goes only when it is empty (`NotEmpty`).
    /// `replaces.hash` says which: a file has one, a folder has none.
    fn delete(&mut self, path: &RelPath, replaces: Version) -> Result<(), HubError>;
    /// `Stale` if anything is there already.
    fn make_folder(&mut self, path: &RelPath) -> Result<Landed, HubError>;
}

// ---- the synced folder ----

/// Tells whether an entry is still the one that was looked at.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Stamp {
    pub file_id: u64,
    pub size: u64,
    /// A person or a program can set this one back.
    pub modified: i64,
    /// The system sets this one at every change.
    pub changed: i64,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Kind {
    /// No hash: the file changed while it was read, or could not be read. That is "unknown".
    File(Option<Hash>),
    Folder,
    /// A link, a device or a name that never syncs, with the reason. It is there, not absent.
    Other(String),
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Entry {
    pub path: RelPath,
    pub kind: Kind,
    pub stamp: Stamp,
    /// False for a file that changed in the last two seconds: another edit could still get the
    /// same stamp. Remember its hash but not its stamp, so that the next scan reads it again.
    pub settled: bool,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub struct Scan {
    /// Folders come before what is in them.
    pub entries: Vec<Entry>,
    /// Folders that could not be read. Everything in them is unknown, not absent.
    pub unread: Vec<RelPath>,
    /// Names that `RelPath` refuses, for the person's list.
    pub refused: Vec<String>,
}

/// A download that is complete but not in place yet. Those left by a crash are thrown away
/// when the folder is opened.
#[derive(Debug, Eq, PartialEq)]
pub struct Staged {
    pub id: u64,
    pub size: u64,
    pub hash: Hash,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Done {
    /// The new stamp, or none if the file was set aside.
    Yes(Option<Stamp>),
    /// It was done, and a person's edit that arrived in the last instant now has this name.
    KeptBoth(Option<Stamp>, RelPath),
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum FolderError {
    /// The entry is another one now, or gone, or there is one where none was expected.
    /// What a person has there was not touched.
    Changed,
    /// `rename_free`, `make_folder`: the name is in use.
    Taken,
    NotEmpty,
    Full,
    /// This is not the synced folder: its disk is missing, or it has no marker or another one.
    Gone,
    /// A path the folder does not touch, such as its own private folder in another spelling.
    Refused(String),
    /// The incoming content could not be read to its end. Nothing is staged.
    BadContent,
    Failed(String),
}

/// What a scan may trust without reading the file again: the stamp is the same in every part.
pub type Known = BTreeMap<RelPath, (Stamp, Hash)>;

/// Every changing call names the stamp it expects. Folders above the path must exist.
pub trait Folder {
    fn scan(&mut self, known: &Known) -> Result<Scan, FolderError>;
    /// The reader fails, instead of ending, if the file is no longer the one with this stamp.
    /// So an upload of a file that changes meanwhile is never committed.
    fn read(&mut self, path: &RelPath, stamp: Stamp) -> Result<Box<dyn Read + '_>, FolderError>;
    /// Writes a copy aside, in the engine's own folder, and hashes it.
    fn stage(&mut self, content: &mut dyn Read) -> Result<Staged, FolderError>;
    /// Throws a staged copy away. The only call that erases bytes, and they are the engine's own.
    fn discard(&mut self, staged: Staged) -> Result<(), FolderError>;
    /// Puts the staged copy there in one step. The replaced file goes to the kept folder.
    /// `expects: None` means that nothing is there. A copy that was not placed is discarded.
    ///
    /// If a person's edit arrives in the last instant: it gets a conflict name (`KeptBoth`).
    /// If there is no such name, it stays where it is and the answer is `Changed`.
    fn place(
        &mut self,
        staged: Staged,
        path: &RelPath,
        expects: Option<Stamp>,
    ) -> Result<Done, FolderError>;
    /// Moves the file to the kept folder. An edit in the last instant goes back to its name
    /// (`Changed`), or gets a conflict name if that is in use by then (`KeptBoth`).
    fn set_aside(&mut self, path: &RelPath, stamp: Stamp) -> Result<Done, FolderError>;
    /// Never lands on an existing name.
    fn rename_free(
        &mut self,
        path: &RelPath,
        stamp: Stamp,
        new_path: &RelPath,
    ) -> Result<Stamp, FolderError>;
    fn make_folder(&mut self, path: &RelPath) -> Result<(), FolderError>;
    fn remove_empty_folder(&mut self, path: &RelPath) -> Result<(), FolderError>;
    /// Does this disk see two names (not paths) as one? Capitals, or the spelling of an accent.
    fn same_name(&mut self, a: &str, b: &str) -> Result<bool, FolderError>;
}

// ---- what the engine remembers ----

/// What both sides had at a path after the last sync.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Past {
    pub had: Remembered,
    /// Of the file here, if its stamp can be trusted (`Entry::settled`).
    pub stamp: Option<Stamp>,
}

/// An entry of the hub as last heard. A stated deletion stays here as `entry.deleted`.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Heard {
    pub entry: HubEntry,
    /// It was only absent from a full list. Nobody said that it was deleted.
    pub missing: bool,
}

/// Deletions that wait for a person's answer.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Held {
    /// Made from the list, so that an answer fits this list only.
    pub code: String,
    pub items: Vec<(RelPath, Action)>,
    /// The person said "delete these".
    pub confirmed: bool,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub struct State {
    pub box_id: Option<String>,
    pub paths: BTreeMap<RelPath, Past>,
    /// By id, so that a move empties the old path.
    pub hub: BTreeMap<String, Heard>,
    pub cursor: Option<String>,
    /// The hub's newest revision as last heard.
    pub revision: u64,
    /// When the engine last compared with a full list.
    pub full_list_at: Option<i64>,
    /// Steps that were begun and not finished.
    pub begun: BTreeMap<RelPath, Action>,
    /// When a deletion that counts for the brake was made. Older than ten minutes: not needed.
    pub deletions: Vec<i64>,
    pub held: Option<Held>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Change {
    Box(String),
    Remember(RelPath, Past),
    Forget(RelPath),
    Heard(Heard),
    /// An old deletion the engine needs no longer.
    DropHeard(String),
    Listed {
        cursor: Option<String>,
        revision: u64,
    },
    FullListAt(i64),
    Begin(RelPath, Action),
    End(RelPath),
    Deleted(i64),
    /// Drops the times of deletions before this one.
    DeletionsSince(i64),
    Held(Option<Held>),
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum MemoryError {
    /// It belongs to another box, space or folder, or to a newer program.
    NotOurs(String),
    Failed(String),
}

pub trait Memory {
    /// A damaged memory is put aside and loads as an empty one, which can delete nothing.
    fn load(&mut self) -> Result<State, MemoryError>;
    /// Keeps all of the changes, in this order, or none.
    fn save(&mut self, changes: &[Change]) -> Result<(), MemoryError>;
}
