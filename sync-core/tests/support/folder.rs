// SPDX-License-Identifier: Apache-2.0
//! The pretend synced folder of one computer, with the stamps a disk keeps.

use super::judge::What;
use super::{call, hash, parent, Body, Shared, Stream, Who, World, SECOND};
use onemind_sync_core::conflict::conflict_name;
use onemind_sync_core::path::RelPath;
use onemind_sync_core::world::{
    Done, Entry, Folder, FolderError, Kind, Known, Scan, Staged, Stamp,
};
use std::collections::{BTreeMap, BTreeSet};
use std::io::{self, Read};

pub const OWN: &str = ".onemind-sync";

/// How a disk that ignores capitals compares names. One accent is enough for the stories.
pub fn fold(name: &str) -> String {
    name.replace("e\u{301}", "\u{e9}").to_lowercase()
}

#[derive(Clone, Debug)]
pub struct Node {
    pub path: String,
    pub body: Body,
    pub id: u64,
    pub modified: i64,
    pub changed: i64,
}

impl Node {
    pub fn stamp(&self) -> Stamp {
        Stamp {
            file_id: self.id,
            size: match &self.body {
                Body::File(bytes) => bytes.len() as u64,
                _ => 0,
            },
            modified: self.modified,
            changed: self.changed,
        }
    }
}

#[derive(Debug)]
pub struct Disk {
    pub folds: bool,
    /// By the path as this disk compares it.
    pub nodes: BTreeMap<String, Node>,
    pub kept: Vec<(String, Vec<u8>)>,
    pub staged: BTreeMap<u64, Vec<u8>>,
    pub unread: BTreeSet<String>,
    pub gone: bool,
    pub full: bool,
    next: u64,
}

impl Disk {
    pub fn new(folds: bool) -> Self {
        Disk {
            folds,
            nodes: BTreeMap::new(),
            kept: vec![],
            staged: BTreeMap::new(),
            unread: BTreeSet::new(),
            gone: false,
            full: false,
            next: 0,
        }
    }

    pub fn key(&self, path: &str) -> String {
        if self.folds {
            fold(path)
        } else {
            path.into()
        }
    }

    pub fn get(&self, path: &str) -> Option<&Node> {
        self.nodes.get(&self.key(path))
    }

    fn id(&mut self) -> u64 {
        self.next += 1;
        self.next
    }

    pub fn has_parent(&self, path: &str) -> bool {
        parent(path).is_none_or(|p| self.get(p).is_some_and(|n| n.body == Body::Folder))
    }

    /// The path as it will read on this disk: the folder above keeps its own spelling.
    fn spelled(&self, path: &str) -> String {
        match path.rsplit_once('/') {
            Some((dir, name)) => format!("{}/{name}", self.get(dir).map_or(dir, |n| &n.path)),
            None => path.into(),
        }
    }

    /// Something new at a free path.
    pub fn add(&mut self, path: &str, body: Body, at: i64) {
        let node = Node {
            path: self.spelled(path),
            body,
            id: self.id(),
            modified: at / SECOND, // whole seconds, as some disks keep it
            changed: at,
        };
        self.nodes.insert(self.key(path), node);
    }

    /// A program saves into the file that is there. `quiet`: and puts the old time back.
    pub fn save(&mut self, path: &str, bytes: Vec<u8>, at: i64, quiet: bool) {
        let key = self.key(path);
        let node = self.nodes.get_mut(&key).unwrap();
        (node.body, node.changed) = (Body::File(bytes), at);
        if !quiet {
            node.modified = at / SECOND;
        }
    }

    /// The keys at and under a path.
    pub fn under(&self, path: &str) -> Vec<String> {
        let key = self.key(path);
        let inside = format!("{key}/");
        let deep = self.nodes.range(inside.clone()..);
        let deep = deep.take_while(|(k, _)| k.starts_with(&inside));
        let own = self.nodes.get_key_value(&key).into_iter();
        own.chain(deep).map(|(k, _)| k.clone()).collect()
    }

    pub fn remove(&mut self, path: &str) {
        for key in self.under(path) {
            self.nodes.remove(&key);
        }
    }

    pub fn rename(&mut self, from: &str, to: &str, at: i64) {
        let old = self.get(from).unwrap().path.clone();
        let new = self.spelled(to);
        for key in self.under(from) {
            let mut node = self.nodes.remove(&key).unwrap();
            if node.path == old {
                node.changed = at;
            }
            node.path = format!("{new}{}", &node.path[old.len()..]);
            self.nodes.insert(self.key(&node.path), node);
        }
    }

    /// Is this path inside a folder that cannot be read?
    fn unread(&self, path: &str) -> bool {
        let mut folders = self.unread.iter();
        folders.any(|u| path.starts_with(&format!("{u}/")))
    }
}

impl World {
    /// The engine's own folder is off limits for a synced path, however it is spelled.
    pub fn in_bounds(&mut self, who: usize, path: &RelPath) -> bool {
        let first = path.as_str().split('/').next().unwrap();
        if self.computers[who].disk.key(first) != OWN {
            return true;
        }
        self.find(What::OutOfBounds, format!("a call for {path:?}"));
        false
    }
}

pub struct FolderLink {
    world: Shared,
    who: usize,
}

impl FolderLink {
    pub fn new(world: &Shared, who: usize) -> Self {
        FolderLink {
            world: world.clone(),
            who,
        }
    }

    fn call<T>(
        &self,
        act: impl FnOnce(&mut World) -> Result<T, FolderError>,
    ) -> Result<T, FolderError> {
        let lost = FolderError::Failed("no answer".into());
        call(&self.world, self.who, false, lost, |w| {
            if w.computers[self.who].disk.gone {
                return Err(FolderError::Gone);
            }
            act(w)
        })
    }

    fn change<T>(
        &self,
        path: &RelPath,
        act: impl FnOnce(&mut World) -> Result<T, FolderError>,
    ) -> Result<T, FolderError> {
        self.call(|w| {
            w.changing += 1;
            if w.computers[self.who].told_out {
                let detail = format!("{path:?} was changed here after the sign-out");
                w.find(What::OutOfBounds, detail);
            }
            if !w.in_bounds(self.who, path) {
                return Err(FolderError::Refused("the engine's own folder".into()));
            }
            act(w)
        })
    }
}

fn is(disk: &Disk, path: &RelPath, stamp: Stamp) -> bool {
    disk.get(path.as_str())
        .is_some_and(|n| matches!(n.body, Body::File(_)) && n.stamp() == stamp)
}

impl Folder for FolderLink {
    fn scan(&mut self, known: &Known) -> Result<Scan, FolderError> {
        self.call(|w| {
            let now = w.time(Who::Computer(self.who));
            let disk = &w.computers[self.who].disk;
            let mut scan = Scan::default();
            for node in disk.nodes.values().filter(|n| !disk.unread(&n.path)) {
                let Some(path) = RelPath::new(&node.path) else {
                    scan.refused.push(node.path.clone());
                    continue;
                };
                let stamp = node.stamp();
                let kind = match &node.body {
                    Body::File(bytes) => Kind::File(Some(match known.get(&path) {
                        Some((old, hash)) if *old == stamp => *hash,
                        _ => hash(bytes),
                    })),
                    Body::Folder => Kind::Folder,
                    Body::Other => Kind::Other("a link".into()),
                };
                if disk.unread.contains(&node.path) {
                    scan.unread.push(path.clone());
                }
                scan.entries.push(Entry {
                    path,
                    kind,
                    stamp,
                    settled: now - stamp.changed >= 2 * SECOND,
                });
            }
            Ok(scan)
        })
    }

    fn read(&mut self, path: &RelPath, stamp: Stamp) -> Result<Box<dyn Read + '_>, FolderError> {
        let bytes = self.call(|w| {
            if !w.in_bounds(self.who, path) {
                return Err(FolderError::Refused("the engine's own folder".into()));
            }
            let disk = &w.computers[self.who].disk;
            match disk.get(path.as_str()).map(|n| &n.body) {
                Some(Body::File(bytes)) if is(disk, path, stamp) => Ok(bytes.clone()),
                _ => Err(FolderError::Changed),
            }
        })?;
        let (link, path) = (&*self, path.clone());
        Ok(Box::new(Stream::new(bytes, move || {
            let same = link.call(|w| Ok(is(&w.computers[link.who].disk, &path, stamp)));
            match same {
                Ok(true) => Ok(()),
                _ => Err(io::Error::other("the file changed while it was read")),
            }
        })))
    }

    fn stage(&mut self, content: &mut dyn Read) -> Result<Staged, FolderError> {
        let mut bytes = vec![];
        let read = content.read_to_end(&mut bytes);
        self.call(|w| {
            if read.is_err() {
                return Err(FolderError::BadContent);
            }
            let disk = &mut w.computers[self.who].disk;
            if disk.full {
                return Err(FolderError::Full);
            }
            let staged = Staged {
                id: disk.id(),
                size: bytes.len() as u64,
                hash: hash(&bytes),
            };
            disk.staged.insert(staged.id, bytes);
            Ok(staged)
        })
    }

    fn discard(&mut self, staged: Staged) -> Result<(), FolderError> {
        self.call(|w| {
            w.computers[self.who].disk.staged.remove(&staged.id);
            Ok(())
        })
    }

    fn place(
        &mut self,
        staged: Staged,
        path: &RelPath,
        expects: Option<Stamp>,
    ) -> Result<Done, FolderError> {
        self.change(path, |w| {
            let me = Who::Computer(self.who);
            let p = path.as_str();
            let as_seen = |disk: &Disk| match expects {
                Some(stamp) => is(disk, path, stamp),
                None => disk.get(p).is_none(),
            };
            let disk = &mut w.computers[self.who].disk;
            let new = disk.staged.remove(&staged.id);
            let new = new.ok_or_else(|| FolderError::Failed("nothing is staged".into()))?;
            if !as_seen(disk) || !disk.has_parent(p) {
                return Err(FolderError::Changed);
            }
            if let Some(act) = w.instant.take() {
                w.person(me, &act);
            }
            let at = w.time(me);
            let disk = &mut w.computers[self.who].disk;
            if !disk.has_parent(p) {
                return Err(FolderError::Changed);
            }
            let mut kept_as = None;
            if as_seen(disk) {
                if let Some(Node {
                    path,
                    body: Body::File(old),
                    ..
                }) = disk.get(p).cloned()
                {
                    disk.kept.push((path, old));
                    disk.remove(p);
                }
            } else if let Some(node) = disk.get(p).cloned() {
                // An edit in the last instant. Only a file that was expected is moved at all.
                if expects.is_none() || !matches!(node.body, Body::File(_)) {
                    return Err(FolderError::Changed);
                }
                let (dir, name) = match node.path.rsplit_once('/') {
                    Some((dir, name)) => (format!("{dir}/"), name),
                    None => (String::new(), node.path.as_str()),
                };
                let taken = |n: &str| disk.get(&format!("{dir}{n}")).is_some();
                let free = conflict_name(name, "This computer", "2027-01-15 08.00", taken)
                    .and_then(|n| RelPath::new(&format!("{dir}{n}")));
                let Some(free) = free else {
                    return Err(FolderError::Changed);
                };
                disk.rename(p, free.as_str(), at);
                kept_as = Some(free);
            }
            disk.add(p, Body::File(new), at);
            let stamp = disk.get(p).map(Node::stamp);
            Ok(match kept_as {
                Some(name) => Done::KeptBoth(stamp, name),
                None => Done::Yes(stamp),
            })
        })
    }

    fn set_aside(&mut self, path: &RelPath, stamp: Stamp) -> Result<Done, FolderError> {
        self.change(path, |w| {
            if !is(&w.computers[self.who].disk, path, stamp) {
                return Err(FolderError::Changed);
            }
            if let Some(act) = w.instant.take() {
                w.person(Who::Computer(self.who), &act);
            }
            let disk = &mut w.computers[self.who].disk;
            match disk.get(path.as_str()).cloned() {
                None => Ok(Done::Yes(None)), // the person deleted or moved it in that instant
                Some(Node {
                    path: old,
                    body: Body::File(bytes),
                    ..
                }) if is(disk, path, stamp) => {
                    disk.kept.push((old, bytes));
                    disk.remove(path.as_str());
                    Ok(Done::Yes(None))
                }
                Some(_) => Err(FolderError::Changed),
            }
        })
    }

    fn rename_free(
        &mut self,
        path: &RelPath,
        stamp: Stamp,
        new_path: &RelPath,
    ) -> Result<Stamp, FolderError> {
        self.change(path, |w| {
            if !w.in_bounds(self.who, new_path) {
                return Err(FolderError::Refused("the engine's own folder".into()));
            }
            let at = w.time(Who::Computer(self.who));
            let disk = &mut w.computers[self.who].disk;
            if !is(disk, path, stamp) || !disk.has_parent(new_path.as_str()) {
                return Err(FolderError::Changed);
            }
            if disk.get(new_path.as_str()).is_some() {
                return Err(FolderError::Taken);
            }
            disk.rename(path.as_str(), new_path.as_str(), at);
            Ok(disk.get(new_path.as_str()).unwrap().stamp())
        })
    }

    fn make_folder(&mut self, path: &RelPath) -> Result<(), FolderError> {
        self.change(path, |w| {
            let at = w.time(Who::Computer(self.who));
            let disk = &mut w.computers[self.who].disk;
            if !disk.has_parent(path.as_str()) {
                return Err(FolderError::Changed);
            }
            if disk.get(path.as_str()).is_some() {
                return Err(FolderError::Taken);
            }
            disk.add(path.as_str(), Body::Folder, at);
            Ok(())
        })
    }

    fn remove_empty_folder(&mut self, path: &RelPath) -> Result<(), FolderError> {
        self.change(path, |w| {
            let disk = &mut w.computers[self.who].disk;
            if disk.get(path.as_str()).map(|n| &n.body) != Some(&Body::Folder) {
                return Err(FolderError::Changed);
            }
            if disk.under(path.as_str()).len() > 1 {
                return Err(FolderError::NotEmpty);
            }
            disk.remove(path.as_str());
            Ok(())
        })
    }

    fn same_name(&mut self, a: &str, b: &str) -> Result<bool, FolderError> {
        self.call(|w| {
            let disk = &w.computers[self.who].disk;
            Ok(disk.key(a) == disk.key(b))
        })
    }
}
