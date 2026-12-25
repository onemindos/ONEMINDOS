// SPDX-License-Identifier: Apache-2.0
//! The people: what they do to files, on a computer or on the box, and what they had in front
//! of them when they did it. Every save has content of its own.

use super::folder::fold;
use super::{parent, Act, Answer, Body, Event, Story, Who, World};
use proptest::prelude::*;

/// Numbers pick one of what is there at that moment, so every act fits every story.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Do {
    /// Saves a new file. If the name is in use there, that file is changed.
    New {
        folder: usize,
        name: usize,
    },
    Change {
        file: usize,
    },
    /// Changes a file without changing its size, and puts the old time back.
    Quiet {
        file: usize,
    },
    Delete {
        file: usize,
    },
    DeleteFolder {
        folder: usize,
    },
    Rename {
        file: usize,
        folder: usize,
        name: usize,
    },
    MoveFolder {
        folder: usize,
        name: usize,
    },
    MakeFolder {
        folder: usize,
        name: usize,
    },
    /// The same content is saved under the same name on both computers.
    Same {
        name: usize,
    },
    /// A named path, for the stories that need one.
    SaveAt(String),
    MakeFolderAt(String),
    /// A second file with the same content.
    CopyTo(String, String),
    /// Saves this many files in one folder.
    Many(usize, String),
}

const FILES: [&str; 4] = ["a.txt", "b.txt", "photo.jpg", ".hidden"];
const FOLDERS: [&str; 3] = ["x", "y", "z"];

fn join(folder: &str, name: &str) -> String {
    if folder.is_empty() {
        name.into()
    } else {
        format!("{folder}/{name}")
    }
}

impl World {
    /// Everything at one place, by path.
    pub fn tree(&self, at: Who) -> Vec<(String, Body)> {
        let mut all: Vec<(String, Body)> = match at {
            Who::Box => {
                let rows = self.hub.live.iter();
                rows.map(|(p, id)| (p.clone(), self.hub.rows[id].body.clone()))
                    .collect()
            }
            Who::Computer(i) => {
                let nodes = self.computers[i].disk.nodes.values();
                nodes.map(|n| (n.path.clone(), n.body.clone())).collect()
            }
        };
        all.sort_by(|a, b| a.0.cmp(&b.0));
        all
    }

    pub fn files(&self, at: Who) -> Vec<String> {
        let all = self.tree(at).into_iter();
        all.filter(|(_, body)| matches!(body, Body::File(_)))
            .map(|(p, _)| p)
            .collect()
    }

    fn folders(&self, at: Who) -> Vec<String> {
        let all = self.tree(at).into_iter();
        all.filter(|(_, body)| *body == Body::Folder)
            .map(|(p, _)| p)
            .collect()
    }

    pub fn content(&self, at: Who, path: &str) -> Option<Vec<u8>> {
        let body = match at {
            Who::Box => self.hub.get(path).map(|r| &r.body),
            Who::Computer(i) => self.computers[i].disk.get(path).map(|n| &n.body),
        };
        match body {
            Some(Body::File(bytes)) => Some(bytes.clone()),
            _ => None,
        }
    }

    fn there(&self, at: Who, path: &str) -> bool {
        match at {
            Who::Box => self.hub.get(path).is_some(),
            Who::Computer(i) => self.computers[i].disk.get(path).is_some(),
        }
    }

    /// All saves have the same size, so size alone never tells them apart.
    fn fresh(&mut self) -> Vec<u8> {
        self.saves += 1;
        let bytes = format!("save {:08}", self.saves).into_bytes();
        self.notes.saves.insert(bytes.clone(), false);
        bytes
    }

    fn write(&mut self, at: Who, path: &str, bytes: Vec<u8>, quiet: bool) {
        let now = self.time(at);
        if let Some(old) = self.content(at, path) {
            self.notes.saves.insert(old, true);
        }
        self.notes.put(path, &bytes, self.now, at);
        match at {
            // The hub hashes a big file later. `quiet` stands for that here.
            Who::Box => drop(self.hub.put(path, Body::File(bytes), !quiet)),
            Who::Computer(i) if self.there(at, path) => {
                self.computers[i].disk.save(path, bytes, now, quiet)
            }
            Who::Computer(i) => self.computers[i].disk.add(path, Body::File(bytes), now),
        }
    }

    fn delete(&mut self, at: Who, path: &str) {
        self.time(at);
        let inside = format!("{path}/");
        for file in self.files(at) {
            if file == path || file.starts_with(&inside) {
                let bytes = self.content(at, &file).unwrap();
                self.notes.saves.insert(bytes.clone(), true);
                self.notes.take(&file, &bytes, self.now, at);
            }
        }
        match at {
            Who::Box => self.hub.remove(path),
            Who::Computer(i) => self.computers[i].disk.remove(path),
        }
    }

    pub fn rename(&mut self, at: Who, from: &str, to: &str) {
        let now = self.time(at);
        let inside = format!("{from}/");
        for file in self.files(at) {
            if file == from || file.starts_with(&inside) {
                let bytes = self.content(at, &file).unwrap();
                self.notes.take(&file, &bytes, self.now, at);
                let new = format!("{to}{}", &file[from.len()..]);
                self.notes.put(&new, &bytes, self.now, at);
            }
        }
        match at {
            Who::Box => self.hub.rename(from, to),
            Who::Computer(i) => self.computers[i].disk.rename(from, to, now),
        }
    }

    fn make_folder(&mut self, at: Who, path: &str) {
        let now = self.time(at);
        match at {
            Who::Box => drop(self.hub.put(path, Body::Folder, true)),
            Who::Computer(i) => self.computers[i].disk.add(path, Body::Folder, now),
        }
    }

    pub fn person(&mut self, at: Who, act: &Do) {
        let pick =
            |from: Vec<String>, n: usize| (!from.is_empty()).then(|| from[n % from.len()].clone());
        let files = self.files(at);
        let folders = self.folders(at);
        // The top, and folders that are not too deep.
        let mut places = vec![String::new()];
        places.extend(
            folders
                .iter()
                .filter(|p| p.matches('/').count() < 2)
                .cloned(),
        );
        let place = |n: usize| places[n % places.len()].clone();
        match act {
            Do::New { folder, name } => {
                let path = join(&place(*folder), FILES[name % FILES.len()]);
                if !folders.contains(&path) {
                    let bytes = self.fresh();
                    self.write(at, &path, bytes, false);
                }
            }
            Do::Change { file } | Do::Quiet { file } => {
                if let Some(path) = pick(files, *file) {
                    let bytes = self.fresh();
                    self.write(at, &path, bytes, matches!(act, Do::Quiet { .. }));
                }
            }
            Do::Delete { file } => {
                if let Some(path) = pick(files, *file) {
                    self.delete(at, &path);
                }
            }
            Do::DeleteFolder { folder } => {
                if let Some(path) = pick(folders, *folder) {
                    self.delete(at, &path);
                }
            }
            Do::Rename { file, folder, name } => {
                if let Some(from) = pick(files, *file) {
                    let to = join(&place(*folder), FILES[name % FILES.len()]);
                    if !self.there(at, &to) {
                        self.rename(at, &from, &to);
                    }
                }
            }
            Do::MoveFolder { folder, name } => {
                if let Some(from) = pick(folders, *folder) {
                    let to = FOLDERS[name % FOLDERS.len()];
                    if !self.there(at, to) {
                        self.rename(at, &from, to);
                    }
                }
            }
            Do::MakeFolder { folder, name } => {
                let path = join(&place(*folder), FOLDERS[name % FOLDERS.len()]);
                if !self.there(at, &path) {
                    self.make_folder(at, &path);
                }
            }
            Do::Same { name } => {
                let path = FILES[name % FILES.len()];
                let both = [Who::Computer(0), Who::Computer(1)];
                if both.iter().all(|who| !self.there(*who, path)) {
                    let bytes = self.fresh();
                    for who in both {
                        self.write(who, path, bytes.clone(), false);
                    }
                }
            }
            Do::SaveAt(path) => {
                let bytes = self.fresh();
                self.write(at, path, bytes, false);
            }
            Do::MakeFolderAt(path) => self.make_folder(at, path),
            Do::CopyTo(from, to) => {
                if let Some(bytes) = self.content(at, from) {
                    self.write(at, to, bytes, false);
                }
            }
            Do::Many(count, folder) => {
                self.make_folder(at, folder);
                for n in 0..*count {
                    let bytes = self.fresh();
                    self.write(at, &format!("{folder}/{n:05}"), bytes, false);
                }
            }
        }
    }

    /// After the box lost files by itself: what no computer has either cannot be asked of the
    /// engine.
    pub fn forgive_only_on_box(&mut self) {
        let mut left = vec![];
        for at in [Who::Box, Who::Computer(0), Who::Computer(1)] {
            left.extend(self.files(at).iter().filter_map(|p| self.content(at, p)));
        }
        for (bytes, let_go) in &mut self.notes.saves {
            *let_go |= !left.contains(bytes);
        }
    }
}

/// Do two different paths look like one to a disk that ignores capitals?
pub fn clash(a: &str, b: &str) -> bool {
    a != b && fold(a) == fold(b) && parent(a).is_some() == parent(b).is_some()
}

fn an_act() -> impl Strategy<Value = Do> {
    let n = 0usize..12;
    prop_oneof![
        5 => (n.clone(), n.clone()).prop_map(|(folder, name)| Do::New { folder, name }),
        4 => n.clone().prop_map(|file| Do::Change { file }),
        2 => n.clone().prop_map(|file| Do::Quiet { file }),
        3 => n.clone().prop_map(|file| Do::Delete { file }),
        1 => n.clone().prop_map(|folder| Do::DeleteFolder { folder }),
        2 => (n.clone(), n.clone(), n.clone())
            .prop_map(|(file, folder, name)| Do::Rename { file, folder, name }),
        1 => (n.clone(), n.clone()).prop_map(|(folder, name)| Do::MoveFolder { folder, name }),
        2 => (n.clone(), n.clone()).prop_map(|(folder, name)| Do::MakeFolder { folder, name }),
        1 => n.prop_map(|name| Do::Same { name }),
    ]
}

/// Random stories: two computers, somebody at the box, and edits between any two calls.
pub fn stories() -> impl Strategy<Value = Story> {
    let who = prop_oneof![Just(Who::Box), (0usize..2).prop_map(Who::Computer)];
    let person = (who.clone(), an_act()).prop_map(|(who, act)| Act::Person(who, act));
    let event = prop_oneof![
        (who, an_act()).prop_map(|(who, act)| Event::Person(who, act)),
        an_act().prop_map(Event::LastInstant),
    ];
    let act = prop_oneof![
        8 => person,
        5 => (0usize..2).prop_map(Act::Round),
        3 => (0usize..2, 0usize..40, event).prop_map(|(i, at, event)| Act::During(i, at, event)),
        1 => (0usize..2).prop_map(Act::Offline),
        1 => (0usize..2).prop_map(Act::Online),
        1 => Just(Act::HubReads),
    ];
    let answer = prop_oneof![
        Just(Answer::Delete),
        Just(Answer::BringBack),
        Just(Answer::Wait)
    ];
    (any::<bool>(), answer, prop::collection::vec(act, 1..25)).prop_map(|(folds, answer, acts)| {
        Story {
            folds,
            answer,
            returns: false,
            skew: 0,
            acts,
        }
    })
}
