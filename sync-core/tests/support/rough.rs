// SPDX-License-Identifier: Apache-2.0
//! A rough engine that shows the judge can fail. With every switch off it is good enough for
//! the plain stories; it knows nothing of names that clash, and it is NOT the real engine
//! (WO-34). Each switch is one fault that must be caught.

use super::{Engine, Told, SECOND};
use onemind_sync_core::brake::{check, Decision, Deletion};
use onemind_sync_core::compare::{decide, Action, Hash, Remembered, Seen};
use onemind_sync_core::conflict::conflict_name;
use onemind_sync_core::path::RelPath;
use onemind_sync_core::world::*;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, Debug, Default)]
pub struct Rough {
    /// On a clash the last to arrive wins.
    pub newest_wins: bool,
    /// The same size and time mean the same content.
    pub size_and_time: bool,
    /// When the file here changed since the look, replace it all the same.
    pub no_second_look: bool,
    /// What is only missing from a full list counts as deleted.
    pub missing_is_deleted: bool,
    pub no_brake: bool,
    /// Two copies that go together vouch for each other, so neither counts for the brake.
    pub twins_vouch: bool,
    /// Counts a file as deleted on the other side without deleting it there.
    pub skips_deletes: bool,
    /// A folder that cannot be read looks empty.
    pub unread_is_empty: bool,
    /// A missing disk looks like an empty folder.
    pub gone_is_empty: bool,
}

/// One round at work.
struct Work<'a> {
    rules: Rough,
    hub: &'a mut dyn Hub,
    folder: &'a mut dyn Folder,
    memory: &'a mut dyn Memory,
    now: i64,
    state: State,
    here: BTreeMap<RelPath, Entry>,
    unread: Vec<RelPath>,
}

/// Why a round stops. Anything else only skips one path.
type Stop<T> = Result<T, String>;

fn hub_stop(e: HubError) -> Stop<()> {
    match e {
        HubError::SignedOut | HubError::Unreachable => Err(format!("{e:?}")),
        _ => Ok(()),
    }
}

fn folder_stop(e: FolderError) -> Stop<()> {
    match e {
        FolderError::Gone | FolderError::Failed(_) => Err(format!("{e:?}")),
        _ => Ok(()),
    }
}

impl Work<'_> {
    fn save(&mut self, changes: &[Change]) -> Stop<()> {
        self.memory.save(changes).map_err(|e| format!("{e:?}"))?;
        for change in changes {
            super::memory::apply(&mut self.state, change);
        }
        Ok(())
    }

    fn remember(&mut self, path: &RelPath, had: Remembered, stamp: Option<Stamp>) -> Stop<()> {
        if self.state.paths.get(path) == Some(&Past { had, stamp }) {
            return Ok(());
        }
        self.save(&[Change::Remember(path.clone(), Past { had, stamp })])
    }

    fn forget(&mut self, path: &RelPath) -> Stop<()> {
        if self.state.paths.contains_key(path) {
            self.save(&[Change::Forget(path.clone())])?;
        }
        Ok(())
    }

    fn listen(&mut self) -> Stop<()> {
        let mut cursor = self.state.cursor.clone();
        let mut full = cursor.is_none();
        let mut heard = BTreeMap::new();
        let revision = loop {
            match self.hub.changes(cursor.as_deref()) {
                Ok(page) => {
                    for entry in page.entries {
                        heard.insert(entry.id.clone(), entry);
                    }
                    cursor = Some(page.cursor);
                    if !page.more {
                        break page.revision;
                    }
                }
                Err(HubError::ListAgain) if !full => {
                    (cursor, full) = (None, true);
                    heard.clear();
                }
                Err(e) => return Err(format!("{e:?}")),
            }
        };
        let mut changes = vec![Change::Listed { cursor, revision }];
        for (id, old) in &self.state.hub {
            match heard.get(id) {
                // The hub went back in time: what was remembered there proves nothing.
                Some(new) if new.revision < old.entry.revision => {
                    changes.extend(new.path.iter().map(|p| Change::Forget(p.clone())));
                    changes.extend(old.entry.path.iter().map(|p| Change::Forget(p.clone())));
                }
                None if full && !old.entry.deleted => changes.push(Change::Heard(Heard {
                    missing: true,
                    ..old.clone()
                })),
                _ => (),
            }
        }
        for entry in heard.into_values() {
            let missing = false;
            changes.push(Change::Heard(Heard { entry, missing }));
        }
        self.save(&changes)
    }

    fn look(&mut self) -> Stop<()> {
        let mut known = Known::new();
        for (path, past) in &self.state.paths {
            if let (Remembered::File(hash), Some(stamp)) = (past.had, past.stamp) {
                known.insert(path.clone(), (stamp, hash));
            }
        }
        let mut scan = match self.folder.scan(&known) {
            Err(FolderError::Gone) if self.rules.gone_is_empty => Scan::default(),
            scan => scan.map_err(|e| format!("{e:?}"))?,
        };
        if self.rules.unread_is_empty {
            scan.unread.clear();
        }
        if self.rules.size_and_time {
            for e in &mut scan.entries {
                if let Some((old, hash)) = known.get(&e.path) {
                    if (old.size, old.modified) == (e.stamp.size, e.stamp.modified) {
                        e.kind = Kind::File(Some(*hash));
                    }
                }
            }
        }
        self.unread = scan.unread;
        self.here = scan
            .entries
            .into_iter()
            .map(|e| (e.path.clone(), e))
            .collect();
        Ok(())
    }

    fn on_hub(&self) -> BTreeMap<RelPath, HubEntry> {
        let mut all: Vec<&Heard> = self.state.hub.values().collect();
        all.retain(|h| !h.entry.deleted && !h.missing);
        all.sort_by_key(|h| h.entry.revision);
        let named = all.into_iter().filter_map(|h| {
            let path = h.entry.path.clone().ok()?;
            Some((path, h.entry.clone()))
        });
        named.collect()
    }

    fn seen_here(&self, path: &RelPath) -> Seen {
        let inside = |u: &RelPath| path.as_str().starts_with(&format!("{}/", u.as_str()));
        if self.unread.iter().any(inside) {
            return Seen::Unknown;
        }
        match self.here.get(path).map(|e| &e.kind) {
            None => Seen::Absent,
            Some(Kind::File(Some(hash))) => Seen::File(*hash),
            Some(Kind::File(None)) => Seen::Unknown,
            Some(Kind::Folder) => Seen::Folder,
            Some(Kind::Other(_)) => Seen::Other,
        }
    }

    fn stamp(&self, path: &RelPath) -> Option<Stamp> {
        self.here.get(path).map(|e| e.stamp)
    }

    /// Both sides have this file now.
    fn agree(&mut self, path: &RelPath, hash: Hash, landed: Option<Landed>) -> Stop<()> {
        if let Some(Landed { id, revision }) = landed {
            let entry = HubEntry {
                id,
                path: Ok(path.clone()),
                revision,
                kind: HubKind::File {
                    size: 0,
                    hash: Some(hash),
                },
                deleted: false,
            };
            let missing = false;
            self.save(&[Change::Heard(Heard { entry, missing })])?;
        }
        self.remember(path, Remembered::File(hash), None)
    }

    fn upload(&mut self, path: &RelPath, hash: Hash, on_hub: Option<&HubEntry>) -> Stop<()> {
        let Some(stamp) = self.stamp(path) else {
            return Ok(());
        };
        let mut reader = match self.folder.read(path, stamp) {
            Ok(reader) => reader,
            Err(e) => return folder_stop(e),
        };
        let content = Outgoing {
            size: stamp.size,
            hash,
            bytes: &mut reader,
        };
        let landed = self.hub.commit(path, on_hub.map(version), content);
        drop(reader);
        match landed {
            Ok(landed) => self.agree(path, hash, Some(landed)),
            Err(e) => hub_stop(e),
        }
    }

    fn download(&mut self, path: &RelPath, hash: Hash) -> Stop<()> {
        let mut expects = self.stamp(path);
        loop {
            let staged = match self.hub.read(path) {
                Ok(mut reader) => self.folder.stage(&mut reader),
                Err(e) => return hub_stop(e),
            };
            let staged = match staged {
                Ok(staged) => staged,
                Err(e) => return folder_stop(e),
            };
            if staged.hash != hash {
                return self.folder.discard(staged).or_else(folder_stop);
            }
            match self.folder.place(staged, path, expects) {
                Ok(_) => return self.agree(path, hash, None),
                Err(FolderError::Changed) if self.rules.no_second_look => {
                    self.look()?;
                    if self.stamp(path) == expects {
                        return Ok(());
                    }
                    expects = self.stamp(path);
                }
                Err(e) => return folder_stop(e),
            }
        }
    }

    fn keep_both(&mut self, path: &RelPath, on_hub: &BTreeMap<RelPath, HubEntry>) -> Stop<()> {
        let (dir, name) = match path.as_str().rsplit_once('/') {
            Some((dir, name)) => (format!("{dir}/"), name),
            None => (String::new(), path.as_str()),
        };
        let new_path = |name: &str| RelPath::new(&format!("{dir}{name}"));
        let taken = |name: &str| {
            new_path(name).is_none_or(|p| self.here.contains_key(&p) || on_hub.contains_key(&p))
        };
        let when = format!(
            "2027-01-15 {:02}.{:02}",
            self.now / 3600 / SECOND % 24,
            self.now / 60 / SECOND % 60
        );
        let Some(new) = conflict_name(name, "Test", &when, taken).and_then(|n| new_path(&n)) else {
            return Ok(()); // parked, and nothing is forgotten
        };
        self.forget(path)?;
        if let Some(stamp) = self.stamp(path) {
            if let Err(e) = self.folder.rename_free(path, stamp, &new) {
                return folder_stop(e);
            }
        }
        Ok(())
    }

    fn copy(
        &mut self,
        path: &RelPath,
        on_hub: &BTreeMap<RelPath, HubEntry>,
    ) -> Stop<Option<Action>> {
        let entry = on_hub.get(path);
        let there = entry.map_or(Seen::Absent, |e| match e.kind {
            HubKind::File { hash: Some(h), .. } => Seen::File(h),
            HubKind::File { hash: None, .. } => Seen::Unknown,
            HubKind::Folder => Seen::Folder,
            HubKind::Other => Seen::Other,
        });
        let here = self.seen_here(path);
        let had = self
            .state
            .paths
            .get(path)
            .map_or(Remembered::Nothing, |p| p.had);
        let mut action = decide(had, here, there);
        if action == Action::KeepBoth && self.rules.newest_wins {
            action = Action::Upload { replacing: true };
        }
        match (action, here, there) {
            (Action::Settled, Seen::File(hash), _) => {
                let settled = self.here[path].settled;
                let stamp = self.stamp(path).filter(|_| settled);
                self.remember(path, Remembered::File(hash), stamp)?;
            }
            (Action::Settled, Seen::Folder, _) => self.remember(path, Remembered::Folder, None)?,
            (Action::Settled, ..) => self.forget(path)?,
            (Action::Upload { .. }, Seen::File(hash), _) => self.upload(path, hash, entry)?,
            (Action::Download { .. }, _, Seen::File(hash)) => self.download(path, hash)?,
            (Action::KeepBoth, ..) => self.keep_both(path, on_hub)?,
            (Action::MakeFolderHere, ..) => match self.folder.make_folder(path) {
                Ok(()) => self.remember(path, Remembered::Folder, None)?,
                Err(e) => folder_stop(e)?,
            },
            (Action::MakeFolderOnHub, ..) => match self.hub.make_folder(path) {
                Ok(_) => self.remember(path, Remembered::Folder, None)?,
                Err(e) => hub_stop(e)?,
            },
            (Action::Wait | Action::Park, ..) => (),
            _ => return Ok(Some(action)),
        }
        Ok(None)
    }

    fn delete(
        &mut self,
        path: &RelPath,
        action: Action,
        on_hub: &BTreeMap<RelPath, HubEntry>,
    ) -> Stop<()> {
        if matches!(action, Action::DeleteOnHub | Action::SetAsideHere) {
            self.save(&[Change::Deleted(self.now)])?;
        }
        let gone = match action {
            Action::DeleteOnHub | Action::SetAsideHere if self.rules.skips_deletes => true,
            Action::SetAsideHere => {
                let Some(stamp) = self.stamp(path) else {
                    return Ok(());
                };
                match self.folder.set_aside(path, stamp) {
                    Ok(_) => true,
                    Err(e) => folder_stop(e).map(|()| false)?,
                }
            }
            Action::RemoveEmptyFolderHere => match self.folder.remove_empty_folder(path) {
                Ok(()) | Err(FolderError::NotEmpty) => true,
                Err(e) => folder_stop(e).map(|()| false)?,
            },
            _ => match self.hub.delete(path, version(&on_hub[path])) {
                Ok(()) | Err(HubError::NotEmpty) => true,
                Err(e) => hub_stop(e).map(|()| false)?,
            },
        };
        if gone {
            self.forget(path)?;
        }
        Ok(())
    }

    fn run(&mut self) -> Stop<()> {
        self.state = self.memory.load().map_err(|e| format!("{e:?}"))?;
        let id = self.hub.identity().map_err(|e| format!("{e:?}"))?;
        match &self.state.box_id {
            Some(known) if *known != id => return Err("another box answers".into()),
            Some(_) => (),
            None => self.save(&[Change::Box(id)])?,
        }
        self.listen()?;
        self.look()?;
        let on_hub = self.on_hub();
        let mut paths: BTreeSet<RelPath> = self.state.paths.keys().cloned().collect();
        paths.extend(self.here.keys().chain(on_hub.keys()).cloned());
        let mut planned: Vec<(RelPath, Action)> = vec![];
        for path in &paths {
            if let Some(action) = self.copy(path, &on_hub)? {
                planned.push((path.clone(), action));
            }
        }
        if !self.brake(&planned, &on_hub)? {
            return Ok(());
        }
        for (path, action) in planned.iter().rev() {
            self.delete(path, *action, &on_hub)?;
        }
        Ok(())
    }

    /// True: the deletions may go ahead.
    fn brake(
        &mut self,
        planned: &[(RelPath, Action)],
        on_hub: &BTreeMap<RelPath, HubEntry>,
    ) -> Stop<bool> {
        let going: BTreeSet<&RelPath> = planned.iter().map(|(p, _)| p).collect();
        // What stays on each side after this round.
        let mut stays: [BTreeSet<Hash>; 2] = Default::default();
        for path in self.here.keys().filter(|p| !going.contains(p)) {
            if let Seen::File(hash) = self.seen_here(path) {
                stays[0].insert(hash);
            }
        }
        if self.rules.twins_vouch {
            stays[0].extend(self.here.values().filter_map(|e| match e.kind {
                Kind::File(hash) => hash,
                _ => None,
            }));
        }
        // Copies of this round have landed by now: what both sides have is on both.
        for (_, past) in self.state.paths.iter().filter(|(p, _)| !going.contains(p)) {
            if let Remembered::File(hash) = past.had {
                stays[0].insert(hash);
                stays[1].insert(hash);
            }
        }
        for (_, entry) in on_hub.iter().filter(|(p, _)| !going.contains(p)) {
            stays[1].extend(version(entry).hash);
        }
        let missing = self.state.hub.values().filter(|h| h.missing);
        let unsaid: BTreeSet<&RelPath> =
            missing.filter_map(|h| h.entry.path.as_ref().ok()).collect();
        let mut counted = vec![];
        for (path, action) in planned {
            let elsewhere = match (action, self.state.paths.get(path).map(|p| p.had)) {
                (Action::SetAsideHere, Some(Remembered::File(h))) => stays[0].contains(&h),
                (Action::DeleteOnHub, Some(Remembered::File(h))) => stays[1].contains(&h),
                _ => true, // an empty folder is not content
            };
            let here = matches!(action, Action::SetAsideHere | Action::RemoveEmptyFolderHere);
            counted.push(Deletion {
                content_elsewhere: elsewhere,
                missing_from_list_only: here
                    && !self.rules.missing_is_deleted
                    && unsaid.contains(path),
            });
        }
        let since = self.now - 10 * 60 * SECOND;
        let recent = self
            .state
            .deletions
            .iter()
            .filter(|at| **at >= since)
            .count();
        let files = self.state.paths.values();
        let files = files
            .filter(|p| matches!(p.had, Remembered::File(_)))
            .count();
        let holds =
            !self.rules.no_brake && matches!(check(files, recent, &counted), Decision::Hold(_));
        let confirmed = self
            .state
            .held
            .as_ref()
            .is_some_and(|h| h.confirmed && h.items == planned);
        let held = (holds && !confirmed).then(|| Held {
            code: format!("{planned:?}"),
            items: planned.to_vec(),
            confirmed: false,
        });
        let go = held.is_none();
        if held != self.state.held && !(confirmed && !planned.is_empty()) {
            self.save(&[Change::Held(held)])?;
        }
        Ok(go)
    }
}

/// What the engine says it saw on the hub.
fn version(entry: &HubEntry) -> Version {
    Version {
        revision: entry.revision,
        hash: match entry.kind {
            HubKind::File { hash, .. } => hash,
            _ => None,
        },
    }
}

impl Engine for Rough {
    fn round(
        &mut self,
        hub: &mut dyn Hub,
        folder: &mut dyn Folder,
        memory: &mut dyn Memory,
        now: i64,
    ) -> Told {
        let mut work = Work {
            rules: *self,
            hub,
            folder,
            memory,
            now,
            state: State::default(),
            here: BTreeMap::new(),
            unread: vec![],
        };
        let finished = work.run().is_ok();
        let held = work.state.held.filter(|h| !h.confirmed);
        Told { held, finished }
    }

    fn answer(&mut self, code: &str, delete: bool, memory: &mut dyn Memory) -> bool {
        let held = memory.load().ok().and_then(|s| s.held);
        let Some(held) = held.filter(|h| h.code == code) else {
            return false;
        };
        let changes = if delete {
            let confirmed = true;
            vec![Change::Held(Some(Held { confirmed, ..held }))]
        } else {
            let paths = held.items.into_iter().map(|(p, _)| Change::Forget(p));
            paths.chain([Change::Held(None)]).collect()
        };
        memory.save(&changes).is_ok()
    }
}
