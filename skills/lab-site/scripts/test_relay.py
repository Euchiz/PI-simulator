"""Network-free test of the optional adapter. No lab installation needed."""
import contextlib
import io
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

run = runpy.run_path(str(Path(__file__).with_name("relay.py")))["run"]


class Adapter(unittest.TestCase):
    def test_preview_and_approved_feeds_only(self):
        sent = {}
        calls = []
        def call(origin,path,key,data=None):
            calls.append(path)
            if path=="/api/sync/requests":
                return {"agents":{"request":None,"exists":False}}
            if path=="/api/sync/agents":
                sent["agents"]=data
                return dict(at=data["at"],count=len(data["rows"]))
            if path=="/api/views/agents":
                return {"agents":{"snapshot":sent["agents"]}}
            raise AssertionError(path)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(run.__globals__,{
                "load_readers":lambda _:None, "READERS":{"agents":lambda _: [{"id":"synthetic"}]},
                "call":call,"get_keys":lambda:{"portal":"example"}}):
            args=["relay.py","--home",tmp,"--feeds","agents"]
            with patch.object(sys,"argv",args), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run(),0)
                self.assertIn("Preview only",out.getvalue())
                self.assertNotIn("synthetic",out.getvalue())
                self.assertFalse(calls)
                args.extend(["--origin","https://"+"synthetic.chatgpt.site","--once"])
                self.assertEqual(run(),0)
                args[-1]="--verify"
                self.assertEqual(run(),0)
                args[args.index("agents")]="supply"
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    run()
        self.assertEqual(calls,["/api/sync/requests","/api/sync/agents","/api/views/agents"])


if __name__=="__main__":
    unittest.main()
