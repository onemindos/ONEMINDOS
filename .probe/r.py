from runpy import run_path
import traceback
auth = run_path("tests/soft_authenticator.py")
try:
    run_path("../test/printing/approve.py")["approved_release"](auth, "office-7", "Smoke", lambda: None)
    print("RESULT ok")
except Exception:
    traceback.print_exc()
