# SPDX-License-Identifier: Apache-2.0
"""Every fixed desktop notice has a visible, content-limited policy entry."""
import ast
from pathlib import Path
import re
import shlex
import tempfile
import unittest


LAYER = Path(__file__).resolve().parents[2] / "os/rootfs/layers/desktop-pc"
CONF = "etc/xdg/mako/onemind.conf"
OFFICE = "usr/lib/onemind/onemind-no-office"
NOTICES = (
    ("Screen lock could not be confirmed", "Try Lock again."),
    ("OneMind did not open", "Open OneMind from the strip and try again."),
    ("OneMind does not answer", "Nothing was opened. Try again in a moment."),
)
LIMITED = {"app-name=OneMind", "app-icon=", "category=", "desktop-entry=", "!actionable"}


def fixed_notice(args):
    app_name = False
    while args and args[0].startswith("--"):
        option, *args = args
        if option == "--app-name=OneMind" and not app_name:
            app_name = True
        elif not re.fullmatch(r"--expire-time=[0-9]+", option):
            raise ValueError("unsupported desktop notice option")
    if not app_name or len(args) != 2 or any(not text or any(c in text for c in ("$", "`", "\n")) for text in args):
        raise ValueError("desktop notice needs a fixed summary and body")
    return tuple(args)


def office_notices(source, lines):
    if len(lines) != 1:
        raise ValueError("expected one fixed notice in the office file helper")
    cmd = shlex.split(lines[0])
    if cmd[:2] != ["exec", "/usr/bin/notify-send"] or cmd[-2].count("$kind") != 1:
        raise ValueError("cannot read office notice")
    # The checked shell script is a closed set of literal case assignments.
    match = re.search(r"^case \$name in\n(.*?)^esac$", source, re.M | re.S)
    values = [re.fullmatch(r"  [^\n)]+\) kind=(Word|Excel|PowerPoint|OpenDocument|office) ;;", line)
              for line in match[1].splitlines()] if match else []
    if (not values or not all(values) or len(values) != 5 or
            sorted(re.findall(r"\bkind=", source)) != ["kind="] * 5 or
            {value[1] for value in values} != {"Word", "Excel", "PowerPoint", "OpenDocument", "office"}):
        raise ValueError("cannot read the fixed office notice variants")
    return [fixed_notice([*cmd[2:-2], cmd[-2].replace("$kind", value[1]), cmd[-1]]) for value in values]


def desktop_notices(layer):
    for file in sorted(layer.rglob("*")):
        if not file.is_file():
            continue
        data = file.read_bytes()
        if b"notify-send" not in data:
            continue
        source = data.decode()
        lines = [line for line in source.replace("\\\n", " ").splitlines()
                 if "notify-send" in line and not line.lstrip().startswith("#")]
        if not lines:
            continue
        if file.relative_to(layer).as_posix() == OFFICE:
            yield from office_notices(source, lines)
            continue
        tree = ast.parse(source)
        parsed = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
                first = node.elts[0]
                if isinstance(first, ast.Constant) and first.value in ("notify-send", "/usr/bin/notify-send"):
                    args = [item.value for item in node.elts[1:] if isinstance(item, ast.Constant)]
                    if len(args) != len(node.elts) - 1 or not all(isinstance(arg, str) for arg in args):
                        raise ValueError("cannot read desktop notice arguments")
                    yield fixed_notice(args)
                    parsed.add(id(first))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "notify-send" in node.value:
                if id(node) not in parsed:
                    raise ValueError("cannot read desktop notice command")


def rules(layer):
    for block in (layer / CONF).read_text().strip().split("\n\n"):
        lines = [line for line in block.splitlines() if not line.startswith("#")]
        if not lines or not lines[0].startswith('[app-name="OneMind"'):
            continue
        fields = set(shlex.split(lines[0][1:-1]))
        if not LIMITED <= fields or set(lines[1:]) != {
            r"format=%s\n%b", "invisible=0", "default-timeout=6000", "history=1",
        }:
            raise ValueError("desktop notice entry must retain its fixed policy")
        summary, body = None, None
        for field in fields - LIMITED:
            key, value = field.split("=", 1)
            if key in ("summary", "summary~") and summary is None:
                summary = (key == "summary~", value)
            elif key == "body" and body is None:
                body = value
            else:
                raise ValueError("desktop notice criteria must have a fixed body and summary")
        if summary is None or body is None:
            raise ValueError("missing desktop notice criteria")
        yield summary, body


class DesktopNotices(unittest.TestCase):
    def test_every_desktop_notice_has_a_matching_visible_entry(self):
        policy = list(rules(LAYER))
        for summary, body in desktop_notices(LAYER):
            with self.subTest(summary=summary):
                self.assertTrue(any(body == expected and
                                    (re.fullmatch(match, summary) if regex else match == summary)
                                    for (regex, match), expected in policy), "missing visible desktop notice")

    def test_lock_and_open_notices_have_exact_entries(self):
        for summary, body in NOTICES:
            self.assertIn(((False, summary), body), list(rules(LAYER)))

    def test_unreadable_notice_does_not_pass(self):
        with tempfile.TemporaryDirectory() as name:
            layer = Path(name)
            (layer / "inert.py").write_text(
                'sender(["/usr/bin/notify-send", "--app-name=OneMind", "Synthetic", variable])\n')
            with self.assertRaisesRegex(ValueError, "cannot read desktop notice arguments"):
                list(desktop_notices(layer))
