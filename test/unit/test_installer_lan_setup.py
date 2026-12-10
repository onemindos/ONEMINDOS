# SPDX-License-Identifier: Apache-2.0
"""The installer harness distinguishes owner setup from a generic HTTP 200."""

import importlib.util
from email.message import Message
from pathlib import Path
import unittest
from unittest.mock import call, patch


def load_installer():
    path = Path(__file__).resolve().parents[1] / "qemu/installer.py"
    spec = importlib.util.spec_from_file_location("qemu_installer", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class InstallerLANSetup(unittest.TestCase):
    PAGE = '<html><script crossorigin src="/assets/index-q7.js" type="module"></script></html>'
    STATUS = '{"state":"unclaimed","screen":true}'

    def setUp(self):
        self.installer = load_installer()

    def test_loads_setup_and_dashboard_module_without_credentials(self):
        with patch.object(self.installer, "http", side_effect=[(200, self.STATUS), (200, "export {};")]) as http:
            self.assertTrue(self.installer.lan_setup_ready(200, self.PAGE)[0])
        self.assertEqual(http.call_args_list, [
            call("GET", "/v1/auth/setup/status", hub=True),
            call("GET", "/assets/index-q7.js", hub=True, javascript=True),
        ])

    def test_rejects_missing_module_and_unusable_setup(self):
        cases = (
            (200, "<html>Starting up</html>", (200, self.STATUS), (200, "export {};")),
            (200, self.PAGE.replace("/assets/", "https://other.example/assets/"), (200, self.STATUS), (200, "export {};")),
            (200, self.PAGE, (200, self.STATUS), (404, "")),
            (200, self.PAGE, (200, self.STATUS), (200, "")),
            (200, self.PAGE, (503, self.STATUS), (200, "export {};")),
            (200, self.PAGE, (200, "<html>Not setup</html>"), (200, "export {};")),
            (200, self.PAGE, (200, '{"state":"ready","screen":true}'), (200, "export {};")),
            (200, self.PAGE, (200, '{"state":"unclaimed","screen":1}'), (200, "export {};")),
        )
        for code, page, status, module in cases:
            with self.subTest(code=code, page=page, status=status, module=module):
                with patch.object(self.installer, "http", side_effect=[status, module]):
                    self.assertFalse(self.installer.lan_setup_ready(code, page)[0])

    def test_module_http_check_rejects_a_successful_html_response(self):
        with patch.object(self.installer.urllib.request, "urlopen") as open_url:
            response = open_url.return_value.__enter__.return_value
            response.status = 200
            response.headers = Message()
            response.headers["Content-Type"] = "text/html"
            response.read.return_value = b"<html>Unexpected dashboard fallback</html>"
            self.assertEqual(self.installer.http("GET", "/assets/index-q7.js", hub=True, javascript=True), (0, ""))
            self.assertEqual(open_url.call_args.args[0].full_url, f"{self.installer.HUB}/assets/index-q7.js")
            response.headers.replace_header("Content-Type", "text/javascript; charset=utf-8")
            response.read.return_value = b"export {};"
            self.assertEqual(self.installer.http("GET", "/assets/index-q7.js", hub=True, javascript=True), (200, "export {};"))
