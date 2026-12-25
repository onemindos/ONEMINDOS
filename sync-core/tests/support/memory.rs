// SPDX-License-Identifier: Apache-2.0
//! The pretend memory: a `State` that survives a crash of the engine.

use super::{call, Shared};
use onemind_sync_core::world::{Change, Memory, MemoryError, State};

pub struct MemoryLink {
    world: Shared,
    who: usize,
}

impl MemoryLink {
    pub fn new(world: &Shared, who: usize) -> Self {
        MemoryLink {
            world: world.clone(),
            who,
        }
    }
}

pub fn apply(state: &mut State, change: &Change) {
    match change.clone() {
        Change::Box(id) => state.box_id = Some(id),
        Change::Remember(path, past) => drop(state.paths.insert(path, past)),
        Change::Forget(path) => drop(state.paths.remove(&path)),
        Change::Heard(heard) => drop(state.hub.insert(heard.entry.id.clone(), heard)),
        Change::DropHeard(id) => drop(state.hub.remove(&id)),
        Change::Listed { cursor, revision } => {
            (state.cursor, state.revision) = (cursor, revision);
        }
        Change::FullListAt(at) => state.full_list_at = Some(at),
        Change::Begin(path, action) => drop(state.begun.insert(path, action)),
        Change::End(path) => drop(state.begun.remove(&path)),
        Change::Deleted(at) => state.deletions.push(at),
        Change::DeletionsSince(at) => state.deletions.retain(|t| *t >= at),
        Change::Held(held) => state.held = held,
    }
}

impl Memory for MemoryLink {
    fn load(&mut self) -> Result<State, MemoryError> {
        let lost = MemoryError::Failed("no answer".into());
        call(&self.world, self.who, false, lost, |w| {
            Ok(w.computers[self.who].memory.clone())
        })
    }

    fn save(&mut self, changes: &[Change]) -> Result<(), MemoryError> {
        let lost = MemoryError::Failed("no answer".into());
        call(&self.world, self.who, false, lost, |w| {
            for change in changes {
                apply(&mut w.computers[self.who].memory, change);
            }
            Ok(())
        })
    }
}
