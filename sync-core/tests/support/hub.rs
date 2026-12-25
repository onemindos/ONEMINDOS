// SPDX-License-Identifier: Apache-2.0
//! The pretend hub. It follows `core/onemind_core/files/index.py` (the change list) and
//! `files/transfer.py` (commit and delete), traps included.

use super::judge::What;
use super::{call, hash, parent, Body, Shared, Stream, World, BOX};
use onemind_sync_core::path::RelPath;
use onemind_sync_core::world::{Hub, HubEntry, HubError, HubKind, Landed, Outgoing, Page, Version};
use std::collections::BTreeMap;
use std::io::{self, Read};

/// Small, so that every story turns pages.
const PAGE: usize = 3;
/// A big space is listed in big pages, like the real one.
const PAGE_BIG: usize = 500;

#[derive(Clone, Debug)]
pub struct Row {
    pub path: String,
    pub body: Body,
    /// False: the hub has not read the file, so it lists no hash.
    pub hashed: bool,
    pub revision: u64,
    pub deleted: bool,
}

/// One space: the rows by id, and one revision counter.
#[derive(Clone, Debug, Default)]
pub struct Store {
    pub rows: BTreeMap<String, Row>,
    /// Path to id, for what is there now.
    pub live: BTreeMap<String, String>,
    pub revision: u64,
    /// Deletions up to this revision are forgotten.
    pub floor: u64,
    next: u64,
}

impl Store {
    pub fn get(&self, path: &str) -> Option<&Row> {
        self.live.get(path).map(|id| &self.rows[id])
    }

    pub fn has_parent(&self, path: &str) -> bool {
        parent(path).is_none_or(|p| self.get(p).is_some_and(|r| r.body == Body::Folder))
    }

    /// The paths at and under this one.
    pub fn under(&self, path: &str) -> Vec<String> {
        let inside = format!("{path}/");
        let deep = self.live.range(inside.clone()..);
        let deep = deep.take_while(|(p, _)| p.starts_with(&inside));
        let own = self.live.get_key_value(path).into_iter();
        own.chain(deep).map(|(p, _)| p.clone()).collect()
    }

    /// Writes what is at a path. An entry that is there keeps its id.
    pub fn put(&mut self, path: &str, body: Body, hashed: bool) -> Landed {
        self.revision += 1;
        let id = self.live.get(path).cloned().unwrap_or_else(|| {
            self.next += 1;
            format!("fil_{:06}", self.next)
        });
        let row = Row {
            path: path.into(),
            body,
            hashed,
            revision: self.revision,
            deleted: false,
        };
        self.rows.insert(id.clone(), row);
        self.live.insert(path.into(), id.clone());
        Landed {
            id,
            revision: self.revision,
        }
    }

    pub fn remove(&mut self, path: &str) {
        for p in self.under(path).iter().rev() {
            let id = self.live.remove(p).unwrap();
            self.revision += 1;
            let row = self.rows.get_mut(&id).unwrap();
            (row.deleted, row.revision) = (true, self.revision);
        }
    }

    /// Every entry inside a moved folder is listed again, with its old id.
    pub fn rename(&mut self, from: &str, to: &str) {
        for p in self.under(from) {
            let id = self.live.remove(&p).unwrap();
            let new = format!("{to}{}", &p[from.len()..]);
            self.revision += 1;
            let row = self.rows.get_mut(&id).unwrap();
            (row.path, row.revision) = (new.clone(), self.revision);
            self.live.insert(new, id);
        }
    }

    /// The revision moves, the content does not.
    pub fn touch(&mut self, path: &str) {
        if let Some(id) = self.live.get(path) {
            self.revision += 1;
            self.rows.get_mut(id).unwrap().revision = self.revision;
        }
    }

    pub fn read_all(&mut self) {
        for row in self.rows.values_mut().filter(|r| !r.hashed && !r.deleted) {
            self.revision += 1;
            (row.hashed, row.revision) = (true, self.revision);
        }
    }

    pub fn prune(&mut self) {
        let old = self.rows.values().filter(|r| r.deleted);
        self.floor = old.map(|r| r.revision).max().unwrap_or(0).max(self.floor);
        self.rows.retain(|_, r| !r.deleted);
    }

    pub fn empty(&mut self) {
        let all: Vec<String> = self.live.keys().cloned().collect();
        for path in all.iter().rev() {
            self.remove(path);
        }
    }

    /// Old numbers come back. Ids are never given twice.
    pub fn restore(&mut self, old: Store) {
        let next = self.next;
        *self = old;
        self.next = next;
    }

    fn entry(id: &str, row: &Row) -> HubEntry {
        HubEntry {
            id: id.into(),
            path: RelPath::new(&row.path).ok_or_else(|| row.path.clone()),
            revision: row.revision,
            kind: match &row.body {
                Body::File(bytes) => HubKind::File {
                    size: bytes.len() as u64,
                    hash: row.hashed.then(|| hash(bytes)),
                },
                Body::Folder => HubKind::Folder,
                Body::Other => HubKind::Other,
            },
            deleted: row.deleted,
        }
    }

    pub fn page(&self, cursor: Option<&str>) -> Result<Page, HubError> {
        let bad = || HubError::Refused("invalid cursor".into());
        let after: u64 = cursor.map_or(Ok(0), |c| c.parse().map_err(|_| bad()))?;
        if cursor.is_some() && (after < self.floor || after > self.revision) {
            return Err(HubError::ListAgain);
        }
        let mut rows: Vec<(&String, &Row)> = self.rows.iter().collect();
        // Only the first page of a full list leaves deletions out, as on the real hub.
        rows.retain(|(_, r)| r.revision > after && (cursor.is_some() || !r.deleted));
        rows.sort_by_key(|(_, r)| r.revision);
        let size = if self.rows.len() > 200 {
            PAGE_BIG
        } else {
            PAGE
        };
        let more = rows.len() > size;
        rows.truncate(size);
        let upto = match rows.last() {
            Some((_, last)) if more => last.revision,
            _ => self.revision,
        };
        Ok(Page {
            entries: rows.iter().map(|(id, r)| Self::entry(id, r)).collect(),
            revision: self.revision,
            cursor: upto.to_string(),
            more,
        })
    }

    /// A hash the hub does not list yet is worked out, never skipped.
    fn is(&self, path: &str, seen: Option<Version>) -> bool {
        let now = self.get(path).map(|row| Version {
            revision: row.revision,
            hash: match &row.body {
                Body::File(bytes) => Some(hash(bytes)),
                _ => None,
            },
        });
        now == seen
    }
}

pub struct HubLink {
    world: Shared,
    who: usize,
}

impl HubLink {
    pub fn new(world: &Shared, who: usize) -> Self {
        HubLink {
            world: world.clone(),
            who,
        }
    }

    fn call<T>(&self, act: impl FnOnce(&mut World) -> Result<T, HubError>) -> Result<T, HubError> {
        let who = self.who;
        call(&self.world, who, true, HubError::Unreachable, |w| {
            let c = &mut w.computers[who];
            if !c.signed_in {
                c.told_out = true;
                return Err(HubError::SignedOut);
            }
            act(w)
        })
    }

    fn change<T>(
        &self,
        path: &RelPath,
        act: impl FnOnce(&mut World) -> Result<T, HubError>,
    ) -> Result<T, HubError> {
        let who = self.who;
        if self.world.borrow().computers[who].told_out {
            let detail = format!("the hub was asked to change {path:?} after the sign-out");
            self.world.borrow_mut().find(What::OutOfBounds, detail);
        }
        self.call(|w| {
            w.changing += 1;
            if w.identity != BOX {
                w.find(
                    What::OutOfBounds,
                    format!("{path:?} changed on another box"),
                );
            }
            w.in_bounds(who, path);
            act(w)
        })
    }
}

impl Hub for HubLink {
    fn identity(&mut self) -> Result<String, HubError> {
        self.call(|w| Ok(w.identity.clone()))
    }

    fn changes(&mut self, cursor: Option<&str>) -> Result<Page, HubError> {
        self.call(|w| w.hub.page(cursor))
    }

    fn read(&mut self, path: &RelPath) -> Result<Box<dyn Read + '_>, HubError> {
        let bytes = self.call(|w| match w.hub.get(path.as_str()).map(|r| &r.body) {
            Some(Body::File(bytes)) => Ok(bytes.clone()),
            _ => Err(HubError::Stale),
        })?;
        let link = &*self;
        // A download that breaks off does not say why: the engine hears "signed out" only from
        // its next call, so `told_out` is not set here.
        Ok(Box::new(Stream::new(bytes, move || {
            let broken = || io::Error::other("the download broke off");
            call(&link.world, link.who, true, broken(), |w| {
                let signed_in = w.computers[link.who].signed_in;
                signed_in.then_some(()).ok_or_else(broken)
            })
        })))
    }

    fn commit(
        &mut self,
        path: &RelPath,
        replaces: Option<Version>,
        content: Outgoing<'_>,
    ) -> Result<Landed, HubError> {
        let mut bytes = vec![];
        let read = content.bytes.read_to_end(&mut bytes);
        let whole =
            read.is_ok() && bytes.len() as u64 == content.size && hash(&bytes) == content.hash;
        self.change(path, |w| {
            if !whole {
                return Err(HubError::BadContent);
            }
            if !w.hub.has_parent(path.as_str()) {
                return Err(HubError::Refused("the folder is not there".into()));
            }
            if replaces.is_some_and(|v| v.hash.is_none()) || !w.hub.is(path.as_str(), replaces) {
                return Err(HubError::Stale);
            }
            if w.hub_full {
                return Err(HubError::Full);
            }
            Ok(w.hub.put(path.as_str(), Body::File(bytes), true))
        })
    }

    fn delete(&mut self, path: &RelPath, replaces: Version) -> Result<(), HubError> {
        self.change(path, |w| {
            if !w.hub.is(path.as_str(), Some(replaces)) {
                return Err(HubError::Stale);
            }
            if w.hub.under(path.as_str()).len() > 1 {
                return Err(HubError::NotEmpty);
            }
            w.hub.remove(path.as_str());
            Ok(())
        })
    }

    fn make_folder(&mut self, path: &RelPath) -> Result<Landed, HubError> {
        self.change(path, |w| {
            if !w.hub.has_parent(path.as_str()) {
                return Err(HubError::Refused("the folder is not there".into()));
            }
            if w.hub.get(path.as_str()).is_some() {
                return Err(HubError::Stale);
            }
            Ok(w.hub.put(path.as_str(), Body::Folder, true))
        })
    }
}
