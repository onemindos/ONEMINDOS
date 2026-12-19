# SPDX-License-Identifier: Apache-2.0
"""The translation startup guard must never download or start unreviewed models (#129)."""
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("libretranslate_start", ROOT / "apps/libretranslate/manifests/start.py")
START = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(START)


class LibreTranslateLauncherTests(unittest.TestCase):
    def run_guard(self, env, directions):
        package = SimpleNamespace(get_installed_packages=mock.Mock(return_value=[
            SimpleNamespace(from_code=a, to_code=b) for a, b in directions]))
        argos = SimpleNamespace(package=package)
        with mock.patch.dict(START.os.environ, env, clear=True), mock.patch.dict("sys.modules", {"argostranslate": argos}), \
                mock.patch.object(START.os, "execv") as execute, mock.patch("sys.stderr", new_callable=io.StringIO):
            result = START.main()
            final_env = dict(START.os.environ)
        return result, package, execute, final_env

    def test_unreviewed_models_never_reach_package_loader_or_entrypoint(self):
        for env in [{}, {"ONEMIND_MODEL_LICENCES_REVIEWED": "false"}]:
            with self.subTest(env=env):
                result, package, execute, _ = self.run_guard(env, [("en", "es"), ("es", "en")])
                self.assertEqual(result, 2)
                package.get_installed_packages.assert_not_called()
                execute.assert_not_called()

    def test_missing_required_direction_never_starts_or_installs(self):
        for directions in [[], [("en", "es")], [("en", "de"), ("de", "en")]]:
            with self.subTest(directions=directions):
                result, _, execute, _ = self.run_guard({"ONEMIND_MODEL_LICENCES_REVIEWED": "true"}, directions)
                self.assertEqual(result, 2)
                execute.assert_not_called()

    def test_reviewed_prepared_pair_executes_only_expected_entrypoint_without_updates(self):
        result, package, execute, env = self.run_guard({"ONEMIND_MODEL_LICENCES_REVIEWED": "true",
            "LT_UPDATE_MODELS": "true", "LT_FORCE_UPDATE_MODELS": "true", "LT_LOAD_ONLY": "all"},
            [("en", "es"), ("es", "en")])
        self.assertEqual(result, 0)
        package.get_installed_packages.assert_called_once_with()
        execute.assert_called_once_with("/app/scripts/entrypoint.sh", ["/app/scripts/entrypoint.sh"])
        self.assertEqual(env["LT_LOAD_ONLY"], "en,es")
        self.assertEqual(env["LT_UPDATE_MODELS"], "false")
        self.assertEqual(env["LT_FORCE_UPDATE_MODELS"], "false")


if __name__ == "__main__":
    unittest.main()
