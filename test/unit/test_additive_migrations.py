# SPDX-License-Identifier: Apache-2.0
"""Database steps are additive only (scripts/check-additive-migrations.py; note 20 section 4, gap 2).

The old OS version may run again on data a newer one migrated (an owner's go-back after a commit keeps the data,
internal/datasnap), so a gateway schema step never drops or renames in the release that ships it. This test runs the
lint over the real tree and proves it bites on each way a DROP or RENAME can hide in a step.
"""
import importlib.util, os, textwrap, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location("additive", os.path.join(ROOT, "scripts", "check-additive-migrations.py"))
lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lint)


def scan(src):
    return lint.scan_source(textwrap.dedent(src), "core/onemind_core/x.py")


HEAD = """
            from ..store import FeatureSchema
            SCHEMA = FeatureSchema("x")
"""


class AdditiveMigrations(unittest.TestCase):
    def test_every_step_in_the_tree_is_additive(self):
        self.assertEqual(lint.scan_tree(ROOT), [])
        # The scan must actually see the stores' steps (automation, identity, core, ...), not pass on an empty walk.
        self.assertGreaterEqual(lint.count_steps(ROOT), 20)

    def test_adding_a_column_or_table_passes(self):
        self.assertEqual(scan(HEAD + """
            @SCHEMA.step(2, "new column")
            def _v2(conn):
                from sqlalchemy import text
                conn.execute(text("ALTER TABLE x_items ADD COLUMN note VARCHAR(80)"))
                conn.execute(text("CREATE TABLE IF NOT EXISTS x_more (id INTEGER PRIMARY KEY)"))
        """), [])

    def test_drop_column_is_refused(self):
        p = scan(HEAD + """
            @SCHEMA.step(3, "tidy up")
            def _v3(conn):
                conn.execute(text("ALTER TABLE x_items DROP COLUMN note"))
        """)
        self.assertEqual(len(p), 1)
        self.assertIn("step 3 (_v3) is not additive: DROP", p[0])

    def test_rename_is_refused(self):
        p = scan(HEAD + """
            @SCHEMA.step(2)
            def _v2(conn):
                conn.execute(text("alter table x_items rename column note to memo"))
        """)
        self.assertEqual(len(p), 1)
        self.assertIn("RENAME", p[0])

    def test_drop_table_in_an_f_string_is_refused(self):
        p = scan(HEAD + """
            @SCHEMA.step(2)
            def _v2(conn):
                for t in ("a", "b"):
                    conn.execute(text(f"DROP TABLE IF EXISTS {t}"))
        """)
        self.assertEqual(len(p), 1)

    def test_a_drop_hidden_in_a_module_constant_or_helper_is_refused(self):
        p = scan(HEAD + """
            _OPS = (("note", "DROP COLUMN note"),)

            def _apply(conn, sql):
                conn.execute(text(sql + " RENAME TO y_items"))

            @SCHEMA.step(2)
            def _v2(conn):
                for name, op in _OPS:
                    conn.execute(text(f"ALTER TABLE x_items {op}"))

            @SCHEMA.step(3)
            def _v3(conn):
                _apply(conn, "ALTER TABLE x_items")
        """)
        self.assertEqual(len(p), 2, p)
        self.assertIn("step 2", p[0] + p[1])
        self.assertIn("step 3", p[0] + p[1])

    def test_sqlalchemy_drop_calls_are_refused(self):
        p = scan(HEAD + """
            @SCHEMA.step(2)
            def _v2(conn):
                old_table.drop(conn)
        """)
        self.assertEqual(len(p), 1)
        self.assertIn("calls .drop()", p[0])

    def test_any_schema_name_is_checked(self):
        p = scan("""
            from ..store import FeatureSchema
            CREDENTIALS_SCHEMA = FeatureSchema("credentials")

            @CREDENTIALS_SCHEMA.step(2)
            def _v2(conn):
                conn.execute(text("DROP INDEX ix_old"))
        """)
        self.assertEqual(len(p), 1)

    def test_an_exception_needs_a_written_reason(self):
        ok = scan(HEAD + """
            # additive-exception: note has not been read since release 0.3, two releases before this step
            @SCHEMA.step(4)
            def _v4(conn):
                conn.execute(text("ALTER TABLE x_items DROP COLUMN note"))
        """)
        self.assertEqual(ok, [])
        inside = scan(HEAD + """
            @SCHEMA.step(4)
            def _v4(conn):
                # additive-exception: the 0.3 code stopped reading memo; 0.4 is the oldest a box can go back to
                conn.execute(text("ALTER TABLE x_items DROP COLUMN memo"))
        """)
        self.assertEqual(inside, [])
        short = scan(HEAD + """
            @SCHEMA.step(4)
            def _v4(conn):
                conn.execute(text("ALTER TABLE x_items DROP COLUMN note"))  # additive-exception: fine
        """)
        self.assertEqual(len(short), 1)
        self.assertIn("reason too short", short[0])

    def test_an_exception_on_another_step_does_not_cover_this_one(self):
        p = scan(HEAD + """
            # additive-exception: note has not been read since release 0.3, two releases before this step
            @SCHEMA.step(2)
            def _v2(conn):
                conn.execute(text("ALTER TABLE x_items DROP COLUMN note"))

            @SCHEMA.step(3)
            def _v3(conn):
                conn.execute(text("ALTER TABLE x_items DROP COLUMN memo"))
        """)
        self.assertEqual(len(p), 1)
        self.assertIn("step 3", p[0])

    def test_functions_that_are_not_steps_are_ignored(self):
        self.assertEqual(scan(HEAD + """
            def reset_for_tests(conn):
                conn.execute(text("DROP TABLE x_items"))

            @router.get("/rename")
            def rename_box():
                return "rename"
        """), [])


if __name__ == "__main__":
    unittest.main()
