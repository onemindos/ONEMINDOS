// SPDX-License-Identifier: Apache-2.0
use crate::path::{forbidden, valid_name, MAX_NAME};

/// A device name longer than this would eat the room for the file's own name.
const MAX_DEVICE: usize = 64;

/// The longest start of `text` within `max` bytes that ends at a whole character.
fn shorten(text: &str, max: usize) -> &str {
    let mut end = max.min(text.len());
    while !text.is_char_boundary(end) {
        end -= 1;
    }
    &text[..end]
}

/// The name for this computer's version of a clash.
///
/// Pass the clock label as YYYY-MM-DD HH.MM and check both trees for collisions.
/// If even the suffix and extension cannot fit, park rather than damage the name.
pub fn conflict_name(
    name: &str,
    device: &str,
    when: &str,
    mut taken: impl FnMut(&str) -> bool,
) -> Option<String> {
    if !valid_name(name) || !valid_name(when) {
        return None;
    }
    let dot = if name.starts_with('.') {
        None
    } else {
        name.rfind('.')
    };
    let (stem, ext) = name.split_at(dot.unwrap_or(name.len()));
    let clean: String = device.chars().filter(|&c| !forbidden(c)).collect();
    let clean = shorten(clean.trim(), MAX_DEVICE).trim_end();
    let device = if valid_name(clean) { clean } else { "device" };
    for n in 1u64.. {
        let number = if n == 1 {
            String::new()
        } else {
            format!(" {n}")
        };
        let suffix = format!(" (conflict, {device}, {when}){number}{ext}");
        let budget = MAX_NAME.checked_sub(suffix.len())?;
        let candidate = format!("{}{suffix}", shorten(stem, budget));
        if candidate != name && !taken(&candidate) {
            return Some(candidate);
        }
    }
    None
}
