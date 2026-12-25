// SPDX-License-Identifier: Apache-2.0
//! The pretend world of the loss test: one box, two computers, the people who use them, and the
//! judge. `tell` plays a story with any engine and returns what the judge found.
#![allow(dead_code)] // each test file uses a part of it

pub mod accidents;
pub mod contract;
pub mod folder;
pub mod hub;
pub mod judge;
pub mod memory;
pub mod people;
pub mod rough;

use folder::{Disk, FolderLink};
use hub::{HubLink, Store};
use judge::{judge, Finding, Notes, What};
use memory::MemoryLink;
use onemind_sync_core::compare::{Action, Hash};
use onemind_sync_core::world::{Folder, Held, Hub, Memory, State};
use people::Do;
use std::cell::RefCell;
use std::io::{self, Read};
use std::rc::Rc;

pub const SECOND: i64 = 1_000_000_000;
pub const HOUR: i64 = 3600 * SECOND;
pub const BOX: &str = "box-1";
pub type Shared = Rc<RefCell<World>>;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Who {
    Box,
    Computer(usize),
}

/// What a file or folder is, on the hub and on a disk.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Body {
    File(Vec<u8>),
    Folder,
    Other,
}

/// Something that happens at one call of the engine.
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Event {
    /// A person does something just before the call.
    Person(Who, Do),
    /// A person at this computer does something in the last instant of the next `place` or
    /// `set_aside`: after it looked, before it moves the file.
    LastInstant(Do),
    CrashBefore,
    CrashAfter,
    /// The network fails before the call reached the hub, or before its answer came back.
    NetBefore,
    NetAfter,
    SignOut,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Act {
    Person(Who, Do),
    /// One round of the engine on this computer.
    Round(usize),
    /// The same, with something happening at its n-th call.
    During(usize, usize, Event),
    Offline(usize),
    Online(usize),
    SignIn(usize),
    /// The hub reads the files it had no hash for. Their revision moves, their content does not.
    HubReads,
    /// The hub forgets its old deletions.
    HubPrunes,
    Backup,
    Restore,
    /// The hub's disk is missing: its files look deleted, and nobody deleted them.
    HubEmptied,
    /// The same, for the files inside one folder.
    HubLoses(String),
    HubFull(bool),
    /// This folder on this computer cannot be read, or can again.
    Unread(usize, String, bool),
    /// The disk of this computer's folder is missing, or back.
    DiskGone(usize, bool),
    MemoryLost(usize),
    /// Another box answers, or the right one again.
    Swap(bool),
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Answer {
    Delete,
    BringBack,
    Wait,
}

#[derive(Clone, Debug)]
pub struct Story {
    /// The first computer sees `A` and `a` as one name.
    pub folds: bool,
    /// What the person says when the brake holds deletions.
    pub answer: Answer,
    /// Deleted files may come back, for example because a backup was restored.
    pub returns: bool,
    /// How far the first computer's clock is off.
    pub skew: i64,
    pub acts: Vec<Act>,
}

impl Story {
    pub fn new(acts: Vec<Act>) -> Self {
        Story {
            folds: false,
            answer: Answer::BringBack,
            returns: false,
            skew: 0,
            acts,
        }
    }
}

pub struct Told {
    /// The list that waits for an answer.
    pub held: Option<Held>,
    /// The round went through to its end.
    pub finished: bool,
}

/// What a test needs from an engine. Plugging one in is `tell(&story, &|| Box::new(It::new()))`.
/// A crash drops the engine; the next round gets a new one with the same disk and memory.
pub trait Engine {
    fn round(
        &mut self,
        hub: &mut dyn Hub,
        folder: &mut dyn Folder,
        memory: &mut dyn Memory,
        now: i64,
    ) -> Told;
    /// The person answers for the list with this code. False: the code does not fit.
    fn answer(&mut self, code: &str, delete: bool, memory: &mut dyn Memory) -> bool;
}
pub type Make<'a> = &'a dyn Fn() -> Box<dyn Engine>;

pub struct Computer {
    pub disk: Disk,
    pub memory: State,
    /// How far this computer's clock is off.
    pub skew: i64,
    pub online: bool,
    pub signed_in: bool,
    /// The engine was told that it is signed out. From then on it may change nothing.
    pub told_out: bool,
    pub dead: bool,
}

pub struct World {
    pub now: i64,
    pub identity: String,
    pub hub: Store,
    pub hub_full: bool,
    pub backup: Option<Store>,
    pub computers: Vec<Computer>,
    pub notes: Notes,
    pub findings: Vec<Finding>,
    /// Calls the engine made in this round, and those that change something.
    pub calls: usize,
    pub changing: usize,
    pub plan: Option<(usize, Event)>,
    pub instant: Option<Do>,
    pub saves: u64,
}

/// What happens to one call.
enum Fate {
    Goes,
    /// It fails and does nothing.
    Fails,
    /// It takes effect, and the engine never hears so.
    AnswerLost,
}

impl World {
    pub fn new(folds: bool) -> Self {
        let computer = |folds| Computer {
            disk: Disk::new(folds),
            memory: State::default(),
            skew: 0,
            online: true,
            signed_in: true,
            told_out: false,
            dead: false,
        };
        World {
            now: 1_800_000_000 * SECOND,
            identity: BOX.into(),
            hub: Store::default(),
            hub_full: false,
            backup: None,
            computers: vec![computer(folds), computer(false)],
            notes: Notes::default(),
            findings: vec![],
            calls: 0,
            changing: 0,
            plan: None,
            instant: None,
            saves: 0,
        }
    }

    /// The time on this machine's clock. It moves on, so no two changes share a time.
    pub fn time(&mut self, who: Who) -> i64 {
        self.now += 1000;
        match who {
            Who::Box => self.now,
            Who::Computer(i) => self.now + self.computers[i].skew,
        }
    }

    fn enter(&mut self, who: usize, network: bool) -> Fate {
        self.now += SECOND / 1000;
        if self.computers[who].dead {
            return Fate::Fails;
        }
        let call = self.calls;
        self.calls += 1;
        let mut fate = Fate::Goes;
        if self.plan.as_ref().is_some_and(|(at, _)| *at == call) {
            match self.plan.take().unwrap().1 {
                Event::Person(whom, act) => self.person(whom, &act),
                Event::LastInstant(act) => self.instant = Some(act),
                Event::CrashBefore => {
                    self.computers[who].dead = true;
                    fate = Fate::Fails;
                }
                Event::CrashAfter => {
                    self.computers[who].dead = true;
                    fate = Fate::AnswerLost;
                }
                Event::NetBefore if network => fate = Fate::Fails,
                Event::NetAfter if network => fate = Fate::AnswerLost,
                Event::NetBefore | Event::NetAfter => (),
                Event::SignOut => self.computers[who].signed_in = false,
            }
        }
        if network && !self.computers[who].online {
            return Fate::Fails;
        }
        fate
    }

    pub fn find(&mut self, what: What, detail: String) {
        self.findings.push(Finding { what, detail });
    }
}

/// Every call of the engine goes through here. `lost` is what it hears when the call fails.
pub fn call<T, E>(
    world: &Shared,
    who: usize,
    network: bool,
    lost: E,
    act: impl FnOnce(&mut World) -> Result<T, E>,
) -> Result<T, E> {
    let mut w = world.borrow_mut();
    match w.enter(who, network) {
        Fate::Goes => act(&mut w),
        Fate::Fails => Err(lost),
        Fate::AnswerLost => {
            let _ = act(&mut w);
            Err(lost)
        }
    }
}

/// Content in small pieces. What `end` says decides whether it ends well.
pub struct Stream<'a> {
    bytes: io::Cursor<Vec<u8>>,
    end: Option<Box<dyn FnOnce() -> io::Result<()> + 'a>>,
}

impl<'a> Stream<'a> {
    pub fn new(bytes: Vec<u8>, end: impl FnOnce() -> io::Result<()> + 'a) -> Self {
        Stream {
            bytes: io::Cursor::new(bytes),
            end: Some(Box::new(end)),
        }
    }
}

impl Read for Stream<'_> {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let piece = buf.len().min(8);
        let n = self.bytes.read(&mut buf[..piece])?;
        if n == 0 && piece > 0 {
            if let Some(end) = self.end.take() {
                end()?;
            }
        }
        Ok(n)
    }
}

/// Stands in for SHA-256: the engine only ever compares hashes that others made.
pub fn hash(bytes: &[u8]) -> Hash {
    let mut out = [0; 32];
    for (lane, chunk) in out.chunks_mut(8).enumerate() {
        let mut h = 0xcbf2_9ce4_8422_2325_u64 ^ (lane as u64).wrapping_mul(0x9e37_79b9_7f4a_7c15);
        for b in bytes {
            h = (h ^ u64::from(*b)).wrapping_mul(0x0100_0000_01b3);
        }
        chunk.copy_from_slice(&(h ^ (h >> 29) ^ bytes.len() as u64).to_le_bytes());
    }
    out
}

pub fn parent(path: &str) -> Option<&str> {
    path.rsplit_once('/').map(|(dir, _)| dir)
}

pub struct Play<'a> {
    pub world: Shared,
    make: Make<'a>,
    engines: Vec<Option<Box<dyn Engine>>>,
}

impl<'a> Play<'a> {
    pub fn new(folds: bool, make: Make<'a>) -> Self {
        Play {
            world: Rc::new(RefCell::new(World::new(folds))),
            make,
            engines: vec![None, None],
        }
    }

    pub fn round(&mut self, who: usize, plan: Option<(usize, Event)>) -> Told {
        let planned = plan.is_some();
        // While the hub lists a file without a hash, the engine rightly waits with it. Such a round
        // sends nothing about that file, and whoever sits there learns nothing about it.
        let unhashed = |w: &World| w.hub.rows.values().any(|r| !r.hashed && !r.deleted);
        let waits = unhashed(&self.world.borrow());
        let now = {
            let mut w = self.world.borrow_mut();
            (w.calls, w.changing, w.plan, w.instant) = (0, 0, plan, None);
            w.time(Who::Computer(who))
        };
        let world = &self.world;
        let engine = self.engines[who].get_or_insert_with(|| (self.make)());
        let told = engine.round(
            &mut HubLink::new(world, who),
            &mut FolderLink::new(world, who),
            &mut MemoryLink::new(world, who),
            now,
        );
        let mut w = self.world.borrow_mut();
        // An event planned for a call that never came disturbed nothing.
        let quiet = !planned || w.plan.is_some();
        (w.plan, w.instant) = (None, None);
        if w.computers[who].dead {
            w.computers[who].dead = false;
            w.computers[who].disk.staged.clear();
            self.engines[who] = None;
        } else if told.finished && quiet && !waits {
            let now = w.now;
            w.notes.rounds.push((who, now));
        }
        told
    }

    pub fn act(&mut self, act: &Act) {
        {
            let mut w = self.world.borrow_mut();
            w.now += SECOND;
            match act {
                Act::Round(_) | Act::During(..) => (),
                Act::Person(who, it) => w.person(*who, it),
                Act::Offline(i) => w.computers[*i].online = false,
                Act::Online(i) => w.computers[*i].online = true,
                Act::SignIn(i) => {
                    w.computers[*i].signed_in = true;
                    w.computers[*i].told_out = false;
                }
                Act::HubReads => w.hub.read_all(),
                Act::HubPrunes => w.hub.prune(),
                Act::Backup => w.backup = Some(w.hub.clone()),
                Act::Restore => {
                    if let Some(old) = w.backup.clone() {
                        w.hub.restore(old);
                        w.forgive_only_on_box();
                    }
                }
                Act::HubEmptied => {
                    w.hub.empty();
                    w.forgive_only_on_box();
                }
                Act::HubLoses(folder) => {
                    w.hub.remove(folder);
                    w.forgive_only_on_box();
                }
                Act::HubFull(full) => w.hub_full = *full,
                Act::Unread(i, folder, bad) => {
                    let unread = &mut w.computers[*i].disk.unread;
                    unread.clear();
                    unread.extend(bad.then(|| folder.clone()));
                }
                Act::DiskGone(i, gone) => w.computers[*i].disk.gone = *gone,
                Act::MemoryLost(i) => {
                    w.computers[*i].memory = State::default();
                    self.engines[*i] = None;
                }
                Act::Swap(other) => w.identity = if *other { "box-2" } else { BOX }.into(),
            }
        }
        match act {
            Act::Round(i) => drop(self.round(*i, None)),
            Act::During(i, at, event) => drop(self.round(*i, Some((*at, event.clone())))),
            _ => (),
        }
    }

    /// Everybody is connected again, and rounds run until nothing changes. False: it never ends.
    pub fn settle(&mut self, answer: Answer) -> bool {
        {
            let mut w = self.world.borrow_mut();
            // An engine asks for a full list once a day. That has its turn here too.
            w.now += 25 * HOUR;
            w.identity = BOX.into();
            w.hub_full = false;
            for c in &mut w.computers {
                (c.online, c.signed_in, c.told_out) = (true, true, false);
                (c.disk.gone, c.disk.full) = (false, false);
                c.disk.unread.clear();
            }
        }
        let mut still = 0;
        for _ in 0..40 {
            let before = self.picture();
            for who in 0..2 {
                {
                    let mut w = self.world.borrow_mut();
                    w.now += 11 * 60 * SECOND;
                    w.hub.read_all();
                }
                if let Some(held) = self.round(who, None).held {
                    self.reply(who, &held, answer);
                }
            }
            still = if before == self.picture() {
                still + 1
            } else {
                0
            };
            // An answered list can take laps in which no file moves.
            if still == 3 {
                return true;
            }
        }
        false
    }

    pub fn reply(&mut self, who: usize, held: &Held, answer: Answer) {
        if answer == Answer::Wait {
            return;
        }
        let mut memory = MemoryLink::new(&self.world, who);
        let engine = self.engines[who].get_or_insert_with(|| (self.make)());
        let delete = answer == Answer::Delete;
        if !engine.answer(&held.code, delete, &mut memory) {
            return;
        }
        let mut w = self.world.borrow_mut();
        for (path, action) in &held.items {
            let side = if *action == Action::SetAsideHere {
                Who::Computer(who)
            } else {
                Who::Box
            };
            if !delete {
                w.notes.gone.retain(|g| g.path != path.as_str());
            } else if let Some(bytes) = w.content(side, path.as_str()) {
                w.notes.saves.insert(bytes, true); // the person had the list in front of them
            }
        }
    }

    /// Both disks and the hub's files, without revisions.
    fn picture(&self) -> Vec<Vec<(String, Body)>> {
        let w = self.world.borrow();
        vec![
            w.tree(Who::Box),
            w.tree(Who::Computer(0)),
            w.tree(Who::Computer(1)),
        ]
    }
}

/// Plays the story, lets everything settle and returns what the judge found.
pub fn tell(story: &Story, make: Make) -> Vec<Finding> {
    let mut play = Play::new(story.folds, make);
    play.world.borrow_mut().computers[0].skew = story.skew;
    for act in &story.acts {
        play.act(act);
    }
    let ended = play.settle(story.answer);
    let w = play.world.borrow();
    judge(&w, story, ended)
}

/// Leaves out acts, one at a time, while the judge still finds the same kind of fault.
pub fn shortest(story: &Story, make: Make) -> Story {
    let Some(first) = tell(story, make).first().map(|f| f.what) else {
        return story.clone();
    };
    let mut best = story.clone();
    let mut at = 0;
    while at < best.acts.len() {
        let mut less = best.clone();
        less.acts.remove(at);
        if tell(&less, make).iter().any(|f| f.what == first) {
            best = less;
            at = 0;
        } else {
            at += 1;
        }
    }
    best
}

/// Fails with the findings and the shortest story that shows them.
pub fn must_hold(story: &Story, make: Make) {
    let found = tell(story, make);
    if !found.is_empty() {
        let short = shortest(story, make);
        panic!(
            "{found:#?}\nshortest story: {short:#?}\n{:#?}",
            tell(&short, make)
        );
    }
}
