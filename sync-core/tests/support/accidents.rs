// SPDX-License-Identifier: Apache-2.0
//! The named accidents: fixed stories that take any engine. Each panics with the shortest
//! story if the judge finds something. `ALL` is the whole list.

use super::people::Do;
use super::{must_hold, Act, Answer, Event, Make, Play, Story, Who, SECOND};

const ONE: Who = Who::Computer(0);
const TWO: Who = Who::Computer(1);

pub type Accident = (&'static str, fn(Make));

pub const ALL: [Accident; 22] = [
    ("a crash at every call", crash),
    ("the network lost at every call", network),
    (
        "the answer to a commit lost although it landed",
        lost_answer,
    ),
    ("an edit at every call and in the last instant", edits),
    ("a clock a day ahead or behind", clocks),
    ("two edits of one size in the same second", same_second),
    ("10,000 files renamed", many_renamed),
    ("names that differ in capitals or in an accent", spelling),
    ("the engine's own folder in capitals", own_folder),
    ("a clash on a 255-byte name", long_names),
    ("the box's disk full", hub_full),
    ("a folder that cannot be read", unread),
    ("the folder's disk missing at start", disk_gone),
    ("the memory lost", memory_lost),
    ("the box's disk missing", hub_emptied),
    (
        "the box's disk missing, every file twice",
        hub_emptied_twins,
    ),
    ("an older backup, behind", restored_behind),
    ("an older backup, ahead", restored_ahead),
    ("offline for longer than deletions are kept", pruned),
    ("the sign-in revoked at every call", signed_out),
    ("another box answers", another_box),
    ("a file against a folder", file_and_folder),
];

fn save(who: Who, path: &str) -> Act {
    Act::Person(who, Do::SaveAt(path.into()))
}

fn folder(who: Who, path: &str) -> Act {
    Act::Person(who, Do::MakeFolderAt(path.into()))
}

fn in_step() -> Vec<Act> {
    vec![Act::Round(0), Act::Round(1), Act::Round(0)]
}

fn story(parts: &[Vec<Act>]) -> Story {
    Story::new(parts.concat())
}

/// Everybody has the same files, and then one thing of each kind happens on both sides.
/// The next round of the first computer has every kind of step in it.
fn busy() -> Vec<Act> {
    let mut acts: Vec<Act> = vec![folder(ONE, "x"), folder(ONE, "y")];
    for name in [
        "clash",
        "down",
        "gone here",
        "gone there",
        "same",
        "up",
        "x/in",
        "y/in",
    ] {
        acts.push(save(ONE, name));
    }
    acts.extend(in_step());
    let gone = |who, file| Act::Person(who, Do::Delete { file });
    acts.extend([
        gone(ONE, 2),
        gone(Who::Box, 3),
        save(ONE, "clash"),
        save(Who::Box, "clash"),
        save(Who::Box, "down"),
        save(ONE, "up"),
        save(ONE, "new here"),
        save(Who::Box, "new there"),
        folder(ONE, "z"),
        folder(Who::Box, "w"),
        save(Who::Box, "w/deep"),
        Act::Person(ONE, Do::DeleteFolder { folder: 0 }),
        Act::Person(Who::Box, Do::DeleteFolder { folder: 2 }),
    ]);
    acts
}

/// The judge sees only the end, when a file that was wrongly deleted may have been sent again. So
/// this looks in the middle: after these acts the box and the second computer, which can both be
/// reached, have exactly these files.
fn still_there(acts: &[Act], files: &[&str], make: Make) {
    let mut play = Play::new(false, make);
    acts.iter().for_each(|act| play.act(act));
    for who in [Who::Box, TWO] {
        let there = play.world.borrow().files(who);
        assert_eq!(there, files, "{who:?} does not have its files, {acts:#?}");
    }
}

/// Plays the story once for every call of its last round, with this event at that call.
fn at_every_call(before: &[Act], event: Event, after: &[Act], make: Make) {
    for at in 0.. {
        let mut play = Play::new(false, make);
        before.iter().for_each(|act| play.act(act));
        play.act(&Act::During(0, at, event.clone()));
        if at > 0 && play.world.borrow().calls <= at {
            return; // the round ended before that call
        }
        let last = vec![Act::During(0, at, event.clone())];
        must_hold(&story(&[before.to_vec(), last, after.to_vec()]), make);
    }
}

pub fn crash(make: Make) {
    at_every_call(&busy(), Event::CrashBefore, &[], make);
    at_every_call(&busy(), Event::CrashAfter, &[], make);
}

pub fn network(make: Make) {
    at_every_call(&busy(), Event::NetBefore, &[], make);
    at_every_call(&busy(), Event::NetAfter, &[], make);
}

pub fn lost_answer(make: Make) {
    // Somebody changes the file on the box before the engine asks again.
    let before = [
        vec![save(ONE, "a"), save(ONE, "b")],
        in_step(),
        vec![save(ONE, "a")],
    ];
    let after = [save(Who::Box, "a"), Act::Round(1), Act::Round(0)];
    at_every_call(&before.concat(), Event::NetAfter, &after, make);
}

pub fn edits(make: Make) {
    for path in ["clash", "down", "gone there", "up", "same"] {
        let edit = Do::SaveAt(path.into());
        for event in [
            Event::Person(ONE, edit.clone()),
            Event::LastInstant(edit.clone()),
        ] {
            at_every_call(&busy(), event, &[], make);
        }
        at_every_call(&busy(), Event::Person(Who::Box, edit), &[], make);
    }
}

pub fn clocks(make: Make) {
    for skew in [-86_400 * SECOND, 86_400 * SECOND] {
        let story = Story {
            skew,
            ..Story::new(busy())
        };
        must_hold(&story, make);
    }
}

pub fn same_second(make: Make) {
    let before = [
        vec![save(ONE, "a"), save(ONE, "b")],
        in_step(),
        vec![save(ONE, "a")],
    ]
    .concat();
    let again = Event::Person(ONE, Do::Quiet { file: 0 });
    at_every_call(&before, again, &[Act::Round(0)], make);
    // The same after a while, when the engine trusts the stamp it remembers.
    let trusted = [
        vec![save(ONE, "a"), save(ONE, "b")],
        in_step(),
        vec![Act::HubReads; 5],
        in_step(),
        vec![Act::Person(ONE, Do::Quiet { file: 0 })],
    ];
    must_hold(&story(&trusted), make);
}

pub fn many_renamed(make: Make) {
    let mut play = Play::new(false, make);
    play.act(&Act::Person(ONE, Do::Many(10_000, "x".into())));
    in_step().iter().for_each(|act| play.act(act));
    play.act(&Act::Person(ONE, Do::MoveFolder { folder: 0, name: 1 }));
    for who in [0, 1, 0, 1] {
        let told = play.round(who, None);
        assert!(
            told.held.is_none(),
            "a move of 10,000 files tripped the brake"
        );
    }
    assert!(play.settle(Answer::Wait));
    let w = play.world.borrow();
    let found = super::judge::judge(&w, &Story::new(vec![]), true);
    assert!(
        found.is_empty(),
        "{} findings, first {:?}",
        found.len(),
        found[0]
    );
    assert_eq!(w.files(TWO).len(), 10_000);
}

pub fn spelling(make: Make) {
    for (a, b) in [("Note.txt", "note.txt"), ("caf\u{e9}", "cafe\u{301}")] {
        for (first, second) in [
            (Who::Box, Who::Box),
            (ONE, Who::Box),
            (ONE, TWO),
            (TWO, TWO),
        ] {
            let both = vec![save(first, a), save(second, b)];
            let mut it = story(&[both, in_step(), vec![save(ONE, a)], in_step()]);
            it.folds = true;
            must_hold(&it, make);
        }
    }
    // Two folders, with different files in them.
    let folders = vec![
        folder(Who::Box, "X"),
        save(Who::Box, "X/a"),
        folder(TWO, "x"),
        save(TWO, "x/b"),
    ];
    let mut it = story(&[folders, in_step()]);
    it.folds = true;
    must_hold(&it, make);
}

pub fn own_folder(make: Make) {
    let own = vec![
        folder(Who::Box, ".ONEMIND-SYNC"),
        save(Who::Box, ".ONEMIND-SYNC/f"),
        save(ONE, "a"),
    ];
    let mut it = story(&[own, in_step(), in_step()]);
    it.folds = true;
    must_hold(&it, make);
}

pub fn long_names(make: Make) {
    // Room for a conflict name, and an ending so long that there is none.
    for name in [
        format!("{}.txt", "雪".repeat(83)),
        format!("a.{}", "雪".repeat(84)),
    ] {
        let clash = vec![save(ONE, &name), save(TWO, &name), save(TWO, "b")];
        must_hold(
            &story(&[clash, in_step(), vec![save(ONE, &name)], in_step()]),
            make,
        );
    }
}

pub fn hub_full(make: Make) {
    let full = vec![
        Act::HubFull(true),
        Act::Round(0),
        Act::Round(1),
        Act::Round(0),
    ];
    must_hold(&story(&[busy(), full]), make);
}

pub fn unread(make: Make) {
    let start = [
        vec![
            folder(ONE, "x"),
            save(ONE, "x/a"),
            save(ONE, "x/b"),
            save(ONE, "c"),
        ],
        in_step(),
    ];
    let bad = [
        vec![Act::Unread(0, "x".into(), true), save(TWO, "x/a")],
        in_step(),
    ];
    let good = [vec![Act::Unread(0, "x".into(), false)], in_step()];
    let until_bad = [start.concat(), bad.concat()].concat();
    still_there(&until_bad, &["c", "x/a", "x/b"], make);
    must_hold(&story(&[until_bad, good.concat()]), make);
}

pub fn disk_gone(make: Make) {
    let gone = [
        vec![Act::DiskGone(0, true)],
        in_step(),
        vec![Act::DiskGone(0, false)],
    ]
    .concat();
    must_hold(&story(&[busy(), gone.clone()]), make);
    must_hold(&story(&[gone, busy()]), make);
    // The brake holds the loss of everything only from two files on.
    let single = [
        vec![save(ONE, "a")],
        in_step(),
        vec![Act::DiskGone(0, true)],
        in_step(),
    ]
    .concat();
    still_there(&single, &["a"], make);
    let back = vec![Act::DiskGone(0, false)];
    must_hold(&story(&[single, back, in_step()]), make);
}

pub fn memory_lost(make: Make) {
    let mut it = story(&[busy(), vec![Act::MemoryLost(0)], in_step()]);
    it.returns = true;
    must_hold(&it, make);
    it.acts.push(Act::MemoryLost(1));
    must_hold(&it, make);
}

fn every_answer(mut it: Story, make: Make) {
    for answer in [Answer::Wait, Answer::BringBack, Answer::Delete] {
        it.answer = answer;
        must_hold(&it, make);
    }
}

pub fn hub_emptied(make: Make) {
    let start = [
        vec![save(ONE, "a"), save(ONE, "b"), save(TWO, "c")],
        in_step(),
    ]
    .concat();
    every_answer(story(&[start, vec![Act::HubEmptied], in_step()]), make);
}

pub fn hub_emptied_twins(make: Make) {
    // Twenty files twice, beside others that stay: only the count can hold it.
    let mut start = vec![folder(ONE, "x"), Act::Person(ONE, Do::Many(60, "y".into()))];
    for n in 0..20 {
        let (a, b) = (format!("x/{n}"), format!("x/{n} copy"));
        start.extend([save(ONE, &a), Act::Person(ONE, Do::CopyTo(a, b))]);
    }
    start.extend(in_step());
    every_answer(
        story(&[start.clone(), vec![Act::HubLoses("x".into())], in_step()]),
        make,
    );
    every_answer(story(&[start, vec![Act::HubEmptied], in_step()]), make);
}

fn restored(after: &[Act], make: Make) {
    let start = [
        vec![save(ONE, "a"), save(ONE, "b"), save(ONE, "c")],
        in_step(),
        vec![Act::Backup],
    ];
    let since = [
        vec![save(ONE, "a"), save(TWO, "new")],
        in_step(),
        vec![Act::Restore],
    ];
    let mut it = story(&[start.concat(), since.concat(), after.to_vec(), in_step()]);
    it.returns = true;
    must_hold(&it, make);
}

pub fn restored_behind(make: Make) {
    restored(&[], make);
}

pub fn restored_ahead(make: Make) {
    let others: Vec<Act> = (0..12)
        .map(|n| save(Who::Box, &format!("later {n}")))
        .collect();
    restored(&others, make);
}

pub fn pruned(make: Make) {
    let start = [
        vec![
            save(ONE, "a"),
            save(ONE, "b"),
            save(ONE, "c"),
            save(ONE, "d"),
        ],
        in_step(),
    ];
    let away = vec![
        Act::Offline(1),
        Act::Person(ONE, Do::Delete { file: 1 }),
        Act::Round(0),
        Act::HubPrunes,
        Act::Online(1),
    ];
    every_answer(story(&[start.concat(), away, in_step()]), make);
}

pub fn signed_out(make: Make) {
    let after = [
        Act::Round(0),
        save(ONE, "same"),
        Act::Round(0),
        Act::SignIn(0),
    ];
    at_every_call(&busy(), Event::SignOut, &after, make);
}

pub fn another_box(make: Make) {
    let other = [vec![Act::Swap(true)], in_step(), vec![Act::Swap(false)]].concat();
    must_hold(&story(&[busy(), other]), make);
}

pub fn file_and_folder(make: Make) {
    let both = vec![
        save(ONE, "x"),
        folder(TWO, "x"),
        save(TWO, "x/a"),
        save(ONE, "b"),
    ];
    must_hold(
        &story(&[both, in_step(), vec![save(TWO, "x/a")], in_step()]),
        make,
    );
}
