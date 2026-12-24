"""A first start: the page asks seven things at once while the settings file is being made."""
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _isolate  # noqa: F401  (first: tests never touch the real urPal data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import answer_memory

COLUMNS = "SELECT name FROM pragma_table_info('action_history')"


class FirstStart(unittest.TestCase):
    def file(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name) / "answers.sqlite3"

    def test_seven_questions_at_once_all_get_an_answer(self):
        # "duplicate column name: created": the question that got it was lost. When it was the version, no Connect Chrome came up that day.
        for _ in range(12):
            wrong, gate = [], threading.Barrier(7)

            def ask():
                gate.wait()
                try:
                    answer_memory.setting("updates", "on")
                except sqlite3.Error as error:
                    wrong.append(str(error))
            with patch.object(answer_memory, "DATABASE", self.file()):
                threads = [threading.Thread(target=ask) for _ in range(7)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
            self.assertEqual(wrong, [])

    def test_a_column_added_by_another_question_meanwhile_is_no_error(self):
        path, connect = self.file(), sqlite3.connect
        with closing(connect(path)) as db, db:
            db.execute("CREATE TABLE action_history (id INTEGER PRIMARY KEY, request TEXT NOT NULL, result TEXT NOT NULL, details TEXT NOT NULL)")

        class Late(sqlite3.Connection):
            def execute(self, sql, *more):
                found = super().execute(sql, *more)
                if sql.startswith("PRAGMA table_info(action_history)"):
                    found = found.fetchall()
                    with closing(connect(path)) as other, other:
                        other.execute("ALTER TABLE action_history ADD COLUMN created INTEGER")
                return found
        with patch.object(answer_memory, "DATABASE", path), patch.object(sqlite3, "connect", side_effect=lambda *a, **k: connect(*a, factory=Late, **k)):
            self.assertEqual(answer_memory.setting("updates", "on"), "on")

    def test_a_file_from_before_gets_the_missing_column_and_keeps_its_tasks(self):
        path = self.file()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE action_history (id INTEGER PRIMARY KEY, request TEXT NOT NULL, result TEXT NOT NULL, details TEXT NOT NULL)")
            db.execute("INSERT INTO action_history (request, result, details) VALUES ('wash the car', 'done', '[]')")
        with patch.object(answer_memory, "DATABASE", path):
            for _ in range(2):
                answer_memory.setting("updates", "on")
        with closing(sqlite3.connect(path)) as db:
            self.assertIn("created", [row[0] for row in db.execute(COLUMNS)])
            self.assertEqual(db.execute("SELECT request FROM action_history").fetchall(), [("wash the car",)])


if __name__ == "__main__":
    unittest.main()
