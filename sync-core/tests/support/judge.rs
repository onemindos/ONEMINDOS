// SPDX-License-Identifier: Apache-2.0
//! The judge: what people saved and deleted, against what is there when everything is quiet.

use super::folder::{fold, OWN};
use super::people::clash;
use super::{Answer, Body, Story, Who, World};
use onemind_sync_core::conflict::conflict_name;
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum What {
    /// A save that nobody who had it in front of them changed or deleted is not a normal file
    /// on every machine. The kept folder, the Trash and old versions do not count.
    Lost,
    /// A deleted file is there again, and nobody put it there.
    Returned,
    /// The machines do not end with the same files.
    Apart,
    /// The rounds never come to rest.
    Restless,
    /// A call for the engine's own folder, on another box, or a change after the sign-out.
    OutOfBounds,
}

#[derive(Clone, Debug)]
pub struct Finding {
    pub what: What,
    pub detail: String,
}

/// A person put this content at this path, or took it away.
#[derive(Clone, Debug)]
pub struct Note {
    pub path: String,
    pub bytes: Vec<u8>,
    pub at: i64,
    pub who: Who,
}

#[derive(Debug, Default)]
pub struct Notes {
    /// Every content that was saved, and whether somebody who had it in front of them has
    /// changed or deleted it since.
    pub saves: BTreeMap<Vec<u8>, bool>,
    pub puts: Vec<Note>,
    pub gone: Vec<Note>,
    /// When a computer finished a round that nothing disturbed, with every file on the hub
    /// hashed: from then on it knew what the hub knew.
    pub rounds: Vec<(usize, i64)>,
}

impl Notes {
    fn note(path: &str, bytes: &[u8], at: i64, who: Who) -> Note {
        Note {
            path: path.into(),
            bytes: bytes.into(),
            at,
            who,
        }
    }

    pub fn put(&mut self, path: &str, bytes: &[u8], at: i64, who: Who) {
        self.puts.push(Self::note(path, bytes, at, who));
    }

    pub fn take(&mut self, path: &str, bytes: &[u8], at: i64, who: Who) {
        self.gone.push(Self::note(path, bytes, at, who));
    }

    /// Had the person who took the file away heard of this put by then?
    fn heard_of(&self, put: &Note, gone: &Note) -> bool {
        if put.who == gone.who || put.at > gone.at {
            return put.at <= gone.at;
        }
        // When this machine has gone through that many rounds. The box needs none.
        let after = |who: Who, from: i64, rounds: usize| match who {
            Who::Box => Some(from),
            Who::Computer(i) => {
                let own = self.rounds.iter().filter(|(c, at)| *c == i && *at >= from);
                own.map(|r| r.1).nth(rounds - 1)
            }
        };
        // Sending can take two: after a clash one round renames the file and the next sends it.
        after(put.who, put.at, 2)
            .and_then(|sent| after(gone.who, sent, 1))
            .is_some_and(|heard| heard <= gone.at)
    }
}

fn above(path: &str) -> impl Iterator<Item = &str> {
    let ends = path.match_indices('/').map(|(i, _)| i);
    ends.chain([path.len()]).map(|end| &path[..end])
}

/// Is this the name a clash at `path` gets? A person can rename a conflict copy back to the
/// name it came from. If that clashes again, the engine rightly gives it the same name again.
fn is_copy_of(copy: &str, path: &str) -> bool {
    let name = path.rfind('/').map_or(0, |i| i + 1);
    let dot = path[name..].rfind('.').filter(|i| *i > 0);
    let (stem, ext) = path.split_at(dot.map_or(path.len(), |i| name + i));
    let rest = copy.strip_prefix(stem).and_then(|r| r.strip_suffix(ext));
    rest.is_some_and(|r| r.starts_with(" (conflict, ") && !r.contains('/'))
}

/// May this path differ between the box and this computer for good? Only when it is parked by
/// the design: names this disk sees as one, its own folder, a file against a folder, or a clash
/// that has no free name.
pub fn parked(w: &World, computer: usize, path: &str) -> bool {
    let (hub, disk) = (&w.hub, &w.computers[computer].disk);
    let body = |b: Option<&Body>| b.map(|b| matches!(b, Body::File(_)));
    if disk.folds && fold(path.split('/').next().unwrap()) == OWN {
        return true;
    }
    for part in above(path) {
        let theirs = hub.live.keys().map(String::as_str);
        let mine = disk.nodes.values().map(|n| n.path.as_str());
        if disk.folds && theirs.chain(mine).any(|other| clash(part, other)) {
            return true;
        }
        let here = disk.get(part).map(|n| &n.body);
        let there = hub.get(part).map(|r| &r.body);
        if here == Some(&Body::Other) || there == Some(&Body::Other) {
            return true;
        }
        if let (Some(a), Some(b)) = (body(here), body(there)) {
            if a != b {
                return true;
            }
        }
    }
    let name = path.rsplit('/').next().unwrap();
    let both = disk.get(path).is_some() && hub.get(path).is_some();
    both && conflict_name(name, "x", "2027-01-15 08.00", |_| false).is_none()
}

pub fn judge(w: &World, story: &Story, ended: bool) -> Vec<Finding> {
    let mut found = w.findings.clone();
    let mut find = |what, detail| found.push(Finding { what, detail });
    if !ended {
        find(What::Restless, "still changing after 40 rounds".into());
    }
    let waits = story.answer == Answer::Wait && w.computers.iter().any(|c| c.memory.held.is_some());
    let machines = [Who::Box, Who::Computer(0), Who::Computer(1)];
    let trees = machines.map(|m| w.tree(m).into_iter().collect::<BTreeMap<String, Body>>());
    let show = |bytes: &[u8]| String::from_utf8_lossy(bytes).into_owned();

    let mut by_content: BTreeMap<&[u8], [Vec<&String>; 3]> = BTreeMap::new();
    for (at, tree) in trees.iter().enumerate() {
        for (path, body) in tree {
            if let Body::File(bytes) = body {
                by_content.entry(bytes).or_default()[at].push(path);
            }
        }
    }
    let none: [Vec<&String>; 3] = Default::default();
    for bytes in w.notes.saves.iter().filter(|s| !*s.1).map(|s| s.0) {
        let places = by_content.get(bytes.as_slice()).unwrap_or(&none);
        let everywhere: Vec<&&String> = places.iter().flatten().collect();
        let excused = |at: usize| {
            let side = |c: usize| everywhere.iter().any(|p| parked(w, c, p));
            // What waits on the way to the box, or is parked there, cannot reach the others.
            match at {
                0 => side(0) || side(1),
                _ => side(at - 1) || (places[0].is_empty() && side(2 - at)),
            }
        };
        for at in 0..3 {
            let nowhere = everywhere.is_empty();
            if places[at].is_empty() && (nowhere || !(waits || excused(at))) {
                let detail = format!("{:?} is not on {:?}: {places:?}", show(bytes), machines[at]);
                find(What::Lost, detail);
            }
        }
    }

    if !waits {
        for i in 0..2 {
            let mut all: Vec<&String> = trees[0].keys().chain(trees[i + 1].keys()).collect();
            all.dedup();
            for path in all {
                let (hub, here) = (trees[0].get(path), trees[i + 1].get(path));
                if hub != here && !parked(w, i, path) {
                    let detail = format!("{path:?}: box {hub:?}, computer {i} {here:?}");
                    find(What::Apart, detail);
                }
            }
        }
    }

    if !waits && !story.returns {
        let mut puts: BTreeMap<&[u8], Vec<&Note>> = BTreeMap::new();
        for put in &w.notes.puts {
            puts.entry(&put.bytes).or_default().push(put);
        }
        for gone in &w.notes.gone {
            let again = trees
                .iter()
                .any(|t| t.get(&gone.path) == Some(&Body::File(gone.bytes.clone())));
            let puts = puts.get(gone.bytes.as_slice()).into_iter().flatten();
            let there: Vec<_> = puts
                .filter(|p| p.path == gone.path || is_copy_of(&gone.path, &p.path))
                .collect();
            // Whoever deletes a file that was put there once had that one in front of them.
            let twice = there.iter().filter(|p| p.at < gone.at).count() > 1;
            let still_at = |path: &str| {
                let file = Body::File(gone.bytes.clone());
                trees.iter().any(|t| t.get(path) == Some(&file))
            };
            let put_back = there.iter().any(|p| {
                if p.at < gone.at {
                    twice && !w.notes.heard_of(p, gone)
                } else {
                    // Renamed back to the old name: only a second clash moves it away again,
                    // and then something else is at that name.
                    p.path == gone.path || !still_at(&p.path)
                }
            });
            if again && !put_back {
                let detail = format!("{:?} with {:?}", gone.path, show(&gone.bytes));
                find(What::Returned, detail);
            }
        }
    }
    found
}
