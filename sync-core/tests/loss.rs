// SPDX-License-Identifier: Apache-2.0
//! The loss test. There is no engine yet, so this file proves that the judge can fail: each
//! fault of a rough engine is caught with a short story, and without the fault it is not.
//! README.md says how to plug in an engine.
mod support;

use onemind_sync_core::path::RelPath;
use onemind_sync_core::world::{Folder, Hub, Memory, Outgoing};
use proptest::prelude::*;
use proptest::strategy::ValueTree;
use support::folder::FolderLink;
use support::hub::HubLink;
use support::judge::{judge, What};
use support::memory::MemoryLink;
use support::people::{stories, Do};
use support::rough::Rough;
use support::{
    accidents, contract, hash, must_hold, shortest, tell, Act, Answer, Body, Engine, Event, Play,
    Story, Told, Who, World, HOUR,
};

const ONE: Who = Who::Computer(0);
const TWO: Who = Who::Computer(1);

fn save(who: Who, path: &str) -> Act {
    Act::Person(who, Do::SaveAt(path.into()))
}

fn in_step() -> [Act; 3] {
    [Act::Round(0), Act::Round(1), Act::Round(0)]
}

/// Three files that everybody has.
fn three() -> Vec<Act> {
    let mut acts = vec![save(ONE, "a.txt"), save(ONE, "b.txt"), save(TWO, "c.txt")];
    acts.extend(in_step());
    acts
}

fn then(acts: &[Act]) -> Story {
    let mut all = three();
    all.extend_from_slice(acts);
    Story::new(all)
}

/// The story is fine for the engine without the fault and is caught with it.
fn caught(fault: Rough, what: What, story: Story) {
    must_hold(&story, &|| Box::new(Rough::default()));
    let make = || Box::new(fault) as Box<dyn support::Engine>;
    let found = tell(&story, &make);
    assert!(
        found.iter().any(|f| f.what == what),
        "not caught: {found:#?}"
    );
    let short = shortest(&story, &make);
    println!("{fault:?}\n{short:#?}\n{:#?}", tell(&short, &make));
    assert!(short.acts.len() <= story.acts.len());
}

#[test]
fn newest_wins_is_caught() {
    let fault = Rough {
        newest_wins: true,
        ..Rough::default()
    };
    caught(
        fault,
        What::Lost,
        then(&[save(ONE, "a.txt"), save(Who::Box, "a.txt")]),
    );
}

#[test]
fn size_and_time_is_caught() {
    let fault = Rough {
        size_and_time: true,
        ..Rough::default()
    };
    // The pause of a full round lets the engine trust the stamp first.
    let pause = vec![Act::HubReads; 12];
    let mut acts = pause;
    acts.extend([Act::Round(0), Act::Person(ONE, Do::Quiet { file: 0 })]);
    caught(fault, What::Lost, then(&acts));
}

#[test]
fn no_second_look_is_caught() {
    let fault = Rough {
        no_second_look: true,
        ..Rough::default()
    };
    // The person saves at any one of the calls of the round that downloads the box's version.
    let story = |at| {
        let edit = Event::Person(ONE, Do::SaveAt("a.txt".into()));
        then(&[save(Who::Box, "a.txt"), Act::During(0, at, edit)])
    };
    let make = || Box::new(fault) as Box<dyn support::Engine>;
    let at = (0..40).find(|at| !tell(&story(*at), &make).is_empty());
    caught(fault, What::Lost, story(at.expect("never caught")));
}

#[test]
fn missing_is_deleted_is_caught() {
    let fault = Rough {
        missing_is_deleted: true,
        ..Rough::default()
    };
    let mut acts = vec![
        save(ONE, "old.txt"),
        save(ONE, "older.txt"),
        save(ONE, "oldest.txt"),
    ];
    acts.extend(in_step());
    acts.extend([Act::Backup, save(ONE, "new.txt")]);
    acts.extend(in_step());
    acts.push(Act::Restore);
    let story = Story {
        returns: true,
        ..Story::new(acts)
    };
    caught(fault, What::Lost, story);
}

#[test]
fn no_brake_is_caught() {
    let fault = Rough {
        no_brake: true,
        ..Rough::default()
    };
    caught(fault, What::Lost, then(&[Act::HubEmptied]));
}

const SKIPS: Rough = Rough {
    newest_wins: false,
    size_and_time: false,
    no_second_look: false,
    missing_is_deleted: false,
    no_brake: false,
    twins_vouch: false,
    skips_deletes: true,
    unread_is_empty: false,
    gone_is_empty: false,
};

/// The same content was put there twice, and whoever deleted it had long heard of both.
#[test]
fn a_return_of_a_file_known_to_all_is_caught() {
    // An event for a call that never comes disturbs nothing.
    let planned = [0, 1, 0].map(|i| Act::During(i, 900, Event::NetBefore));
    for rounds in [in_step(), planned] {
        for who in [ONE, TWO, Who::Box] {
            let mut acts = vec![Act::Person(ONE, Do::Same { name: 2 })];
            acts.extend(rounds.clone());
            acts.extend(rounds.clone());
            acts.push(Act::Person(who, Do::Delete { file: 3 }));
            caught(SKIPS, What::Returned, then(&acts));
        }
    }
}

/// A conflict copy gets the free old name back, and the box keeps the file under both names.
#[test]
fn a_return_under_the_conflict_name_is_caught() {
    let mut acts = vec![save(ONE, "a.txt"), save(TWO, "a.txt")];
    acts.extend(in_step());
    acts.extend(in_step());
    let back = Do::Rename {
        file: 0,
        folder: 0,
        name: 0,
    };
    acts.extend([
        Act::Person(ONE, Do::Delete { file: 1 }),
        Act::Person(ONE, back),
    ]);
    caught(SKIPS, What::Returned, then(&acts));
}

/// Whoever deleted the file had it in front of them, whatever was planned for the rounds.
#[test]
fn a_return_after_planned_rounds_is_caught() {
    let round = |i| Act::During(i, 900, Event::NetBefore);
    for who in [TWO, Who::Box] {
        let mut acts = vec![save(ONE, "b.txt"), save(ONE, "c.txt")];
        acts.extend([round(0), round(1), round(0)]);
        acts.push(Act::Person(who, Do::Delete { file: 0 }));
        caught(SKIPS, What::Returned, Story::new(acts));
    }
}

/// Saves a new file on the box whenever this much time has passed, for ever.
struct Busy {
    every: i64,
    last: Option<i64>,
}

fn busy(every: i64) -> Box<dyn Engine> {
    Box::new(Busy { every, last: None })
}

impl Engine for Busy {
    fn round(
        &mut self,
        hub: &mut dyn Hub,
        _: &mut dyn Folder,
        _: &mut dyn Memory,
        now: i64,
    ) -> Told {
        if now - *self.last.get_or_insert(now) >= self.every {
            self.last = Some(now);
            let path = RelPath::new(&format!("{now}.txt")).unwrap();
            let content = Outgoing {
                size: 1,
                hash: hash(b"x"),
                bytes: &mut &b"x"[..],
            };
            hub.commit(&path, None, content).unwrap();
        }
        Told {
            held: None,
            finished: true,
        }
    }

    fn answer(&mut self, _: &str, _: bool, _: &mut dyn Memory) -> bool {
        false
    }
}

#[test]
fn never_at_rest_is_caught() {
    // In every round, and with two quiet laps in between.
    let story = Story::new(vec![Act::Round(0), Act::Round(1)]);
    for every in [0, HOUR] {
        let found = tell(&story, &|| busy(every));
        assert!(found.iter().any(|f| f.what == What::Restless), "{found:#?}");
    }
}

/// What an engine does once a day happens before the judge looks.
#[test]
fn a_day_goes_by_before_the_verdict() {
    let story = Story::new(vec![Act::Round(0), Act::Round(1)]);
    let found = tell(&story, &|| busy(24 * HOUR));
    assert!(found.iter().any(|f| f.what == What::Apart), "{found:#?}");
    assert!(found.iter().all(|f| f.what != What::Restless), "{found:#?}");
}

// ---- the judge itself ----

/// A world where these files are on the box and on both computers, saved by a person at one.
fn everywhere(paths: &[&str]) -> World {
    let mut w = World::new(false);
    everywhere_in(&mut w, paths);
    w
}

fn everywhere_in(w: &mut World, paths: &[&str]) {
    for path in paths {
        w.person(ONE, &Do::SaveAt((*path).into()));
        let bytes = w.content(ONE, path).unwrap();
        w.hub.put(path, Body::File(bytes.clone()), true);
        let at = w.time(TWO);
        w.computers[1].disk.add(path, Body::File(bytes), at);
    }
    let now = w.now;
    w.notes.rounds.extend([(0, now), (1, now)]);
}

fn verdict(w: &World) -> Vec<What> {
    let story = Story::new(vec![]);
    let mut all: Vec<What> = judge(w, &story, true).iter().map(|f| f.what).collect();
    all.dedup();
    all
}

#[test]
fn the_judge_knows_good_from_bad() {
    assert_eq!(verdict(&everywhere(&["a", "b"])), []);

    // The engine removes a file nobody touched: from one machine, then from all.
    let mut w = everywhere(&["a", "b"]);
    w.computers[1].disk.remove("a");
    assert_eq!(verdict(&w), [What::Lost, What::Apart]);
    w.computers[0].disk.remove("a");
    w.hub.remove("a");
    assert_eq!(verdict(&w), [What::Lost]);
    // Kept aside is lost too.
    let bytes = b"save 00000001".to_vec();
    w.computers[0].disk.kept.push(("a".into(), bytes));
    assert_eq!(verdict(&w), [What::Lost]);

    // A person deletes it and it goes everywhere: good. It stays elsewhere, or comes back: bad.
    let mut w = everywhere(&["a", "b"]);
    let bytes = w.content(ONE, "a").unwrap();
    w.person(ONE, &Do::Delete { file: 0 });
    assert_eq!(verdict(&w), [What::Apart, What::Returned]);
    w.hub.remove("a");
    w.computers[1].disk.remove("a");
    assert_eq!(verdict(&w), []);
    for who in 0..2 {
        let at = w.time(Who::Computer(who));
        w.computers[who]
            .disk
            .add("a", Body::File(bytes.clone()), at);
    }
    w.hub.put("a", Body::File(bytes), true);
    assert_eq!(verdict(&w), [What::Returned]);

    // Two people change it: the change that is nowhere is lost, a conflict copy saves it.
    let mut w = everywhere(&["a"]);
    w.person(ONE, &Do::Change { file: 0 });
    let mine = w.content(ONE, "a").unwrap();
    w.person(TWO, &Do::Change { file: 0 });
    let theirs = w.content(TWO, "a").unwrap();
    w.hub.put("a", Body::File(theirs.clone()), true);
    let at = w.time(ONE);
    w.computers[0].disk.save("a", theirs, at, false);
    assert_eq!(verdict(&w), [What::Lost]);
    let copy = "a (conflict, x, 1)";
    w.hub.put(copy, Body::File(mine.clone()), true);
    for who in 0..2 {
        w.computers[who]
            .disk
            .add(copy, Body::File(mine.clone()), at);
    }
    assert_eq!(verdict(&w), []);
}

/// The same content again under a name it was moved away from.
#[test]
fn the_judge_knows_a_second_clash_from_a_return() {
    let moved = |from: &str, to: &str, clash: bool| {
        let mut w = World::new(false);
        for who in [Who::Box, ONE, TWO] {
            w.person(who, &Do::MakeFolderAt("x".into()));
        }
        everywhere_in(&mut w, &[from]);
        let bytes = w.content(ONE, from).unwrap();
        w.rename(ONE, from, to);
        w.hub.rename(from, to);
        w.computers[1].disk.rename(from, to, 1);
        assert_eq!(verdict(&w), []);
        if clash {
            // Somebody else saved a file of their own under that name, and it stays there.
            let other = b"another file".to_vec();
            w.notes.saves.insert(other.clone(), false);
            w.notes.put(to, &other, w.now, Who::Box);
            w.hub.put(to, Body::File(other.clone()), true);
            for who in 0..2 {
                let disk = &mut w.computers[who].disk;
                disk.save(to, other.clone(), 1, false);
            }
        }
        // Now it is there again, everywhere.
        w.hub.put(from, Body::File(bytes.clone()), true);
        for who in 0..2 {
            let disk = &mut w.computers[who].disk;
            disk.add(from, Body::File(bytes.clone()), 1);
        }
        verdict(&w)
    };
    let copy = "x/a (conflict, Test, 2027-01-15 08.00).txt";
    // A person gave a conflict copy its old name back, and that clashed again.
    assert_eq!(moved(copy, "x/a.txt", true), []);
    // Without a clash nothing moves it away from the name it was given.
    assert_eq!(moved(copy, "x/a.txt", false), [What::Returned]);
    // Nobody put it there: any other name, and a copy of another file.
    for clash in [false, true] {
        assert_eq!(moved("x/a.txt", copy, clash), [What::Returned]);
        assert_eq!(moved("x/a.txt", "x/b.txt", clash), [What::Returned]);
        assert_eq!(moved(copy, "x/b.txt", clash), [What::Returned]);
    }
}

#[test]
fn out_of_bounds_is_seen() {
    let make = || Box::new(Rough::default()) as Box<dyn support::Engine>;
    let path = RelPath::new("a").unwrap();
    let commit = |play: &Play| {
        let mut hub = HubLink::new(&play.world, 0);
        let content = Outgoing {
            size: 1,
            hash: hash(b"x"),
            bytes: &mut &b"x"[..],
        };
        hub.commit(&path, None, content).is_ok()
    };
    let found = |play: &Play| play.world.borrow().findings.len();

    let play = Play::new(true, &make);
    assert!(commit(&play));
    assert_eq!(found(&play), 0);
    // The engine's own folder in capitals, on a computer that ignores them.
    let own = RelPath::new(".ONEMIND-SYNC").unwrap();
    assert!(FolderLink::new(&play.world, 0).make_folder(&own).is_err());
    assert_eq!(found(&play), 1);
    assert!(FolderLink::new(&play.world, 1).make_folder(&own).is_ok());
    assert_eq!(found(&play), 1);
    // The same on the box: only the computer that ignores capitals may not ask for it.
    let _ = HubLink::new(&play.world, 1).make_folder(&own);
    assert_eq!(found(&play), 1);
    let _ = HubLink::new(&play.world, 0).make_folder(&own);
    assert_eq!(found(&play), 2);

    // Another box answers.
    let mut play = Play::new(false, &make);
    play.act(&Act::Swap(true));
    commit(&play);
    assert_eq!(found(&play), 1);

    // Signed out: the first call hears it, and from then on nothing may change.
    let play = Play::new(false, &make);
    play.world.borrow_mut().computers[0].signed_in = false;
    assert!(!commit(&play));
    assert_eq!(found(&play), 0);
    let _ = FolderLink::new(&play.world, 0).make_folder(&path);
    assert_eq!(found(&play), 1);
    assert!(!commit(&play));
    assert_eq!(found(&play), 2);
}

// ---- no false alarm ----

/// Both computers rename the same file to its conflict name. One of them deletes it before the
/// other, which has not sent it yet, does so: the file rightly comes back.
#[test]
fn a_copy_that_was_not_sent_yet_may_arrive() {
    let story = Story::new(vec![
        save(Who::Box, "a.txt"),
        Act::Person(ONE, Do::Same { name: 0 }),
        Act::Round(0),
        Act::Round(1),
        Act::Person(TWO, Do::Delete { file: 0 }),
    ]);
    let make = || Box::new(Rough::default()) as Box<dyn support::Engine>;
    must_hold(&story, &make);
    // The story is what it says: the deleted copy is there again at the end.
    let mut play = Play::new(false, &make);
    story.acts.iter().for_each(|act| play.act(act));
    let gone = play.world.borrow().notes.gone[0].clone();
    assert!(gone.path.starts_with("a (conflict"), "{gone:?}");
    assert!(play.settle(story.answer));
    let now = play.world.borrow().content(TWO, &gone.path);
    assert_eq!(now, Some(gone.bytes));
}

#[test]
fn a_held_list_may_wait() {
    let mut story = then(&[Act::HubEmptied]);
    for answer in [Answer::Wait, Answer::BringBack, Answer::Delete] {
        story.answer = answer;
        must_hold(&story, &|| Box::new(Rough::default()));
    }
}

/// While the box has not read a file yet, the engine waits with it, so a copy takes longer.
#[test]
fn a_copy_that_waited_for_a_hash_may_arrive() {
    let person = |who, act| Act::Person(who, act);
    let delete = |file| Do::Delete { file };
    let change = Event::LastInstant(Do::Change { file: 9 });
    let renamed_only = Story {
        folds: true,
        answer: Answer::Delete,
        ..Story::new(vec![
            person(
                TWO,
                Do::New {
                    folder: 4,
                    name: 11,
                },
            ),
            Act::Round(1),
            person(Who::Box, Do::Quiet { file: 1 }),
            person(TWO, delete(2)),
            person(TWO, Do::Same { name: 3 }),
            Act::Round(1),
            Act::HubReads,
            Act::Round(1),
            Act::During(0, 13, change),
            person(ONE, delete(6)),
        ])
    };
    let two_rounds_in_vain = Story {
        folds: true,
        ..Story::new(vec![
            person(TWO, Do::Same { name: 7 }),
            Act::Round(0),
            person(Who::Box, Do::Quiet { file: 0 }),
            Act::During(1, 30, Event::Person(TWO, delete(5))),
            Act::During(1, 14, Event::Person(TWO, delete(9))),
            Act::During(0, 20, Event::Person(Who::Box, delete(9))),
            person(Who::Box, delete(9)),
            Act::During(0, 3, Event::Person(ONE, delete(1))),
        ])
    };
    for story in [renamed_only, two_rounds_in_vain] {
        must_hold(&story, &|| Box::new(Rough::default()));
    }
}

proptest! {
    /// The rough engine without a fault, so that the judge is known not to cry wolf.
    #[test]
    fn random_stories(story in stories()) {
        let found = tell(&story, &|| Box::new(Rough::default()));
        prop_assert!(found.is_empty(), "{:#?}", found);
    }
}

/// Random stories find the faults by themselves, so a quiet run means something.
#[test]
fn random_stories_catch_faults() {
    let off = Rough::default();
    let faults = [
        Rough {
            newest_wins: true,
            ..off
        },
        Rough {
            size_and_time: true,
            ..off
        },
        Rough {
            no_second_look: true,
            ..off
        },
        SKIPS,
    ];
    for fault in faults {
        let mut runner = proptest::test_runner::TestRunner::deterministic();
        let caught = (0..3000).position(|_| {
            let story = stories().new_tree(&mut runner).unwrap().current();
            !tell(&story, &|| Box::new(fault)).is_empty()
        });
        println!("{fault:?}: story {caught:?}");
        assert!(caught.is_some(), "{fault:?}");
    }
}

// ---- the contract, on the pretend world ----

#[test]
fn the_pretend_world_keeps_the_contract() {
    let make = || Box::new(Rough::default()) as Box<dyn support::Engine>;
    let world = Play::new(true, &make).world;
    let mut outside = |path: &str, bytes: &[u8]| {
        let body = Body::File(bytes.to_vec());
        world.borrow_mut().hub.put(path, body, true);
    };
    contract::hub(&mut HubLink::new(&world, 0), hash, &mut outside);
    contract::memory(&mut || Box::new(MemoryLink::new(&world, 0)));

    struct Person(support::Shared, usize);
    impl contract::Hands for Person {
        fn save(&mut self, path: &str, bytes: &[u8]) {
            let mut w = self.0.borrow_mut();
            let at = w.time(Who::Computer(self.1));
            let disk = &mut w.computers[self.1].disk;
            match disk.get(path) {
                Some(_) => disk.save(path, bytes.to_vec(), at, false),
                None => disk.add(path, Body::File(bytes.to_vec()), at),
            }
        }
        fn wait(&mut self) {
            self.0.borrow_mut().now += 3 * support::SECOND;
        }
        fn kept(&mut self, bytes: &[u8]) -> bool {
            let w = self.0.borrow();
            let mut kept = w.computers[self.1].disk.kept.iter();
            kept.any(|(_, old)| old == bytes)
        }
    }
    for who in 0..2 {
        let mut link = FolderLink::new(&world, who);
        contract::folder(&mut link, &mut Person(world.clone(), who));
    }
}

// ---- the accidents ----

/// What the rough engine survives shows that these stories raise no false alarm.
fn survives(some: impl Fn(&str) -> bool) {
    for (name, accident) in accidents::ALL.iter().filter(|a| some(a.0)) {
        println!("{name}");
        accident(&|| Box::new(Rough::default()));
    }
}

const SLOW: [&str; 2] = [
    "an edit at every call and in the last instant",
    "10,000 files renamed",
];
/// The rough engine knows neither. The judge has to say so, and WO-34 has to pass them.
const BEYOND: [(&str, What); 2] = [
    ("the engine's own folder in capitals", What::OutOfBounds),
    ("an older backup, ahead", What::Lost),
];

/// What the accident says about this engine. A crash in the test itself is no finding.
fn fails(name: &str, engine: Rough, why: &str) {
    let (_, accident) = accidents::ALL.iter().find(|a| a.0 == name).unwrap();
    let result = std::panic::catch_unwind(|| accident(&|| Box::new(engine)));
    let Err(said) = result else {
        panic!("{name}: {engine:?} passes it");
    };
    let said = *said.downcast::<String>().unwrap();
    assert!(said.contains(why), "{name}: {said}");
}

#[test]
fn accidents_raise_no_false_alarm() {
    survives(|name| !SLOW.contains(&name) && BEYOND.iter().all(|b| b.0 != name));
}

#[test]
fn edits_at_every_call_raise_no_false_alarm() {
    survives(|name| name == SLOW[0]);
}

#[test]
fn a_big_move_raises_no_false_alarm() {
    survives(|name| name == SLOW[1]);
}

#[test]
fn accidents_beyond_the_rough_engine_are_caught() {
    for (name, what) in BEYOND {
        fails(name, Rough::default(), &format!("what: {what:?}"));
    }
}

#[test]
fn accidents_notice_the_fault_they_are_named_after() {
    let off = Rough::default();
    let unread = Rough {
        unread_is_empty: true,
        ..off
    };
    let gone = Rough {
        gone_is_empty: true,
        ..off
    };
    let same = Rough {
        size_and_time: true,
        ..off
    };
    let missing = "Box does not have its files";
    fails("a folder that cannot be read", unread, missing);
    fails("the folder's disk missing at start", gone, missing);
    fails(
        "two edits of one size in the same second",
        same,
        "what: Lost",
    );
}

#[test]
fn twins_that_vouch_for_each_other_are_caught() {
    let fault = Rough {
        twins_vouch: true,
        ..Rough::default()
    };
    let result = std::panic::catch_unwind(|| accidents::hub_emptied_twins(&|| Box::new(fault)));
    let why = *result.unwrap_err().downcast::<String>().unwrap();
    assert!(why.contains("Lost"), "{why}");
}

#[test]
fn an_edit_in_the_last_instant_becomes_a_conflict_copy() {
    let make = || Box::new(Rough::default()) as Box<dyn support::Engine>;
    let mut play = Play::new(false, &make);
    let edit = Event::LastInstant(Do::SaveAt("a.txt".into()));
    let story = then(&[save(Who::Box, "a.txt"), Act::During(0, 0, edit)]);
    story.acts.iter().for_each(|act| play.act(act));
    let files = play.world.borrow().files(ONE);
    assert!(
        files
            .iter()
            .any(|f| f.starts_with("a (conflict, This computer")),
        "{files:?}"
    );
    must_hold(&story, &make);
}
