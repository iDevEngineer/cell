from importlib.machinery import SourceFileLoader
from importlib.util import spec_from_loader, module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
loader=SourceFileLoader("cell_dashboard",str(Path(__file__).resolve().parents[1]/"bin"/"cell"))
spec=spec_from_loader(loader.name,loader)
cell=module_from_spec(spec)
loader.exec_module(cell)

class DashboardTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        p=Path(self.tmp.name)
        self.env=patch.multiple(cell,STATE=p/"state",JOBS=p/"state"/"jobs",WORKSPACES=p/"workspaces")
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.tmp.cleanup)
        cell.workspace("demo",True)
    def create_job(self,id,state,output=""):
        d=cell.JOBS/id; d.mkdir()
        cell.write_json(d/"request.json",{"id":id,"workspace":"demo","cwd":str(cell.WORKSPACES/"demo"),"argv":["/bin/echo","hello"],"timeout":5,"created":cell.iso()})
        cell.write_json(d/"status.json",{"state":state,"updated":cell.iso()})
        (d/"stdout.log").write_text(output)
    def test_empty(self):
        d=cell.dashboard()
        self.assertEqual(d["jobs"],[])
        self.assertEqual(d["selected"],"")
        self.assertEqual(d["workspaces"][0]["name"],"demo")
    def test_scoped_selected_output_and_controls(self):
        a,b="a"*32,"b"*32
        self.create_job(a,"completed","secret of other job")
        self.create_job(b,"running","live \x1b[31moutput\n")
        d=cell.dashboard(b)
        self.assertEqual(d["jobs"][0]["id"],b)
        self.assertEqual(d["selected"],b)
        self.assertNotIn("secret of other job",d["stdout"])
        self.assertNotIn("\x1b",d["stdout"])
        self.assertTrue(d["jobs"][0]["active"])
        cell.cancel(b)
        self.assertTrue(cell.dashboard(b)["jobs"][0]["cancel_requested"])
    def test_invalid_selection_does_not_fall_through_to_another_job(self):
        self.create_job("a"*32,"running","data")
        self.assertEqual(cell.dashboard("c"*32)["selected"],"")
    def test_start_json_exact_and_validated(self):
        with patch.object(cell,"start",return_value={"id":"mock"}) as start:
            self.assertEqual(cell.start_json("demo",'["/bin/echo","hello; not a shell"]'),{"id":"mock"})
            start.assert_called_once_with("demo",["/bin/echo","hello; not a shell"],120)
        with self.assertRaises(ValueError): cell.start_json("demo",'{"cmd":"echo"}')
        with self.assertRaises(ValueError): cell.start_json("demo",'"echo"')
