import unittest

from app.handlers import notes


class NotesTest(unittest.TestCase):
    def test_add_then_list(self):
        notes.add_note("hi")
        self.assertIn("hi", notes.list_notes())


if __name__ == "__main__":
    unittest.main()
