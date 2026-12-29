import os,sys,logging,msvcrt,platform
from logging.handlers import RotatingFileHandler
from pathlib import Path
from contextlib import contextmanager

@contextmanager
def lock(root,name):
    path=Path(root)
    with (path.parent/("."+path.name+"-"+name+".lock")).open("a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as e:
            raise RuntimeError("文档库正在使用，请等待上一个窗口或后台任务退出。") from e
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def configure(root,name):
    folder=root/"logs"
    folder.mkdir(exist_ok=True)
    log=logging.getLogger("local")
    handler=RotatingFileHandler(folder/(name+".log"),maxBytes=1048576,backupCount=3,encoding="utf8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    log.propagate=False
    from . import __version__
    log.info("%s start %s Python %s Win %s",name,__version__,platform.python_version(),sys.getwindowsversion().build)

def failure(module,error):
    logging.getLogger("local").error("%s %s errno=%s win=%s",module,type(error).__name__,getattr(error,"errno",None),getattr(error,"winerror",None))

def reconcile(lib):
    import re
    for path in (lib.root/"staging").glob("*.trash"):
        if not re.fullmatch("[0-9a-f-]{36}",path.stem) or path.is_symlink():
            continue
        row=lib.db.execute("SELECT sha256 FROM documents WHERE id=?",(path.stem,)).fetchone()
        if row:
            from .library import digest
            dest=lib.source_path(path.stem)
            if not dest.exists() and digest(path)==row[0]:
                path.rename(dest)

def cleanup(root,clear=False,data=None):
    # Only marked scratch products. Never follow links to a document tree.
    folder=root/".tmp"
    total=0
    import re
    staging=(data or root/"data")/"staging"
    for p in [*folder.glob("zw07-*"),*staging.glob("export-*.part")]:
        if p.is_file() and p.resolve()==p and re.fullmatch(r"(zw07-[0-9a-f]{32}\.(json|stop)|export-[0-9a-f]{32}\.part)",p.name):
            total+=p.stat().st_size
            if clear:
                p.unlink()
    return total
