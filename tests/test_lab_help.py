"""Keep the help index in sync with the Bash command and topic dispatchers."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


LAB = Path(__file__).resolve().parents[1] / "bin" / "lab"


class HelpIndex(unittest.TestCase):
    def test_index_covers_commands_and_help_topics(self):
        with tempfile.TemporaryDirectory() as lab_home:
            index = subprocess.check_output(
                [LAB, "help"], text=True, env={**os.environ, "LAB_HOME": lab_home}
            )
        source = LAB.read_text()
        topics, commands = source.split('case "$cmd" in')
        families = re.findall(r"^    ([a-z][a-z|]*)\)", topics, re.MULTILINE)
        listed_topics = set(re.search(r"topics: (.*)", index).group(1).split(", "))
        for aliases in families:
            self.assertTrue(listed_topics.intersection(aliases.split("|")), aliases)

        summary = index.split("  lab help <topic>")[0]
        for aliases, action in re.findall(r"^  ([a-z][a-z|]*)\) +(.+)", commands, re.MULTILINE):
            names = aliases.split("|")
            # Most grouped alternatives are aliases. Messaging forwards distinct verbs.
            for name in names if '"$cmd"' in action else names[:1]:
                self.assertRegex(summary, rf"\b{re.escape(name)}\b")


if __name__ == "__main__":
    unittest.main()
