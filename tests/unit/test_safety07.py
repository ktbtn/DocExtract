import json,os,shutil,tempfile,unittest,zipfile,subprocess,sys,time
from unittest.mock import patch
from pathlib import Path
from contextlib import closing
from docextract import safety,runtime
from docextract.library import Library
from docextract.operations import backup,delete_documents
from docextract.ocr_engine import LocalOCR
from docextract.worker import offline
ROOT=Path(__file__).resolve().parents[2]
note=lambda s:None

class Safety(unittest.TestCase):
    def test_cross_volume_export(self):
        import errno
        from docextract.exports import Selection
        from docextract.operations import export_batch
        rename=Path.rename
        def across(src,dst):
            if src.parent==self.root/"staging":
                raise OSError(errno.EXDEV,"different volumes")
            return rename(src,dst)
        folder=self.top/"其他位置"
        folder.mkdir()
        dest=folder/"文档.txt"
        with patch.object(Path,"rename",across):
            ok,errors=export_batch(self.lib,[(self.uid,dest)],Selection(),note)
        self.assertFalse(errors)
        self.assertIn("金额 12.00",dest.read_text(encoding="utf8"))
        self.assertEqual(list(folder.iterdir()),[dest])
        self.assertFalse(list((self.root/"staging").glob("*.part")))
        ok,errors=export_batch(self.lib,[(self.uid,self.root/"内部.txt")],Selection(),note)
        self.assertTrue(errors)
        self.assertFalse((self.root/"内部.txt").exists())

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=ROOT/".tmp")
        self.addCleanup(tmp.cleanup)
        self.top=Path(tmp.name)
        self.root=self.top/"db"
        self.src=ROOT/"tests/ocr_probe.png"
        self.arc=self.top/"archive.zip"
        lib=self.lib=Library(self.root)
        self.addCleanup(lib.close)
        self.uid=lib.import_document(self.src).document_id
        self.pid=lib.page(self.uid,1)["id"]
        lib.save_recognition(self.pid,"original","ocr",blocks=[dict(text="original",polygon=[[0,0],[1,1]],confidence=.92)])
        lib.correct(self.pid,"金额 12.00")
        lib.extract_fields(self.pid)
        with lib.db:
            lib.db.execute("update text_blocks set checked_text='已确认'")
            lib.db.execute("insert into drafts values(?,2,'草稿')",(self.pid,))
        (self.root/"preferences.json").write_text('{"dpi":150}')
    def snapshot(self):
        backup(self.lib,self.arc,note)
        self.lib.correct(self.pid,"new")
        self.lib.close()
    def test_full(self):
        safety.batch(self.lib,[self.uid],"A","t,tt",True)
        safety.move(self.lib,[self.uid])
        self.snapshot()
        safe=safety.restore(self.root,self.arc,note)
        self.assertTrue(safe.exists())
        with closing(Library(self.root)) as lib:
            safety.check(lib.db)
            self.assertEqual(lib.draft(self.pid)["body"],"草稿")
            self.assertEqual(lib.blocks(self.pid)[0]["checked_text"],"已确认")
            self.assertEqual(lib.documents(trash=True)[0]["category"],"A")
            self.assertTrue(safety.repair(lib,self.uid))
            self.assertTrue(lib.db.execute("SELECT * FROM fields").fetchone())
            self.assertEqual(json.loads((self.root/"preferences.json").read_text())["dpi"],150)
    def test_rollback(self):
        self.snapshot()
        rename=Path.rename
        def fail(p,d):
            if p.name=="new": raise PermissionError("locked")
            return rename(p,d)
        with patch.object(Path,"rename",fail),self.assertRaises(PermissionError):
            safety.restore(self.root,self.arc,note)
        with closing(Library(self.root)) as lib:
            self.assertEqual(lib.page(self.uid,1)["current_text"],"new")
    def test_bad_archives(self):
        self.snapshot()
        for bad in ("missing","hash","version","traversal"):
            path=self.top/(bad+".zip")
            with zipfile.ZipFile(self.arc) as src,zipfile.ZipFile(path,"w") as dst:
                for name in src.namelist():
                    data=src.read(name)
                    if name.endswith("png"):
                        if bad=="missing":continue
                        if bad=="hash":data=b"x"*len(data)
                    if name=="manifest.json" and bad=="version":data=b'{"version":8}'
                    dst.writestr(name,data)
                if bad=="traversal":dst.writestr("../escape",b"bad")
            with self.assertRaises((KeyError,ValueError)):
                safety.restore(self.root,path,note)
            self.assertFalse((self.top/"escape").exists())
        with closing(Library(self.root)) as lib:
            self.assertEqual(lib.page(self.uid,1)["current_text"],"new")
    def test_db_only(self):
        backup(self.lib,self.arc,note,database_only=True)
        with self.assertRaises(ValueError):safety.restore(self.root,self.arc,note)
    def test_space(self):
        self.snapshot()
        with patch("shutil.disk_usage") as usage,self.assertRaises(OSError):
            usage.return_value.free=0
            safety.restore(self.root,self.arc,note)
    def test_auto(self):
        folder=self.top/"auto"
        dest=safety.auto(self.lib,folder,1,1,note)
        self.assertTrue(dest.exists())
        self.assertIsNone(safety.auto(self.lib,folder,1,1,note))
        os.utime(dest,(1,1))
        self.assertTrue(safety.auto(self.lib,folder,1,1,note).exists())
        self.assertFalse(dest.exists())
    def test_trash(self):
        safety.move(self.lib,[self.uid])
        self.assertFalse(self.lib.documents())
        with self.assertRaises(ValueError):self.lib.import_document(self.src)
        safety.move(self.lib,[self.uid],False)
        self.assertEqual(len(self.lib.documents(state=1)),1)
        safety.move(self.lib,[self.uid])
        delete_documents(self.lib,[self.uid])
        self.assertTrue(self.src.is_file())
        self.assertFalse(self.lib.documents(trash=True))
        safety.check(self.lib.db)
    def test_repair(self):
        self.lib.source_path(self.uid).unlink()
        self.assertFalse(safety.repair(self.lib,self.uid))
        with self.assertRaises(ValueError):safety.repair(self.lib,self.uid,__file__)
        safety.repair(self.lib,self.uid,self.src)
        self.assertTrue(safety.repair(self.lib,self.uid))
    def test_lock(self):
        with runtime.lock(self.root,"window"),self.assertRaises(RuntimeError):
            with runtime.lock(self.root,"window"):pass
    def test_crash(self):
        self.lib.close()
        code="""import os,sqlite3,sys
db=sqlite3.connect(sys.argv[1])
db.execute("INSERT INTO tasks VALUES('t',?)",(sys.argv[2],))
db.commit()
db.execute("DELETE FROM drafts")
db.execute("UPDATE pages SET current_text='lost'")
os._exit(7)"""
        raw=json.dumps(dict(mode="ocr",items=[[self.uid,1,True]],baseline=[1]))
        self.assertEqual(subprocess.run([sys.executable,"-c",code,str(self.root/"library.db"),raw]).returncode,7)
        with closing(Library(self.root)) as lib:
            safety.check(lib.db)
            self.assertTrue(lib.draft(self.pid))
            self.assertEqual(lib.page(self.uid,1)["revision"],2)
            self.assertFalse(safety.pending(lib,json.loads(lib.db.execute("select config from tasks").fetchone()[0])))
    def test_missing_model(self):
        code="""import sys
from docextract.worker import offline
sys.addaudithook(offline)
from docextract.ocr_engine import LocalOCR
try:LocalOCR(sys.argv[1])
except FileNotFoundError:sys.exit(int("paddleocr" in sys.modules))
sys.exit(1)"""
        self.assertEqual(subprocess.run([sys.executable,"-c",code,str(self.top)]).returncode,0)

    def test_field_failure_keeps_draft(self):
        self.lib.db.execute("CREATE TRIGGER reject_fields BEFORE INSERT ON fields BEGIN SELECT RAISE(ABORT,'fault'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            self.lib.correct(self.pid,"金额 23.00",extract=True)
        self.assertTrue(self.lib.draft(self.pid))
        self.assertEqual(self.lib.page(self.uid,1)["revision"],2)
    def test_staged_delete_crash(self):
        src=self.lib.source_path(self.uid)
        src.rename(self.root/"staging"/(self.uid+".trash"))
        runtime.reconcile(self.lib)
        self.assertTrue(safety.repair(self.lib,self.uid))
    def test_cleanup(self):
        out=self.root/"staging"/("export-"+"b"*32+".part")
        out.write_bytes(b"incomplete")
        keep=out.with_name("user.part")
        keep.write_bytes(b"keep")
        self.assertEqual(runtime.cleanup(self.top,True,self.root),10)
        self.assertFalse(out.exists())
        self.assertTrue(keep.exists())
        self.assertTrue(safety.repair(self.lib,self.uid))
        self.assertTrue(self.lib.draft(self.pid))
    def test_recovery_on_startup(self):
        self.lib.close()
        self.root.rename(self.root.with_name("db.rollback"))
        with closing(Library(self.root)):pass
        safety.rollback(self.root)
        with closing(Library(self.root)) as lib:
            self.assertTrue(lib.draft(self.pid))
            self.assertTrue(safety.repair(lib,self.uid))
    def test_legacy_backup(self):
        self.lib.db.executescript("DROP TABLE tasks; DROP TABLE trash; DROP INDEX ix_created; DROP INDEX ix_progress;")
        with zipfile.ZipFile(self.arc,"w") as z:
            z.write(self.root/"library.db","library.db")
            z.writestr("manifest.json",json.dumps({"documents":1,"version":1}))
            z.write(self.src,"library/"+self.uid+"/source.png")
        self.lib.close()
        safety.restore(self.root,self.arc,note)
        with closing(Library(self.root)) as lib:self.assertTrue(lib.draft(self.pid))
    def test_permission_and_occupied_export(self):
        from docextract.exports import Selection
        from docextract.operations import export_batch
        occupied=self.top/"occupied.txt"
        occupied.write_bytes(b"keep")
        ok,err=export_batch(self.lib,[(self.uid,occupied),(self.uid,self.top/"absent"/"x.txt")],Selection(),note)
        self.assertEqual(len(err),2)
        self.assertFalse(ok)
        self.assertEqual(occupied.read_bytes(),b"keep")
        with patch.object(Path,"rename",side_effect=PermissionError("busy")):
            ok,err=export_batch(self.lib,[(self.uid,self.top/"out.txt")],Selection(),note)
            self.assertTrue(err)
        self.assertFalse(list((self.root/"staging").glob("export-*")))
    def test_process_lock(self):
        code="""from docextract.runtime import lock
from pathlib import Path
import sys
try:
 with lock(Path(sys.argv[1]),"window"):sys.exit(1)
except RuntimeError:sys.exit(0)"""
        with runtime.lock(self.root,"window"):
            self.assertEqual(subprocess.run([sys.executable,"-c",code,str(self.root)]).returncode,0)

