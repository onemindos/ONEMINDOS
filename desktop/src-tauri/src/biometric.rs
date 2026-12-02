// SPDX-License-Identifier: Apache-2.0
//! Touch ID for the same deeper actions the phone guards (TASKS-G founder note 12:35 PM ET). Approving a request
//! in the tray asks the Mac for a fresh Touch ID check at that moment, in Rust, before anything is sent to the
//! box, so the page cannot skip it. Denying never asks. Nothing is remembered from an earlier unlock.
//!
//! Touch ID only, unless the owner turned on "Allow my Mac password": then the Mac's own password and Apple
//! Watch may stand in (LocalAuthentication's DeviceOwnerAuthentication). A Mac with no Touch ID and that choice
//! off refuses with words saying what to do, never a quiet pass.
//!
//! macOS only. On Windows and Linux the check is skipped (Windows Hello is a follow-up) and the box's own
//! approval rules still apply; the page says so.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::sync::Mutex;

/// Why a check did not pass. `code()` is what the page turns into words (format.js).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    Cancelled,
    NotAvailable,
    NotEnrolled,
    Lockout,
    Failed,
}

impl Refusal {
    pub fn code(self) -> &'static str {
        match self {
            Refusal::Cancelled => "touch_id_cancelled",
            Refusal::NotAvailable => "touch_id_unavailable",
            Refusal::NotEnrolled => "touch_id_not_enrolled",
            Refusal::Lockout => "touch_id_lockout",
            Refusal::Failed => "touch_id_failed",
        }
    }
}

/// `LAError` codes (LocalAuthentication/LAError.h) that matter here.
pub fn refusal_from_code(code: i64) -> Refusal {
    match code {
        -2 | -4 | -9 => Refusal::Cancelled, // userCancel, systemCancel, appCancel
        -3 => Refusal::Cancelled,           // userFallback: the person chose another way, which is not allowed
        -5 | -6 => Refusal::NotAvailable,   // passcodeNotSet, biometryNotAvailable
        -7 => Refusal::NotEnrolled,         // biometryNotEnrolled
        -8 => Refusal::Lockout,             // biometryLockout
        _ => Refusal::Failed,               // authenticationFailed (-1) and anything new
    }
}

/// `LAPolicyDeviceOwnerAuthenticationWithBiometrics` (1): Touch ID only. `LAPolicyDeviceOwnerAuthentication` (2): Touch ID, Watch or password.
pub fn policy(allow_password: bool) -> i64 {
    if allow_password {
        2
    } else {
        1
    }
}

/// Whether the tray asks Touch ID for this decision: every approval, never a denial.
pub fn needs_check(decision: &str) -> bool {
    decision == "approve"
}

/// Did the check run? `Skipped`: this platform has no check yet.
#[derive(Debug, PartialEq, Eq)]
pub enum Checked {
    Yes,
    #[cfg_attr(target_os = "macos", allow(dead_code))]
    Skipped,
}

/// The owner's choice, kept on this Mac (a plain file next to the saved boxes).
#[derive(Default, Serialize, Deserialize, Clone, Copy, PartialEq, Eq, Debug)]
pub struct DeepPrefs {
    #[serde(default)]
    pub allow_password: bool,
}

pub struct Prefs {
    path: PathBuf,
    cur: Mutex<DeepPrefs>,
}

impl Prefs {
    pub fn load(dir: PathBuf) -> Self {
        let path = dir.join("deep-actions.json");
        let cur = std::fs::read(&path).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        Prefs { path, cur: Mutex::new(cur) }
    }

    pub fn get(&self) -> DeepPrefs {
        *self.cur.lock().unwrap()
    }

    pub fn set(&self, next: DeepPrefs) -> Result<(), String> {
        if let Some(dir) = self.path.parent() {
            std::fs::create_dir_all(dir).map_err(|_| "config_write_failed".to_string())?;
        }
        let tmp = self.path.with_extension("json.tmp");
        let body = serde_json::to_vec(&next).map_err(|_| "config_write_failed".to_string())?;
        std::fs::write(&tmp, body).map_err(|_| "config_write_failed".to_string())?;
        std::fs::rename(&tmp, &self.path).map_err(|_| "config_write_failed".to_string())?;
        *self.cur.lock().unwrap() = next;
        Ok(())
    }
}

/// Ask for one fresh check. Runs on a blocking thread because the system prompt answers on its own queue.
pub async fn confirm(reason: String, allow_password: bool) -> Result<Checked, Refusal> {
    #[cfg(target_os = "macos")]
    {
        let p = policy(allow_password);
        tauri::async_runtime::spawn_blocking(move || mac::evaluate(&reason, p))
            .await
            .map_err(|_| Refusal::Failed)?
            .map(|()| Checked::Yes)
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (reason, allow_password);
        Ok(Checked::Skipped)
    }
}

#[cfg(target_os = "macos")]
mod mac {
    use super::{refusal_from_code, Refusal};
    use block2::RcBlock;
    use objc2::rc::Retained;
    use objc2::runtime::{AnyObject, Bool};
    use objc2::{class, msg_send};
    use std::ffi::CString;
    use std::sync::mpsc;

    #[link(name = "LocalAuthentication", kind = "framework")]
    extern "C" {}

    fn code_of(err: *mut AnyObject) -> i64 {
        if err.is_null() {
            return 0;
        }
        // SAFETY: a non-null NSError handed to us by LocalAuthentication.
        let code: isize = unsafe { msg_send![&*err, code] };
        code as i64
    }

    /// Can this Mac ask now? No prompt is shown. Also what the tests use to run the real Objective-C calls headless.
    #[cfg_attr(not(test), allow(dead_code))]
    pub fn can_evaluate(policy: i64) -> Result<(), Refusal> {
        // SAFETY: as in `evaluate`.
        unsafe {
            let ctx: Retained<AnyObject> = msg_send![class!(LAContext), new];
            let mut err: *mut AnyObject = std::ptr::null_mut();
            let can: Bool = msg_send![&*ctx, canEvaluatePolicy: policy as isize, error: &mut err];
            if can.as_bool() {
                Ok(())
            } else {
                let code = code_of(err);
                Err(if code == 0 { Refusal::NotAvailable } else { refusal_from_code(code) })
            }
        }
    }

    pub fn evaluate(reason: &str, policy: i64) -> Result<(), Refusal> {
        // The reason is shown on the system prompt; a NUL byte would end it early.
        let reason = CString::new(reason.replace('\0', " ")).map_err(|_| Refusal::Failed)?;
        // SAFETY: plain Objective-C calls on objects created here and kept alive until the reply arrives.
        unsafe {
            let ctx: Retained<AnyObject> = msg_send![class!(LAContext), new];
            let mut err: *mut AnyObject = std::ptr::null_mut();
            let can: Bool = msg_send![&*ctx, canEvaluatePolicy: policy as isize, error: &mut err];
            if !can.as_bool() {
                let code = code_of(err);
                return Err(if code == 0 { Refusal::NotAvailable } else { refusal_from_code(code) });
            }
            let text: Retained<AnyObject> = msg_send![class!(NSString), stringWithUTF8String: reason.as_ptr()];
            let (tx, rx) = mpsc::channel::<Result<(), Refusal>>();
            let block = RcBlock::new(move |ok: Bool, e: *mut AnyObject| {
                let _ = tx.send(if ok.as_bool() { Ok(()) } else { Err(refusal_from_code(code_of(e))) });
            });
            let _: () = msg_send![&*ctx, evaluatePolicy: policy as isize, localizedReason: &*text, reply: &*block];
            rx.recv().unwrap_or(Err(Refusal::Failed))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_approving_asks_touch_id() {
        assert!(needs_check("approve"));
        assert!(!needs_check("deny"));
        assert!(!needs_check(""));
    }

    #[test]
    fn touch_id_only_unless_the_owner_allowed_the_password() {
        assert_eq!(policy(false), 1, "biometrics only");
        assert_eq!(policy(true), 2, "owner chose to let the Mac password stand in");
    }

    #[test]
    fn la_errors_map_to_plain_refusals() {
        assert_eq!(refusal_from_code(-2), Refusal::Cancelled);
        assert_eq!(refusal_from_code(-3), Refusal::Cancelled, "choosing 'enter password' is not a pass");
        assert_eq!(refusal_from_code(-4), Refusal::Cancelled);
        assert_eq!(refusal_from_code(-5), Refusal::NotAvailable);
        assert_eq!(refusal_from_code(-6), Refusal::NotAvailable);
        assert_eq!(refusal_from_code(-7), Refusal::NotEnrolled);
        assert_eq!(refusal_from_code(-8), Refusal::Lockout);
        assert_eq!(refusal_from_code(-1), Refusal::Failed);
        assert_eq!(refusal_from_code(12345), Refusal::Failed, "anything unknown fails closed");
    }

    #[test]
    fn every_refusal_has_its_own_code() {
        let all = [Refusal::Cancelled, Refusal::NotAvailable, Refusal::NotEnrolled, Refusal::Lockout, Refusal::Failed];
        let mut codes: Vec<_> = all.iter().map(|r| r.code()).collect();
        codes.sort_unstable();
        codes.dedup();
        assert_eq!(codes.len(), all.len());
        assert!(codes.iter().all(|c| c.starts_with("touch_id_")));
    }

    #[test]
    fn the_owners_choice_is_off_by_default_and_kept() {
        let dir = std::env::temp_dir().join(format!("om-deep-{}", std::process::id()));
        let p = Prefs::load(dir.clone());
        assert!(!p.get().allow_password, "off until the owner turns it on");
        p.set(DeepPrefs { allow_password: true }).unwrap();
        assert!(Prefs::load(dir.clone()).get().allow_password, "survives a restart");
        std::fs::write(dir.join("deep-actions.json"), b"{not json").unwrap();
        assert!(!Prefs::load(dir.clone()).get().allow_password, "a damaged file is the strict default");
        let _ = std::fs::remove_dir_all(dir);
    }

    /// Runs the real LocalAuthentication call with no prompt (so it works headless, on a Mac with or without Touch ID):
    /// it must answer yes or a named refusal, never crash on the message encodings.
    #[cfg(target_os = "macos")]
    #[test]
    fn the_real_can_evaluate_call_answers_without_a_prompt() {
        for allow_password in [false, true] {
            match mac::can_evaluate(policy(allow_password)) {
                Ok(()) => {}
                Err(r) => assert!(r.code().starts_with("touch_id_"), "{r:?}"),
            }
        }
    }

    #[cfg(not(target_os = "macos"))]
    #[test]
    fn other_platforms_skip_the_check_and_say_so() {
        let r = tauri::async_runtime::block_on(confirm("x".into(), false));
        assert_eq!(r, Ok(Checked::Skipped));
    }
}
