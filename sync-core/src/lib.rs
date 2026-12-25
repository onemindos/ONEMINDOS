// SPDX-License-Identifier: Apache-2.0
//! The rules of the OneMind sync engine: pure decisions, no disk and no network,
//! and the three interfaces through which the engine will see the world.
#![forbid(unsafe_code)]

pub mod brake;
pub mod compare;
pub mod conflict;
pub mod path;
pub mod world;
