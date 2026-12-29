"""Data operations. Writers use exclusive targets and never remove original inputs."""
import errno
import hashlib
import json
import sqlite3
import tempfile
import uuid
import zipfile
import os
from pathlib import Path
from contextlib import closing
from .library import Library
from .exports import export_document

def managed_path(lib,uid):
    path=lib.source_path(uid)
    if path.resolve().parent!=(lib.root/"library"/uid) or path.stem!="source" or path.is_symlink():
        raise ValueError("文档路径异常，已停止操作")
    return path

def delete_documents(lib,ids):
    moved=[]
    try:
        with lib.db:
            for uid in ids:
                src=managed_path(lib,uid)
                if src.exists():
                    tmp=lib.root/"staging"/(uid+".trash")
                    src.rename(tmp)
                    moved.append((src,tmp))
                lib.db.execute("DELETE FROM documents WHERE id=?",(uid,))
    except Exception:
        for src,tmp in reversed(moved):
            tmp.rename(src)
        raise
    residual=[]
    for src,tmp in moved:
        try:
            tmp.unlink()
        except OSError:
            residual.append(str(tmp))
        try:
            src.parent.rmdir()
        except OSError:
            pass
    return residual

def backup(lib,destination,notify,*,database_only=False):
    destination=Path(destination)
    if not destination.resolve().is_relative_to(lib.root.parent.parent):
        raise ValueError("请将备份保存在项目目录内")
    if destination.resolve().is_relative_to(lib.root):
        raise ValueError("备份请保存在文档库外")
    with tempfile.TemporaryDirectory(dir=lib.root/"staging") as work:
        db=Path(work)/"library.db"
        with closing(sqlite3.connect(db)) as snap:
            lib.db.backup(snap)
            if snap.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("数据库完整性校验失败")
            docs=snap.execute("SELECT id,relative_path,sha256 FROM documents").fetchall()
        needed=db.stat().st_size+sum(r[0] for r in lib.db.execute("SELECT byte_size FROM documents") if not database_only)
        import shutil
        if shutil.disk_usage(destination.parent).free<needed+1048576:
            raise OSError("备份磁盘空间不足")
        with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
            out=Path(folder)/"snapshot.zip"
            with zipfile.ZipFile(out,"x",allowZip64=True) as archive:
                from . import __version__
                from .library import utc_now
                archive.writestr("manifest.json",json.dumps(dict(version=__version__,created=utc_now(),kind="database" if database_only else "full")))
                pref=lib.root/"preferences.json"
                if pref.is_file():
                    archive.write(pref,"preferences.json")
                archive.write(db,"library.db",compress_type=zipfile.ZIP_DEFLATED)
                for i,(uid,rel,expected) in enumerate([] if database_only else docs,1):
                    notify(f"正在备份文档 {i} / {len(docs)}")
                    h=hashlib.sha256()
                    with managed_path(lib,uid).open("rb") as src,archive.open(rel,"w",force_zip64=True) as dest:
                        while block:=src.read(1024**2):
                            h.update(block)
                            dest.write(block)
                    if h.hexdigest()!=expected:
                        raise ValueError("库内副本与导入时不一致，备份已停止")

            notify("正在校验备份…")
            with zipfile.ZipFile(out) as archive:
                if archive.testzip():
                    raise ValueError("备份校验失败")
            if destination.exists():
                raise FileExistsError("同名备份已存在，请更换文件名")
            out.rename(destination)
    return len(docs)

def export_batch(lib,targets,selection,notify):
    from PySide6.QtCore import QThread
    def tick(page):
        if QThread.currentThread().isInterruptionRequested():
            raise InterruptedError("导出已取消，已完成文件保留")
        if page and (page==1 or page%25==0):
            notify(f"文档 {i}/{len(targets)} · 已处理至第 {page} 页或记录")
    results,errors=[],[]
    for i,(uid,path) in enumerate(targets,1):
        notify(f"正在导出 {i} / {len(targets)}  ·  {path.name[:35]}")
        try:
            tick(0)
            if not path.parent.is_dir():
                raise ValueError("导出目录不存在")
            if path.resolve().is_relative_to(lib.root):
                raise ValueError("请勿导出到内部数据库目录")
            from contextlib import ExitStack
            with ExitStack() as cleanup:
                part=lib.root/"staging"/("export-"+uuid.uuid4().hex+".part")
                cleanup.callback(part.unlink,missing_ok=True)
                plan=export_document(lib,uid,part,selection,tick=tick,fmt=path.suffix.lower()[1:])
                tick(0)
                if path.exists():
                    raise FileExistsError("已存在同名文件")
                try:
                    part.rename(path)
                except OSError as exc:
                    if exc.errno != errno.EXDEV and getattr(exc,"winerror",None) != 17:
                        raise
                    # Windows cannot rename between volumes. Publish only a complete copy.
                    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".zw-",suffix=".part",delete=False) as out:
                        local=Path(out.name)
                        cleanup.callback(local.unlink,missing_ok=True)
                        with part.open("rb") as source:
                            while chunk:=source.read(1024**2):
                                tick(0)
                                out.write(chunk)
                        out.flush()
                        os.fsync(out.fileno())
                    tick(0)
                    local.rename(path)
            results.append((path,len(plan.numbers),plan.skipped))
        except InterruptedError as exc:
            errors.append(str(exc))
            break
        except Exception as exc:
            errors.append(f"{path.name}  {exc}")
    return results,errors
