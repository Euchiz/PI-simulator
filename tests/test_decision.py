from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bin"))
from lab_decision import clear, enqueue, initialize, pending


class Decisions(unittest.TestCase):
    def test_deduplicate_and_clear_one_even_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            initialize(home)
            with ThreadPoolExecutor(max_workers=4) as pool:
                ids = list(pool.map(lambda _:enqueue(home,"tester","Question one?"),range(7)))
            self.assertEqual(len(set(ids)),1)
            second = enqueue(home,"other","Question one?")
            third = enqueue(home,"tester","Question two?")
            clear(home,second)
            initialize(home)
            self.assertEqual({r["id"] for r in pending(home)},{ids[0],third})
            self.assertNotEqual(enqueue(home,"other","Question one?"),second)
            with self.assertRaises(ValueError):
                clear(home,second)
            with self.assertRaises(ValueError):
                enqueue(home,"","Missing identity")
