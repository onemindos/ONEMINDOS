// SPDX-License-Identifier: Apache-2.0
//! One list of checks for each interface. The pretend versions pass it here, and the real ones
//! must pass the same list (WO-35, WO-36, WO-37). Each needs something fresh and empty.

use super::memory::apply;
use onemind_sync_core::compare::{Action, Hash, Remembered};
use onemind_sync_core::path::RelPath;
use onemind_sync_core::world::*;
use std::io::{self, Read};

fn at(path: &str) -> RelPath {
    RelPath::new(path).unwrap()
}

/// Content that breaks off after a few bytes.
struct Broken(usize);

impl Read for Broken {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        if self.0 == 0 || buf.is_empty() {
            return Err(io::Error::other("broken off"));
        }
        self.0 -= 1;
        buf[0] = b'x';
        Ok(1)
    }
}

fn all(mut from: impl Read) -> io::Result<Vec<u8>> {
    let mut bytes = vec![];
    from.read_to_end(&mut bytes).map(|_| bytes)
}

// ---- the hub ----

struct HubCheck<'a> {
    hub: &'a mut dyn Hub,
    hash: fn(&[u8]) -> Hash,
}

impl HubCheck<'_> {
    fn commit(
        &mut self,
        path: &str,
        seen: Option<Version>,
        bytes: &[u8],
    ) -> Result<Version, HubError> {
        let hash = (self.hash)(bytes);
        let content = Outgoing {
            size: bytes.len() as u64,
            hash,
            bytes: &mut &bytes[..],
        };
        let landed = self.hub.commit(&at(path), seen, content)?;
        Ok(Version {
            revision: landed.revision,
            hash: Some(hash),
        })
    }

    fn content(&mut self, path: &str) -> Vec<u8> {
        all(self.hub.read(&at(path)).unwrap()).unwrap()
    }

    /// Everything since the cursor, and the next cursor.
    fn list(&mut self, from: Option<&str>) -> (Vec<HubEntry>, String) {
        let mut cursor = from.map(String::from);
        let mut entries = vec![];
        loop {
            let page = self.hub.changes(cursor.as_deref()).unwrap();
            let revisions: Vec<u64> = page.entries.iter().map(|e| e.revision).collect();
            assert!(revisions.is_sorted(), "a page is in the order of revisions");
            entries.extend(page.entries);
            cursor = Some(page.cursor);
            if !page.more {
                return (entries, cursor.unwrap());
            }
        }
    }
}

/// `outside` saves a file on the box without the engine, as Samba does.
pub fn hub(hub: &mut dyn Hub, hash: fn(&[u8]) -> Hash, outside: &mut dyn FnMut(&str, &[u8])) {
    let mut c = HubCheck { hub, hash };
    let id = c.hub.identity().unwrap();
    assert_eq!(c.hub.identity().unwrap(), id);
    let (entries, start) = c.list(None);
    assert_eq!(entries, []);

    // A new file. "Nothing is there" is true once.
    let one = c.commit("a", None, b"one").unwrap();
    assert_eq!(c.commit("a", None, b"two"), Err(HubError::Stale));
    assert_eq!(c.content("a"), b"one");

    // Replace what was seen, and only that.
    let two = c.commit("a", Some(one), b"two").unwrap();
    assert!(two.revision > one.revision);
    let wrong_hash = Version {
        hash: one.hash,
        ..two
    };
    let wrong_revision = Version {
        revision: one.revision,
        ..two
    };
    for seen in [None, Some(one), Some(wrong_hash), Some(wrong_revision)] {
        assert_eq!(c.commit("a", seen, b"three"), Err(HubError::Stale));
    }
    for seen in [one, wrong_hash, wrong_revision] {
        assert_eq!(c.hub.delete(&at("a"), seen), Err(HubError::Stale));
    }
    assert_eq!(c.content("a"), b"two");

    // Content that breaks off, or is not what it says it is, changes nothing.
    let good = (c.hash)(b"xxx");
    let mut broken = Broken(3);
    let content = Outgoing {
        size: 3,
        hash: good,
        bytes: &mut broken,
    };
    let answer = c.hub.commit(&at("a"), Some(two), content);
    assert_eq!(answer, Err(HubError::BadContent));
    for (size, bytes) in [(3, &b"xxy"[..]), (4, &b"xxx"[..])] {
        let content = Outgoing {
            size,
            hash: good,
            bytes: &mut &bytes[..],
        };
        let answer = c.hub.commit(&at("a"), Some(two), content);
        assert_eq!(answer, Err(HubError::BadContent));
    }
    assert_eq!(c.content("a"), b"two");

    // Folders.
    c.hub.make_folder(&at("d")).unwrap();
    assert_eq!(c.hub.make_folder(&at("d")), Err(HubError::Stale));
    assert_eq!(c.hub.make_folder(&at("a")), Err(HubError::Stale));
    assert!(c.commit("d", None, b"x").is_err());
    assert!(c.commit("none/a", None, b"x").is_err());
    assert!(c.hub.make_folder(&at("none/d")).is_err());
    assert!(c.hub.read(&at("none")).is_err());
    let inner = c.commit("d/in", None, b"inner").unwrap();

    // The list: each entry once, at its latest state, with what the calls said.
    let (entries, seen) = c.list(Some(&start));
    let mut names: Vec<&str> = entries
        .iter()
        .map(|e| e.path.as_ref().unwrap().as_str())
        .collect();
    names.sort_unstable();
    assert_eq!(names, ["a", "d", "d/in"]);
    let find = |entries: &[HubEntry], name: &str| {
        let mut found = entries.iter().filter(|e| e.path == Ok(at(name)));
        found.next().unwrap().clone()
    };
    let a = find(&entries, "a");
    assert_eq!((a.revision, a.deleted), (two.revision, false));
    assert_eq!(
        a.kind,
        HubKind::File {
            size: 3,
            hash: two.hash
        }
    );
    let d = find(&entries, "d");
    assert_eq!(d.kind, HubKind::Folder);
    assert_eq!(c.list(Some(&seen)).0, []);

    // An edit made on the box itself, between the look and the change.
    outside("a", b"six");
    assert_eq!(c.commit("a", Some(two), b"mine"), Err(HubError::Stale));
    assert_eq!(c.hub.delete(&at("a"), two), Err(HubError::Stale));
    assert_eq!(c.content("a"), b"six");
    let (entries, seen) = c.list(Some(&seen));
    let newer = find(&entries, "a");
    assert!(newer.id == a.id && newer.revision > a.revision);

    // Deleting. A folder never takes anything with it.
    let folder = Version {
        revision: d.revision,
        hash: None,
    };
    assert_eq!(c.hub.delete(&at("d"), folder), Err(HubError::NotEmpty));
    c.hub.delete(&at("d/in"), inner).unwrap();
    assert_eq!(c.hub.delete(&at("d/in"), inner), Err(HubError::Stale));
    c.hub.delete(&at("d"), folder).unwrap();
    let (entries, _) = c.list(Some(&seen));
    assert!(entries.len() == 2 && entries.iter().all(|e| e.deleted));
    assert!(entries.iter().any(|e| e.id == d.id));

    // A full list leaves deletions out.
    let (entries, _) = c.list(None);
    let live: Vec<&HubEntry> = entries.iter().filter(|e| !e.deleted).collect();
    assert!(live.len() == 1 && live[0].id == a.id);
}

// ---- the folder ----

/// What a person can do in the folder under test.
pub trait Hands {
    /// Saves into the file that is there, or a new one.
    fn save(&mut self, path: &str, bytes: &[u8]);
    /// Waits until a change is more than two seconds old.
    fn wait(&mut self);
    /// Is this content in the kept folder?
    fn kept(&mut self, bytes: &[u8]) -> bool;
}

fn entry(folder: &mut dyn Folder, path: &str) -> Option<Entry> {
    let scan = folder.scan(&Known::new()).unwrap();
    scan.entries.into_iter().find(|e| e.path == at(path))
}

fn stamp(folder: &mut dyn Folder, path: &str) -> Stamp {
    entry(folder, path).unwrap().stamp
}

fn content(folder: &mut dyn Folder, path: &str) -> Vec<u8> {
    let stamp = stamp(folder, path);
    all(folder.read(&at(path), stamp).unwrap()).unwrap()
}

pub fn folder(f: &mut dyn Folder, hands: &mut dyn Hands) {
    assert_eq!(f.scan(&Known::new()).unwrap(), Scan::default());

    // Staged content is not in the folder until it is placed.
    let staged = f.stage(&mut &b"one"[..]).unwrap();
    let one = staged.hash;
    assert_eq!(staged.size, 3);
    assert_eq!(f.scan(&Known::new()).unwrap(), Scan::default());
    let Ok(Done::Yes(Some(placed))) = f.place(staged, &at("a"), None) else {
        panic!("a free name")
    };
    let a = entry(f, "a").unwrap();
    assert_eq!((a.stamp, a.kind), (placed, Kind::File(Some(one))));
    assert_eq!(
        f.stage(&mut Broken(3)).unwrap_err(),
        FolderError::BadContent
    );

    // Nothing lands on a file that was not expected.
    let staged = f.stage(&mut &b"two"[..]).unwrap();
    assert_eq!(f.place(staged, &at("a"), None), Err(FolderError::Changed));
    assert_eq!(content(f, "a"), b"one");

    // Replacing the one that was seen: the old one is kept.
    let staged = f.stage(&mut &b"two"[..]).unwrap();
    f.place(staged, &at("a"), Some(placed)).unwrap();
    assert_eq!(content(f, "a"), b"two");
    assert!(hands.kept(b"one"));

    // A person saves after the look, with the same size: every changing call notices.
    let seen = stamp(f, "a");
    hands.save("a", b"six");
    assert_ne!(stamp(f, "a"), seen);
    let staged = f.stage(&mut &b"no!"[..]).unwrap();
    assert_eq!(
        f.place(staged, &at("a"), Some(seen)),
        Err(FolderError::Changed)
    );
    assert_eq!(f.set_aside(&at("a"), seen), Err(FolderError::Changed));
    assert_eq!(
        f.rename_free(&at("a"), seen, &at("b")),
        Err(FolderError::Changed)
    );
    assert!(f.read(&at("a"), seen).is_err());
    assert_eq!(content(f, "a"), b"six");

    // What a scan was told about an older stamp is not believed.
    let known = Known::from([(at("a"), (seen, one))]);
    let scan = f.scan(&known).unwrap();
    assert_ne!(scan.entries[0].kind, Kind::File(Some(one)));

    // A stamp can be trusted only after a while.
    assert!(!entry(f, "a").unwrap().settled);
    hands.wait();
    assert!(entry(f, "a").unwrap().settled);

    // An edit while the file is read: the reader fails, it does not end.
    let seen = stamp(f, "a");
    let mut reader = f.read(&at("a"), seen).unwrap();
    let mut first = [0; 1];
    reader.read_exact(&mut first).unwrap();
    hands.save("a", b"ten");
    assert!(all(reader).is_err());

    // Renaming never lands on a name in use, and keeps the content.
    hands.save("b", b"bee");
    let seen = stamp(f, "a");
    assert_eq!(
        f.rename_free(&at("a"), seen, &at("b")),
        Err(FolderError::Taken)
    );
    let moved = f.rename_free(&at("a"), seen, &at("c")).unwrap();
    assert_eq!(stamp(f, "c"), moved);
    assert_eq!(content(f, "c"), b"ten");
    assert_eq!(content(f, "b"), b"bee");
    assert!(entry(f, "a").is_none());

    // Folders.
    f.make_folder(&at("d")).unwrap();
    assert_eq!(f.make_folder(&at("d")), Err(FolderError::Taken));
    assert_eq!(f.make_folder(&at("b")), Err(FolderError::Taken));
    assert_eq!(f.make_folder(&at("none/d")), Err(FolderError::Changed));
    let staged = f.stage(&mut &b"in"[..]).unwrap();
    f.place(staged, &at("d/in"), None).unwrap();
    let staged = f.stage(&mut &b"in"[..]).unwrap();
    assert_eq!(
        f.place(staged, &at("none/in"), None),
        Err(FolderError::Changed)
    );
    assert_eq!(f.remove_empty_folder(&at("d")), Err(FolderError::NotEmpty));
    assert_eq!(f.remove_empty_folder(&at("b")), Err(FolderError::Changed));
    let scan = f.scan(&Known::new()).unwrap();
    let place = |name| {
        scan.entries
            .iter()
            .position(|e| e.path == at(name))
            .unwrap()
    };
    assert!(
        place("d") < place("d/in"),
        "folders come before what is in them"
    );

    // Setting aside.
    let seen = stamp(f, "d/in");
    assert_eq!(f.set_aside(&at("d/in"), seen), Ok(Done::Yes(None)));
    assert!(entry(f, "d/in").is_none() && hands.kept(b"in"));
    f.remove_empty_folder(&at("d")).unwrap();
    assert!(entry(f, "d").is_none());

    // Names, and the engine's own folder in every spelling this disk takes for it.
    assert!(f.same_name("a", "a").unwrap() && !f.same_name("a", "b").unwrap());
    if f.same_name(".onemind-sync", ".ONEMIND-SYNC").unwrap() {
        let own = at(".ONEMIND-SYNC/f");
        assert!(matches!(f.make_folder(&own), Err(FolderError::Refused(_))));
        let staged = f.stage(&mut &b"in"[..]).unwrap();
        assert!(matches!(
            f.place(staged, &own, None),
            Err(FolderError::Refused(_))
        ));
        let seen = stamp(f, "b");
        let answer = f.rename_free(&at("b"), seen, &own);
        assert!(matches!(answer, Err(FolderError::Refused(_))));
    }
}

// ---- the memory ----

/// `open` closes the memory before and opens the same one again.
pub fn memory(open: &mut dyn FnMut() -> Box<dyn Memory>) {
    let mut memory = open();
    assert_eq!(memory.load().unwrap(), State::default());
    let hash = Some([7; 32]);
    let entry = |id: &str, path| HubEntry {
        id: id.into(),
        path,
        revision: 5,
        kind: HubKind::File { size: 3, hash },
        deleted: false,
    };
    let past = |had, stamp| Past { had, stamp };
    let stamp = Stamp {
        file_id: u64::MAX,
        size: 3,
        modified: -1,
        changed: i64::MAX,
    };
    let held = Held {
        code: "code".into(),
        items: vec![
            (at("a"), Action::DeleteOnHub),
            (at("d"), Action::RemoveEmptyFolderHere),
        ],
        confirmed: true,
    };
    let saves = [
        vec![
            Change::Box("box".into()),
            Change::Remember(at("a"), past(Remembered::File([1; 32]), Some(stamp))),
            Change::Remember(at("d/é"), past(Remembered::File([2; 32]), None)),
            Change::Remember(at("d"), past(Remembered::Folder, None)),
            Change::Heard(Heard {
                entry: entry("1", Ok(at("a"))),
                missing: false,
            }),
            Change::Heard(Heard {
                entry: entry("2", Err("bad\u{85}".into())),
                missing: true,
            }),
            Change::Listed {
                cursor: Some("next".into()),
                revision: 5,
            },
            Change::FullListAt(9),
        ],
        vec![
            Change::Begin(at("a"), Action::KeepBoth),
            Change::Begin(at("d"), Action::Upload { replacing: true }),
            Change::Deleted(1),
            Change::Deleted(2),
            Change::Deleted(2),
            Change::Held(Some(held)),
        ],
        vec![],
        vec![
            // In this order: the last word on a path counts.
            Change::Forget(at("a")),
            Change::Remember(at("a"), past(Remembered::Folder, None)),
            Change::Remember(at("d"), past(Remembered::Folder, None)),
            Change::Forget(at("d")),
            Change::End(at("a")),
            Change::DeletionsSince(2),
            Change::DropHeard("1".into()),
            Change::Listed {
                cursor: None,
                revision: 6,
            },
            Change::Held(None),
        ],
    ];
    let mut expected = State::default();
    for changes in &saves {
        memory.save(changes).unwrap();
        changes.iter().for_each(|c| apply(&mut expected, c));
        assert_eq!(memory.load().unwrap(), expected);
        drop(memory);
        memory = open();
        assert_eq!(memory.load().unwrap(), expected, "after opening it again");
    }
}
