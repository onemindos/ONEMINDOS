// SPDX-License-Identifier: Apache-2.0
use onemind_sync_core::{
    brake::{check, Decision::*, Deletion},
    compare::{
        decide,
        Action::{self, *},
        Remembered as R,
        Seen::{self, *},
    },
    conflict::conflict_name,
    path::RelPath,
};
use proptest::prelude::*;
use std::collections::{BTreeMap, BTreeSet};

const WHEN: &str = "2026-12-25 14.03";

#[test]
fn entry_paths() {
    for bad in [
        "",
        "/",
        "/a",
        "a/",
        "a//b",
        "//a///b/",
        ".",
        "..",
        "a/./b",
        "a/..",
        "a/ ",
        "a/\u{3000}",
        "a\\b",
        "a\0",
        "a\n",
        "a\u{7f}",
        "a\u{85}",
        ".onemind-sync",
        ".onemind-sync/kept",
        &"é".repeat(128),
    ] {
        assert!(RelPath::new(bad).is_none(), "{bad:?}");
    }
    for c in [
        '\u{e000}',
        '\u{f8ff}',
        '\u{f0000}',
        '\u{ffffd}',
        '\u{100000}',
        '\u{10fffd}',
    ] {
        assert!(RelPath::new(&format!("a/b{c}")).is_none());
    }
    let full = format!(
        "{}ab",
        format!("{}/", "x".repeat(255)).repeat(15) + &"x".repeat(253) + "/"
    );
    for good in [
        "写真/夏  ",
        "a/.onemind-sync",
        "e\u{301}",
        "a\u{378}",
        &full,
    ] {
        assert_eq!(RelPath::new(good).unwrap().as_str(), good);
    }
    assert_eq!(full.len(), 4096);
    assert!(RelPath::new(&(full + "x")).is_none());
}

#[test]
fn names() {
    let make = |name| conflict_name(name, "Kit/chen \\Mac\0", WHEN, |_| false).unwrap();
    assert_eq!(
        make("report.docx"),
        "report (conflict, Kitchen Mac, 2026-12-25 14.03).docx"
    );
    assert_eq!(
        make(".a.b"),
        ".a.b (conflict, Kitchen Mac, 2026-12-25 14.03)"
    );
    let name = format!("{}.txt", "é".repeat(124) + "雪");
    assert_eq!(name.len(), 255);
    let next = conflict_name(&name, "Kitchen Mac", WHEN, |s| !s.ends_with(" 3.txt")).unwrap();
    assert!(RelPath::new(&next).is_some() && next.ends_with(" 3.txt"));
    let long = conflict_name("a.txt", &"雪".repeat(200), WHEN, |_| false).unwrap();
    assert!(
        RelPath::new(&long).is_some()
            && long.starts_with("a (conflict, 雪")
            && long.ends_with(".txt")
    );
    // No room for the whole ending: the caller parks the file, the ending is never cut.
    assert!(conflict_name(&format!("x.{}", "y".repeat(253)), "x", WHEN, |_| false).is_none());
}

#[test]
fn holds_all_deletions() {
    let file = Deletion {
        content_elsewhere: false,
        missing_from_list_only: false,
    };
    let moved = Deletion {
        content_elsewhere: true,
        ..file
    };
    assert_eq!(check(1000, 90, &[file; 9]), Go);
    assert!(matches!(check(1000, 90, &[file; 10]), Hold(_)));
    assert_eq!(check(41, 0, &[file; 10]), Go);
    assert_eq!(check(40, 0, &[file; 10]), Go);
    assert!(matches!(check(39, 0, &[file; 10]), Hold(_)));
    assert!(matches!(check(2, 0, &[file; 2]), Hold(_)));
    assert_eq!(check(1, 0, &[file]), Go);
    // One at a time is no way around "everything", and half of a small folder is not everything.
    assert!(matches!(check(1, 1, &[file]), Hold(_)));
    assert_eq!(check(5, 4, &[file]), Go);
    assert_eq!(check(0, 100, &[]), Go);
    assert_eq!(check(10000, 0, &[moved; 10000]), Go);
    assert!(matches!(
        check(
            100,
            0,
            &[Deletion {
                missing_from_list_only: true,
                ..file
            }]
        ),
        Hold(_)
    ));
}

/// The order's table, written a second time as a plain list of rows, first match wins.
fn table(old: R, here: Seen, hub: Seen) -> Action {
    let file = |s| matches!(s, File(_));
    let was = |s| match s {
        File(h) => old == R::File(h),
        Folder => old == R::Folder,
        _ => false,
    };
    let rows = [
        (here == Unknown || hub == Unknown, Wait),
        (here == Other || hub == Other, Park),
        (here == hub, Settled),
        (
            here != Absent && hub != Absent && file(here) != file(hub),
            Park,
        ),
        (
            file(here) && file(hub) && was(here),
            Download { replacing: true },
        ),
        (
            file(here) && file(hub) && was(hub),
            Upload { replacing: true },
        ),
        (file(here) && file(hub), KeepBoth),
        (file(hub) && was(hub), DeleteOnHub),
        (file(hub), Download { replacing: false }),
        (file(here) && was(here), SetAsideHere),
        (file(here), Upload { replacing: false }),
        (hub == Folder && was(hub), RemoveEmptyFolderOnHub),
        (hub == Folder, MakeFolderHere),
        (here == Folder && was(here), RemoveEmptyFolderHere),
        (here == Folder, MakeFolderOnHub),
    ];
    rows.iter().find(|row| row.0).unwrap().1
}

#[test]
fn every_combination() {
    let sides = [
        Unknown,
        Other,
        Absent,
        Folder,
        File([1; 32]),
        File([2; 32]),
        File([3; 32]),
    ];
    for old in [R::Nothing, R::Folder, R::File([1; 32])] {
        for a in sides {
            for b in sides {
                let action = decide(old, a, b);
                if old == R::Nothing {
                    assert!(!matches!(
                        action,
                        DeleteOnHub | SetAsideHere | RemoveEmptyFolderHere | RemoveEmptyFolderOnHub
                    ));
                }
                assert_eq!(action, table(old, a, b), "{old:?} {a:?} {b:?}");
                let reverse = match action {
                    Upload { replacing } => Download { replacing },
                    Download { replacing } => Upload { replacing },
                    DeleteOnHub => SetAsideHere,
                    SetAsideHere => DeleteOnHub,
                    MakeFolderHere => MakeFolderOnHub,
                    MakeFolderOnHub => MakeFolderHere,
                    RemoveEmptyFolderHere => RemoveEmptyFolderOnHub,
                    RemoveEmptyFolderOnHub => RemoveEmptyFolderHere,
                    same => same,
                };
                assert_eq!(reverse, decide(old, b, a));
                if [a, b].contains(&Unknown) {
                    assert_eq!(action, Wait);
                } else if [a, b].contains(&Other)
                    || matches!((a, b), (File(_), Folder) | (Folder, File(_)))
                {
                    assert_eq!(action, Park);
                } else {
                    assert_eq!(action == Settled, a == b);
                }
            }
        }
    }
}

/// Only `File` and `Folder` are stored. A path that is not in the map is absent.
type Tree = BTreeMap<String, Seen>;
type Rule = fn(R, Seen, Seen) -> Action;
/// What is remembered, here and on the hub for one leaf. `FOLDER` is an empty folder.
type Row = [Option<u8>; 3];
const FOLDER: u8 = 5;

fn put(tree: &mut Tree, path: &str, node: Seen) -> bool {
    if let Some((dir, _)) = path.rsplit_once('/') {
        tree.entry(dir.to_owned()).or_insert(Folder);
    }
    tree.insert(path.to_owned(), node).is_some()
}

fn get(tree: &Tree, path: &str) -> Seen {
    tree.get(path).copied().unwrap_or(Absent)
}

fn has_children(tree: &Tree, path: &str) -> bool {
    tree.keys().any(|k| k.starts_with(&format!("{path}/")))
}

/// Applies the actions to two in-memory trees until nothing changes, then judges the end
/// against the start. `edit` is written on the hub between the two halves of `KeepBoth`;
/// 0 stands for the remembered content. `forget_first` is the rule under test there.
fn proof(
    dirs: &[[bool; 3]; 3],
    rows: &[Row],
    edit: Option<u8>,
    rule: Rule,
    forget_first: bool,
) -> Result<(), String> {
    let mut start = [Tree::new(), Tree::new(), Tree::new()];
    for (side, tree) in start.iter_mut().enumerate() {
        for (d, present) in dirs.iter().enumerate() {
            if present[side] {
                put(tree, &format!("d{d}"), Folder);
            }
        }
        for (i, row) in rows.iter().enumerate() {
            if let Some(v) = row[side] {
                let node = if v == FOLDER { Folder } else { File([v; 32]) };
                put(tree, &format!("d{}/f{i}", i % 3), node);
            }
        }
    }
    let [mut old, mut here, mut hub] = start.clone();
    let [initial, local, first_remote] = start;
    let mut remote = first_remote.clone(); // what the hub's people left there in the end
    let mut settled = false;
    for _ in 0..5 {
        let before = (old.clone(), here.clone(), hub.clone());
        let paths: BTreeSet<String> = old
            .keys()
            .chain(here.keys())
            .chain(hub.keys())
            .cloned()
            .collect();
        let look = |old: &Tree, here: &Tree, hub: &Tree, p: &str| {
            let remembered = match get(old, p) {
                File(h) => R::File(h),
                Folder => R::Folder,
                _ => R::Nothing,
            };
            rule(remembered, get(here, p), get(hub, p))
        };
        // Copies first, folders before what is in them.
        for p in &paths {
            match look(&old, &here, &hub, p) {
                Settled if get(&here, p) == Absent => {
                    old.remove(p);
                    continue;
                }
                Settled => (),
                Upload { replacing } => assert_eq!(put(&mut hub, p, here[p]), replacing),
                Download { replacing } => assert_eq!(put(&mut here, p, hub[p]), replacing),
                MakeFolderOnHub => assert!(!put(&mut hub, p, Folder)),
                MakeFolderHere => assert!(!put(&mut here, p, Folder)),
                KeepBoth => {
                    if forget_first {
                        old.remove(p);
                    }
                    let (dir, name) = p.rsplit_once('/').unwrap();
                    let taken = |n: &str| {
                        [&old, &here, &hub]
                            .iter()
                            .any(|t| t.contains_key(&format!("{dir}/{n}")))
                    };
                    let new = conflict_name(name, "Mac", WHEN, taken).unwrap();
                    let mine = here.remove(p).unwrap();
                    put(&mut here, &format!("{dir}/{new}"), mine);
                    if let Some(v) = edit {
                        let back = initial.get(p).copied().filter(|n| matches!(n, File(_)));
                        let node = if v == 0 {
                            back.unwrap_or(File([0; 32]))
                        } else {
                            File([v; 32])
                        };
                        put(&mut hub, p, node);
                        put(&mut remote, p, node);
                    }
                    continue;
                }
                _ => continue, // Park, and the deletions below
            }
            old.insert(p.clone(), here[p]);
        }
        // Deletions last, files before their folders. A folder goes only when it is empty.
        for p in paths.iter().rev() {
            let side = match look(&old, &here, &hub, p) {
                DeleteOnHub | RemoveEmptyFolderOnHub => &mut hub,
                SetAsideHere | RemoveEmptyFolderHere => &mut here,
                _ => continue,
            };
            if !has_children(side, p) {
                side.remove(p);
            }
            old.remove(p);
        }
        if before == (old.clone(), here.clone(), hub.clone()) {
            settled = true;
            break;
        }
    }
    if !settled {
        return Err("does not end".into());
    }

    let all: BTreeSet<&String> = local
        .keys()
        .chain(remote.keys())
        .chain(here.keys())
        .chain(hub.keys())
        .collect();
    for p in all {
        let (was, mine, theirs) = (get(&initial, p), get(&local, p), get(&remote, p));
        let end = get(&here, p);
        let is_file = |n| matches!(n, File(_));
        let fail = |why: &str| {
            Err(format!(
                "{p}: {why}: {was:?} {mine:?} {theirs:?} -> {end:?} {:?}",
                get(&hub, p)
            ))
        };
        if (is_file(mine) && theirs == Folder) || (mine == Folder && is_file(theirs)) {
            // Parked: both stay exactly as they were.
            if (end, get(&hub, p)) != (mine, theirs) {
                return fail("a parked path was touched");
            }
            continue;
        }
        if end != get(&hub, p) {
            return fail("the sides differ");
        }
        let copies = format!("{p} (conflict, ");
        for node in [mine, theirs] {
            let kept = |t: &Tree| {
                t.iter()
                    .any(|(k, n)| *n == node && (k == p || k.starts_with(&copies)))
            };
            if is_file(node) && node != was && !(kept(&here) && kept(&hub)) {
                return fail("a changed file is lost");
            }
        }
        // Three different files at the start: a clash, whatever the hub's people did next.
        let clash = is_file(mine)
            && is_file(get(&first_remote, p))
            && mine != get(&first_remote, p)
            && mine != was
            && get(&first_remote, p) != was;
        let expected = match (mine, theirs) {
            (_, b) if clash => b,
            (Absent, Absent) if p.contains(" (conflict, ") => continue, // checked under its own name
            (a, b) if a == b => a,
            (Folder, Absent) | (Absent, Folder) if was == Folder && !has_children(&here, p) => {
                Absent
            }
            (Folder, _) | (_, Folder) => Folder,
            (a, Absent) | (Absent, a) if a == was => Absent,
            (a, Absent) | (Absent, a) => a,
            (a, b) if b == was => a,
            (_, b) => b, // changed on the hub, or on both: the hub's version keeps the name
        };
        // A folder deleted on both sides or on one comes back only to hold a file that was kept.
        if end != expected && !(end == Folder && has_children(&here, p)) {
            return fail("not what the table promises");
        }
    }
    Ok(())
}

/// A row that both sides changed, so that every story has a clash.
const CLASH: Row = [Some(1), Some(2), Some(3)];

proptest! {
    #[test]
    fn never_lost(
        dirs in any::<[[bool; 3]; 3]>(),
        mut rows in prop::collection::vec(prop::array::uniform3(prop::option::of(0..=FOLDER)), 0..16),
        edit in 1u8..8,
    ) {
        rows.push(CLASH);
        for change in [None, Some(edit), Some(0)] {
            prop_assert_eq!(proof(&dirs, &rows, change, decide, true), Ok(()));
        }
    }
}

#[test]
fn the_proof_can_fail() {
    fn newest_wins(r: R, a: Seen, b: Seen) -> Action {
        match decide(r, a, b) {
            KeepBoth => Upload { replacing: true },
            action => action,
        }
    }
    let run = |edit, rule: Rule, forget| proof(&[[false; 3]; 3], &[CLASH], edit, rule, forget);
    assert!(run(None, newest_wins, true)
        .unwrap_err()
        .contains("a changed file is lost"));
    // Without "forget first", an edit back to the remembered content looks like a delete.
    assert!(run(Some(0), decide, false).is_err());
    assert_eq!(run(Some(0), decide, true), Ok(()));
}
