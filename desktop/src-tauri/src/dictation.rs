// SPDX-License-Identifier: Apache-2.0
//! Dictation anywhere (founder, 2026-12-02, in 1.0): hold a global key, speak, release, and the words are typed
//! into whatever app has the focus. The speech is turned into text on the person's own box (`/v1/dictation`),
//! never in a cloud, and the box keeps each result as a private record.
//!
//! macOS asks the person for two permissions, and this file never asks silently:
//! * Microphone: the system asks the first time the key is held (`Info.plist` carries the reason).
//! * Accessibility: typing into another app is a system-level "control this computer" right. The popover
//!   explains why, and a button opens the right System Settings pane. Without it the text is shown in a
//!   banner instead of typed, so nothing is lost and nothing is typed behind the person's back.
//! A key press only ever records and types. It cannot approve anything: voice never approves.

use serde::{Deserialize, Serialize};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

pub const DEFAULT_SHORTCUT: &str = "Control+Shift+Space";
/// A tap shorter than this is an accident, not speech: nothing is sent.
pub const MIN_HOLD: Duration = Duration::from_millis(350);
/// A clip is cut here (the box accepts up to 24 MiB; one minute of 16 kHz mono is under 2 MiB).
pub const MAX_SECONDS: usize = 60;
const TARGET_RATE: u32 = 16_000;
pub const ACCESSIBILITY_PANE: &str = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility";

/// Dictation is opt-in: it listens for a global key and may type into other apps.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Settings {
    pub enabled: bool,
    pub shortcut: String,
}

impl Default for Settings {
    fn default() -> Self {
        Settings { enabled: false, shortcut: DEFAULT_SHORTCUT.into() }
    }
}

pub fn load(dir: &std::path::Path) -> Settings {
    std::fs::read(dir.join("dictation.json"))
        .ok()
        .and_then(|b| serde_json::from_slice::<Settings>(&b).ok())
        .filter(|s| valid_shortcut(&s.shortcut))
        .unwrap_or_default()
}

pub fn save(dir: &std::path::Path, s: &Settings) -> Result<(), String> {
    std::fs::create_dir_all(dir).map_err(|_| "config_write_failed".to_string())?;
    let tmp = dir.join("dictation.json.tmp");
    std::fs::write(&tmp, serde_json::to_vec_pretty(s).map_err(|_| "config_write_failed".to_string())?)
        .map_err(|_| "config_write_failed".to_string())?;
    std::fs::rename(&tmp, dir.join("dictation.json")).map_err(|_| "config_write_failed".to_string())
}

/// A global key needs at least one modifier, so a plain letter can never be taken from every app.
pub fn valid_shortcut(s: &str) -> bool {
    let parts: Vec<&str> = s.split('+').collect();
    parts.len() >= 2
        && parts.len() <= 4
        && parts.iter().all(|p| !p.is_empty() && p.chars().all(|c| c.is_ascii_alphanumeric()))
        && parts[..parts.len() - 1]
            .iter()
            .all(|m| matches!(m.to_ascii_lowercase().as_str(), "control" | "ctrl" | "alt" | "option" | "shift" | "super" | "command" | "cmd"))
}

/// What a press and a release add up to.
#[derive(Debug, PartialEq)]
pub enum Hold {
    Send,
    TooShort,
}

pub fn judge(held: Duration) -> Hold {
    if held < MIN_HOLD {
        Hold::TooShort
    } else {
        Hold::Send
    }
}

/// Mono 16 kHz, 16-bit WAV from float samples at any rate (linear resampling; speech needs no more).
pub fn wav_16k(samples: &[f32], rate: u32) -> Vec<u8> {
    let rate = rate.max(1);
    let n = ((samples.len() as u64 * TARGET_RATE as u64) / rate as u64) as usize;
    let mut pcm = Vec::with_capacity(n * 2);
    for i in 0..n {
        let pos = i as f64 * rate as f64 / TARGET_RATE as f64;
        let (a, frac) = (pos as usize, pos.fract() as f32);
        let x = samples.get(a).copied().unwrap_or(0.0);
        let y = samples.get(a + 1).copied().unwrap_or(x);
        let v = ((x + (y - x) * frac).clamp(-1.0, 1.0) * i16::MAX as f32) as i16;
        pcm.extend_from_slice(&v.to_le_bytes());
    }
    let mut out = Vec::with_capacity(44 + pcm.len());
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&(36 + pcm.len() as u32).to_le_bytes());
    out.extend_from_slice(b"WAVEfmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&1u16.to_le_bytes()); // PCM
    out.extend_from_slice(&1u16.to_le_bytes()); // mono
    out.extend_from_slice(&TARGET_RATE.to_le_bytes());
    out.extend_from_slice(&(TARGET_RATE * 2).to_le_bytes());
    out.extend_from_slice(&2u16.to_le_bytes());
    out.extend_from_slice(&16u16.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&(pcm.len() as u32).to_le_bytes());
    out.extend_from_slice(&pcm);
    out
}

pub fn base64(bytes: &[u8]) -> String {
    const T: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut s = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for c in bytes.chunks(3) {
        let n = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32;
        s.push(T[(n >> 18) as usize & 63] as char);
        s.push(T[(n >> 12) as usize & 63] as char);
        s.push(if c.len() > 1 { T[(n >> 6) as usize & 63] as char } else { '=' });
        s.push(if c.len() > 2 { T[n as usize & 63] as char } else { '=' });
    }
    s
}

/// The `POST /v1/dictation/transcribe` body. The box keeps the result as a Notes record (`save`).
pub fn clip_body(wav: &[u8]) -> serde_json::Value {
    serde_json::json!({ "audio": base64(wav), "format": "wav", "save": true })
}

/// A short, honest line for what went wrong, from the box's contract error (`reason`) or the transport.
pub fn failure_text(code: &str) -> String {
    match code {
        "engine_unavailable" => "Dictation is not set up on this box. Open OneMind, then Dictation, to see how.".into(),
        "unauthorized" => "The box did not accept this Mac's sign-in. Pair it again.".into(),
        "unreachable" => "The box could not be reached.".into(),
        "no_microphone" => "No microphone was found on this Mac.".into(),
        "no_box" => "Pair a box first: dictation runs on your own box.".into(),
        _ => "Dictation could not finish. Nothing was typed.".into(),
    }
}

/// Is this app allowed to type into other apps? Only macOS asks; elsewhere typing needs no grant.
pub fn accessibility_trusted() -> bool {
    #[cfg(target_os = "macos")]
    {
        #[link(name = "ApplicationServices", kind = "framework")]
        extern "C" {
            fn AXIsProcessTrusted() -> bool;
        }
        // SAFETY: a parameterless system call that only reads this process's trust state.
        unsafe { AXIsProcessTrusted() }
    }
    #[cfg(not(target_os = "macos"))]
    {
        true
    }
}

/// Type `text` into the focused app (call on the main thread on macOS).
pub fn type_text(text: &str) -> Result<(), String> {
    use enigo::{Enigo, Keyboard, Settings as EnigoSettings};
    let mut e = Enigo::new(&EnigoSettings::default()).map_err(|_| "typing_failed".to_string())?;
    e.text(text).map_err(|_| "typing_failed".to_string())
}

/// One JSON call to the box with its own timeout: speech can take longer than the app's 6 s status calls.
pub async fn call(
    c: &reqwest::Client,
    method: reqwest::Method,
    base: &str,
    token: &str,
    path: &str,
    body: Option<&serde_json::Value>,
) -> Result<serde_json::Value, crate::api::ApiError> {
    use crate::api::{refusal, ApiError};
    let mut req = c.request(method, format!("{base}{path}")).bearer_auth(token).timeout(Duration::from_secs(90));
    if let Some(b) = body {
        req = req.json(b);
    }
    let resp = req.send().await.map_err(|_| ApiError::Unreachable)?;
    let status = resp.status().as_u16();
    let v: serde_json::Value = resp.json().await.unwrap_or(serde_json::Value::Null);
    if (200..300).contains(&status) {
        Ok(v)
    } else {
        Err(refusal(status, &v))
    }
}

/// The reason a refusal carried (`engine_unavailable`), else the error code.
pub fn code_of(e: &crate::api::ApiError) -> String {
    match e {
        crate::api::ApiError::Refused { reason: Some(r), .. } => r.clone(),
        other => other.code(),
    }
}

/// What the app keeps while a key is held.
#[derive(Default)]
pub struct Live {
    pub settings: Mutex<Settings>,
    pub capture: Mutex<Option<(Capture, Instant)>>,
}

/// A running microphone capture on its own thread (an audio stream cannot move between threads on macOS).
pub struct Capture {
    stop: Sender<()>,
    join: JoinHandle<(Vec<f32>, u32)>,
}

impl Capture {
    pub fn finish(self) -> (Vec<f32>, u32) {
        let _ = self.stop.send(());
        self.join.join().unwrap_or((Vec::new(), TARGET_RATE))
    }
}

fn mono_into(buf: &Arc<Mutex<Vec<f32>>>, channels: usize, limit: usize, frames: impl Iterator<Item = f32>) {
    let mut b = buf.lock().unwrap();
    let mut acc = 0.0;
    let mut i = 0;
    for s in frames {
        acc += s;
        i += 1;
        if i == channels {
            if b.len() < limit {
                b.push(acc / channels as f32);
            }
            acc = 0.0;
            i = 0;
        }
    }
}

pub fn start_capture() -> Result<Capture, String> {
    use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
    let (stop, stop_rx) = channel::<()>();
    let (ready_tx, ready_rx) = channel::<Result<(), String>>();
    let join = std::thread::spawn(move || {
        let buf = Arc::new(Mutex::new(Vec::<f32>::new()));
        let built = (|| -> Result<(cpal::Stream, u32), String> {
            let device = cpal::default_host().default_input_device().ok_or("no_microphone")?;
            let cfg = device.default_input_config().map_err(|_| "no_microphone".to_string())?;
            let rate = cfg.sample_rate();
            let channels = cfg.channels() as usize;
            let limit = rate as usize * MAX_SECONDS;
            let (b, fail) = (buf.clone(), |_| ());
            let stream = match cfg.sample_format() {
                cpal::SampleFormat::F32 => device.build_input_stream(
                    cfg.config(),
                    move |d: &[f32], _| mono_into(&b, channels, limit, d.iter().copied()),
                    fail,
                    None,
                ),
                cpal::SampleFormat::I16 => device.build_input_stream(
                    cfg.config(),
                    move |d: &[i16], _| mono_into(&b, channels, limit, d.iter().map(|v| *v as f32 / 32768.0)),
                    fail,
                    None,
                ),
                cpal::SampleFormat::U16 => device.build_input_stream(
                    cfg.config(),
                    move |d: &[u16], _| mono_into(&b, channels, limit, d.iter().map(|v| (*v as f32 - 32768.0) / 32768.0)),
                    fail,
                    None,
                ),
                _ => return Err("no_microphone".into()),
            }
            .map_err(|_| "no_microphone".to_string())?;
            stream.play().map_err(|_| "no_microphone".to_string())?;
            Ok((stream, rate))
        })();
        match built {
            Ok((stream, rate)) => {
                let _ = ready_tx.send(Ok(()));
                let _ = stop_rx.recv();
                drop(stream);
                let samples = std::mem::take(&mut *buf.lock().unwrap());
                (samples, rate)
            }
            Err(e) => {
                let _ = ready_tx.send(Err(e));
                (Vec::new(), TARGET_RATE)
            }
        }
    });
    match ready_rx.recv_timeout(Duration::from_secs(5)) {
        Ok(Ok(())) => Ok(Capture { stop, join }),
        Ok(Err(e)) => Err(e),
        Err(_) => Err("no_microphone".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wav_has_a_valid_16k_mono_header_and_resamples_length() {
        let samples = vec![0.5f32; 48_000]; // one second at 48 kHz
        let wav = wav_16k(&samples, 48_000);
        assert_eq!(&wav[..4], b"RIFF");
        assert_eq!(&wav[8..16], b"WAVEfmt ");
        assert_eq!(u16::from_le_bytes([wav[22], wav[23]]), 1, "mono");
        assert_eq!(u32::from_le_bytes([wav[24], wav[25], wav[26], wav[27]]), 16_000);
        assert_eq!(u16::from_le_bytes([wav[34], wav[35]]), 16, "16-bit");
        let data = u32::from_le_bytes([wav[40], wav[41], wav[42], wav[43]]) as usize;
        assert_eq!(data, 32_000, "one second of 16 kHz 16-bit samples");
        assert_eq!(wav.len(), 44 + data);
        assert_eq!(i16::from_le_bytes([wav[44], wav[45]]), (0.5 * i16::MAX as f32) as i16);
    }

    #[test]
    fn loud_samples_are_clamped_not_wrapped() {
        let wav = wav_16k(&[3.0, -3.0, 3.0, -3.0], 16_000);
        assert_eq!(i16::from_le_bytes([wav[44], wav[45]]), i16::MAX);
        assert_eq!(i16::from_le_bytes([wav[46], wav[47]]), -i16::MAX);
    }

    #[test]
    fn base64_matches_the_standard_vectors() {
        assert_eq!(base64(b""), "");
        assert_eq!(base64(b"f"), "Zg==");
        assert_eq!(base64(b"fo"), "Zm8=");
        assert_eq!(base64(b"foo"), "Zm9v");
        assert_eq!(base64(b"foobar"), "Zm9vYmFy");
    }

    #[test]
    fn the_request_body_matches_the_box_contract() {
        let body = clip_body(b"RIFFxxxxWAVE");
        assert_eq!(body["format"], "wav");
        assert_eq!(body["save"], true);
        assert_eq!(body["audio"], base64(b"RIFFxxxxWAVE"));
    }

    #[test]
    fn an_accidental_tap_is_not_sent() {
        assert_eq!(judge(Duration::from_millis(120)), Hold::TooShort);
        assert_eq!(judge(Duration::from_millis(900)), Hold::Send);
    }

    #[test]
    fn a_global_key_needs_a_modifier_and_nothing_odd() {
        assert!(valid_shortcut(DEFAULT_SHORTCUT));
        assert!(valid_shortcut("Alt+Shift+D"));
        assert!(!valid_shortcut("Space"), "a bare key would be taken from every app");
        assert!(!valid_shortcut("A+B"), "the first part must be a modifier");
        assert!(!valid_shortcut("Control+"));
        assert!(!valid_shortcut("Control+Sh ift+X"));
    }

    #[test]
    fn settings_are_off_by_default_and_a_bad_file_falls_back() {
        let dir = std::env::temp_dir().join(format!("onemind-dictation-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(load(&dir), Settings { enabled: false, shortcut: DEFAULT_SHORTCUT.into() });
        save(&dir, &Settings { enabled: true, shortcut: "Alt+Shift+D".into() }).unwrap();
        assert_eq!(load(&dir), Settings { enabled: true, shortcut: "Alt+Shift+D".into() });
        std::fs::write(dir.join("dictation.json"), br#"{"enabled":true,"shortcut":"X"}"#).unwrap();
        assert!(!load(&dir).enabled, "an unusable key means the defaults, so it stays off");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn failures_are_plain_and_honest() {
        assert!(failure_text("engine_unavailable").contains("not set up"));
        assert!(failure_text("whatever").contains("Nothing was typed"));
    }
}
