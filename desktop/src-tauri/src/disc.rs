// SPDX-License-Identifier: Apache-2.0
//! The OneMind disc: one state at a time, chosen by a fixed priority, the same eight states and words
//! on the phone, the hub and here (research/ONEMIND-EXPERIENCE.md §2.1; founder decision 2026-12-02: the
//! disc has 8 states and shows no numbers). This file picks the state from what the box reported and
//! draws the menu-bar icon for it. Every state also has a shape, so colour is never the only signal
//! and the template icon (one colour, the OS tints it) still tells the states apart.
//!
//! Real signals only. `working` (an agent runs a task right now) and `moving` (a Move to OneMind job)
//! are accepted but nothing sets them yet: the box has no presence summary (task X1) and `/v1/agents`
//! does not say who is running. Until it does, those two states are never drawn.

use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Disc {
    Stopped,
    Unreachable,
    Listening,
    Answering,
    Waiting,
    Working,
    Moving,
    Calm,
}

/// What the box and this computer know right now.
#[derive(Debug, Clone, Copy, Default)]
pub struct Signals {
    pub stopped: bool,
    /// False when no saved box answers.
    pub reachable: bool,
    pub listening: bool,
    pub answering: bool,
    /// A decision or a serious alert waits for the person.
    pub waiting: bool,
    pub working: bool,
    pub moving: bool,
}

/// The state to show: the first of the eight, in priority order, that applies.
pub fn pick(s: &Signals) -> Disc {
    if s.stopped {
        Disc::Stopped
    } else if !s.reachable {
        Disc::Unreachable
    } else if s.listening {
        Disc::Listening
    } else if s.answering {
        Disc::Answering
    } else if s.waiting {
        Disc::Waiting
    } else if s.working {
        Disc::Working
    } else if s.moving {
        Disc::Moving
    } else {
        Disc::Calm
    }
}

impl Disc {
    /// The short word under the disc when motion is reduced, and the tooltip's lead.
    pub fn word(self) -> &'static str {
        match self {
            Disc::Stopped => "Stopped",
            Disc::Unreachable => "Offline",
            Disc::Listening => "Listening",
            Disc::Answering => "Answering",
            Disc::Waiting => "Waiting",
            Disc::Working => "Working",
            Disc::Moving => "Moving in",
            Disc::Calm => "Calm",
        }
    }

    /// What a screen reader says (the nav contract's words).
    pub fn reader(self) -> &'static str {
        match self {
            Disc::Stopped => "OneMind. Stopped. AI agents are refused until you resume.",
            Disc::Unreachable => "OneMind. Box not reachable.",
            Disc::Listening => "Listening. Release to send.",
            Disc::Answering => "Legacy is answering.",
            Disc::Waiting => "OneMind. Decisions are waiting.",
            Disc::Working => "OneMind. AI is working.",
            Disc::Moving => "OneMind. Moving in.",
            Disc::Calm => "OneMind. All calm.",
        }
    }
}

// ---- the menu-bar icon ----

pub const SIZE: u32 = 44;
const C: f32 = 22.0;
const R: f32 = 17.0;

/// Angle of a pixel, in degrees clockwise from the top (0 = up).
fn angle(x: f32, y: f32) -> f32 {
    let (dx, dy) = (x - C, y - C);
    let a = dx.atan2(-dy).to_degrees();
    if a < 0.0 {
        a + 360.0
    } else {
        a
    }
}

/// How much of a ring of half-width `w` around radius `r` covers a pixel centre (soft edge, 0 to 1).
fn ring(d: f32, r: f32, w: f32) -> f32 {
    (w - (d - r).abs() + 0.5).clamp(0.0, 1.0)
}

fn disk(x: f32, y: f32, cx: f32, cy: f32, r: f32) -> f32 {
    (r - ((x - cx).hypot(y - cy)) + 0.5).clamp(0.0, 1.0)
}

fn square(x: f32, y: f32, cx: f32, cy: f32, half: f32) -> f32 {
    let d = (x - cx).abs().max((y - cy).abs());
    (half - d + 0.5).clamp(0.0, 1.0)
}

/// Coverage of one pixel for a state: the ring plus the state's shape cue.
fn coverage(state: Disc, x: f32, y: f32) -> f32 {
    let d = (x - C).hypot(y - C);
    let a = angle(x, y);
    let plain = ring(d, R, 2.0);
    match state {
        Disc::Calm => plain,
        // A square notch inside the ring at the top.
        Disc::Stopped => plain.max(square(x, y, C, C - 8.0, 4.0)),
        // A gap in the ring at the bottom.
        Disc::Unreachable => {
            if (a - 180.0).abs() < 28.0 {
                0.0
            } else {
                plain
            }
        }
        // Thicker ring: the voice level swells it in the app; here it is simply heavier.
        Disc::Listening => ring(d, R, 3.2),
        // One bright arc travelling: a heavy quarter on a thin ring.
        Disc::Answering => ring(d, R, 1.0).max(if a < 90.0 { ring(d, R, 3.4) } else { 0.0 }),
        // A dot inside the ring at the top.
        Disc::Waiting => plain.max(disk(x, y, C, C - 8.0, 3.2)),
        // A dotted ring: twelve arcs, every other one drawn.
        Disc::Working => {
            if ((a / 15.0) as u32) % 2 == 0 {
                plain
            } else {
                0.0
            }
        }
        // A partial arc, a little more than half.
        Disc::Moving => {
            if a < 200.0 {
                ring(d, R, 2.4)
            } else {
                0.0
            }
        }
    }
}

/// A colour that reads on both a light and a dark taskbar, for trays that cannot tint a template (Windows,
/// Linux). The shape still carries the meaning; the colour only helps.
pub fn tint(state: Disc) -> [u8; 3] {
    match state {
        Disc::Stopped => [0xD6, 0x38, 0x2F],
        Disc::Unreachable => [0x7A, 0x87, 0x94],
        Disc::Waiting => [0xE0, 0xA1, 0x00],
        Disc::Listening | Disc::Answering | Disc::Working | Disc::Moving => [0x1F, 0xA3, 0xA3],
        Disc::Calm => [0x5E, 0x6B, 0x77],
    }
}

/// The icon as 44 by 44 RGBA. `template`: black with an alpha mask, which macOS tints to the menu bar.
/// Otherwise the state's own colour. Drawn here, not shipped, so the states cannot drift from the code.
pub fn icon_rgba(state: Disc, template: bool) -> Vec<u8> {
    let rgb = if template { [0, 0, 0] } else { tint(state) };
    let mut out = Vec::with_capacity((SIZE * SIZE * 4) as usize);
    for py in 0..SIZE {
        for px in 0..SIZE {
            let a = coverage(state, px as f32 + 0.5, py as f32 + 0.5);
            out.extend_from_slice(&[rgb[0], rgb[1], rgb[2], (a * 255.0).round() as u8]);
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const ALL: [Disc; 8] = [Disc::Stopped, Disc::Unreachable, Disc::Listening, Disc::Answering, Disc::Waiting, Disc::Working, Disc::Moving, Disc::Calm];

    fn live() -> Signals {
        Signals { reachable: true, ..Signals::default() }
    }

    fn alpha(state: Disc, x: u32, y: u32) -> u8 {
        icon_rgba(state, true)[((y * SIZE + x) * 4 + 3) as usize]
    }

    #[test]
    fn nothing_going_on_is_calm_and_a_silent_box_is_offline() {
        assert_eq!(pick(&live()), Disc::Calm);
        assert_eq!(pick(&Signals::default()), Disc::Unreachable);
    }

    #[test]
    fn priority_runs_stopped_offline_listening_answering_waiting_working_moving() {
        let mut s = Signals { stopped: true, reachable: false, listening: true, answering: true, waiting: true, working: true, moving: true };
        let mut seen = Vec::new();
        for step in 0..7 {
            seen.push(pick(&s));
            match step {
                0 => s.stopped = false,
                1 => s.reachable = true,
                2 => s.listening = false,
                3 => s.answering = false,
                4 => s.waiting = false,
                _ => s.working = false,
            }
        }
        assert_eq!(seen, [Disc::Stopped, Disc::Unreachable, Disc::Listening, Disc::Answering, Disc::Waiting, Disc::Working, Disc::Moving]);
    }

    #[test]
    fn a_stop_wins_even_when_the_box_cannot_be_reached() {
        assert_eq!(pick(&Signals { stopped: true, ..Signals::default() }), Disc::Stopped);
    }

    #[test]
    fn every_state_has_its_own_picture_so_colour_is_never_the_only_signal() {
        for (i, a) in ALL.iter().enumerate() {
            for b in &ALL[i + 1..] {
                assert_ne!(icon_rgba(*a, true), icon_rgba(*b, true), "{a:?} and {b:?} look alike");
            }
        }
    }

    #[test]
    fn shape_cues_sit_where_the_design_puts_them() {
        // Bottom of the ring: drawn for Calm, a gap for Offline.
        assert!(alpha(Disc::Calm, 22, 39) > 200);
        assert_eq!(alpha(Disc::Unreachable, 22, 39), 0);
        // Inside the ring at the top: empty for Calm, filled for Waiting (dot) and Stopped (square).
        assert_eq!(alpha(Disc::Calm, 22, 14), 0);
        assert!(alpha(Disc::Waiting, 22, 14) > 200);
        assert!(alpha(Disc::Stopped, 22, 14) > 200);
        // The partial arc stops: the left side of the ring is empty for Moving in.
        assert!(alpha(Disc::Moving, 22, 5) > 200);
        assert_eq!(alpha(Disc::Moving, 5, 22), 0);
    }

    #[test]
    fn icons_are_a_template_mask_black_with_alpha_only() {
        let px = icon_rgba(Disc::Calm, true);
        assert_eq!(px.len(), (SIZE * SIZE * 4) as usize);
        assert!(px.chunks(4).all(|p| p[..3] == [0, 0, 0]));
        assert_eq!(px[3], 0, "the corner stays clear");
    }

    #[test]
    fn coloured_icons_keep_the_same_shape_and_use_the_states_colour() {
        for s in ALL {
            let (t, c) = (icon_rgba(s, true), icon_rgba(s, false));
            assert!(t.chunks(4).zip(c.chunks(4)).all(|(a, b)| a[3] == b[3]), "{s:?} alpha differs");
            assert!(c.chunks(4).filter(|p| p[3] > 0).all(|p| p[..3] == tint(s)), "{s:?}");
        }
        assert_ne!(tint(Disc::Stopped), tint(Disc::Calm));
    }

    #[test]
    fn every_state_has_words_for_reduced_motion_and_for_screen_readers() {
        for s in ALL {
            assert!(!s.word().is_empty() && s.reader().starts_with(|c: char| c.is_uppercase()), "{s:?}");
            assert!(!s.word().chars().any(|c| c.is_ascii_digit()), "no numbers on the disc");
        }
    }
}
