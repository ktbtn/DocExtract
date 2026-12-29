"""Local repository maintenance. Restore runs with all live connections closed."""
import json,os,shutil,sqlite3,tempfile,uuid,zipfile,time,logging
from contextlib import closing
from pathlib import Path
from .library import Library,SCHEMA,digest,utc_now
from .operations import backup,managed_path

def check(db):
    if db.execute("PRAGMA integrity_check").fetchone()[0]!='ok' or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("数据库或外键校验失败")

def move(lib,ids,remove=True):
    with lib.db:
        for uid in ids:
            if remove:
                lib.db.execute("INSERT OR IGNORE INTO trash VALUES(?,?)",(uid,utc_now()))
            else:
                lib.db.execute("DELETE FROM trash WHERE document_id=?",(uid,))

def batch(lib,ids,category,tag,star):
    with lib.db:
        for uid in ids:
            if category:
                lib.db.execute("UPDATE documents SET category=? WHERE id=?",(category,uid))
            if star is not None:
                lib.db.execute("UPDATE documents SET favorite=? WHERE id=?",(int(star),uid))
            for name in tag.replace("，",",").split(","):
                if name.strip():
                    lib.db.execute("INSERT OR IGNORE INTO tags VALUES(?,?)",(uid,name.strip()))

def repair(lib,uid,path=None):
    dest=managed_path(lib,uid)
    expected=lib.db.execute("SELECT sha256 FROM documents WHERE id=?",(uid,)).fetchone()[0]
    if not path:
        return dest.is_file() and digest(dest)==expected
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=lib.root/'staging') as tmp:
        part=Path(tmp)/'verified'
        shutil.copyfile(path,part)
        if digest(part)!=expected:
            raise ValueError("文件与导入时的 SHA-256 不一致，已保留现有数据")
        part.replace(dest)

def pending(lib,config):
    if config["mode"]=="import":
        return config["items"][config.get("offset",0):]
    result=[]
    for item,rev in zip(config["items"],config["baseline"],strict=True):
        uid,n,force=item
        row=lib.page(uid,n)
        if row and row["revision"]==rev and (force or row["recognition_state"]!="succeeded") and not lib.db.execute("SELECT 1 FROM trash WHERE document_id=?",(uid,)).fetchone():
            result.append(item)
    return result

def validate_db(path,legacy):
    with closing(sqlite3.connect(path)) as db,closing(sqlite3.connect(":memory:")) as reference:
        db.execute("PRAGMA trusted_schema=OFF")
        reference.executescript(SCHEMA)
        def schema(conn):
            return {name:" ".join(sql.split()) for name,sql in conn.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'")}
        known,actual=schema(reference),schema(db)
        required=set(known)-({"tasks","trash","ix_created","ix_progress"} if legacy else set())
        if not required<=actual.keys() or any(known.get(k)!=v for k,v in actual.items()):
            raise ValueError("数据库版本、表结构或索引不兼容")
        check(db)
        if db.execute("""SELECT id FROM documents d WHERE NOT EXISTS
          (SELECT 1 FROM pages WHERE document_id=d.id)""").fetchone():
            raise ValueError("缺少文档页面")
        if "tasks" in actual:
            # Never start file imports from paths embedded in an archive.
            with db:
                db.execute("DELETE FROM tasks")
        return db.execute("SELECT id,relative_path,sha256,byte_size,file_type FROM documents").fetchall()

def unpack(path,stage,notify):
    with zipfile.ZipFile(path) as archive:
        names=set(archive.namelist())
        def require(ok):
            if not ok:
                raise ValueError("备份不完整、已损坏或版本不支持")
        require(len(names)==len(archive.infolist()) and archive.getinfo("manifest.json").file_size<4096)
        meta=json.loads(archive.read("manifest.json"))
        legacy=meta.get("version")==1
        require(legacy or meta.get("version")=="0.7.0")
        kind="full" if legacy else meta["kind"]
        require(kind in ("database","full"))
        size=sum(i.file_size for i in archive.infolist())
        if shutil.disk_usage(stage).free<size+16*2**20:
            raise OSError("空间不足，无法展开备份")
        def extract(rel):
            dest=stage/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(rel) as src,dest.open("xb") as out:
                shutil.copyfileobj(src,out,1024**2)
            return dest
        docs=validate_db(extract("library.db"),legacy)
        expected={"manifest.json","library.db"}
        if legacy:
            require(meta["documents"]==len(docs))
        if "preferences.json" in names:
            require(archive.getinfo("preferences.json").file_size<1024**2)
            prefs=json.loads(extract("preferences.json").read_text(encoding="utf8"))
            require(isinstance(prefs,dict))
            expected.add("preferences.json")
        for i,(uid,rel,sha,count,ext) in enumerate(docs,1):
            require(str(uuid.UUID(uid))==uid and ext in (".pdf",".png",".jpeg",".jpg") and rel==f"library/{uid}/source{ext}")
            if kind=="full":
                notify(f"校验副本 {i}/{len(docs)}")
                require(archive.getinfo(rel).file_size==count and digest(extract(rel))==sha)
                expected.add(rel)
        require(expected==names)
        return ("0.6 格式" if legacy else meta["version"],kind,len(docs))

def rollback(root):
    old=root.with_name(root.name+".rollback")
    if not old.exists():
        return
    if not (old/"library.db").is_file() or not (old/"staging").is_dir() or not (old/"library").is_dir():
        raise ValueError("回滚目录异常，未更改现有数据")
    if root.exists():
        root.rename(root.with_name(root.name+".interrupted-"+uuid.uuid4().hex))
    old.rename(root)

def restore(root,path,notify):
    root=Path(root)
    old=root.with_name(root.name+".rollback")
    if old.exists() or Path(path).resolve().is_relative_to(root):
        raise ValueError("存在待回滚目录，或备份位于当前库内")
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage=Path(tmp)/"new"
        stage.mkdir()
        version,kind,count=unpack(path,stage,notify)
        if kind!="full":
            raise ValueError("数据库快照不含原件，仅可查验，恢复请选择完整备份")
        safe=root.parent/(root.name+"-安全-"+uuid.uuid4().hex+".zip")
        with closing(Library(root)) as current:
            check(current.db)
            tracked={current.source_path(r[0]) for r in current.db.execute("SELECT id FROM documents")}
            untracked=any(p not in tracked and not p.is_dir() for p in (root/"library").rglob("*"))
            need=sum(r[0] for r in current.db.execute("SELECT byte_size FROM documents"))+2*(root/"library.db").stat().st_size
            if shutil.disk_usage(root).free<need+16*2**20:
                raise OSError("安全备份空间不足")
            backup(current,safe,notify)
        with closing(Library(stage)) as candidate:
            check(candidate.db)
        root.rename(old)
        try:
            stage.rename(root)
            with closing(Library(root)) as opened:
                check(opened.db)
            preserve=untracked or any(x.name not in {"library","library.db","preferences.json","staging"} for x in old.iterdir()) or any((old/"staging").iterdir())
            old.rename(safe.with_suffix(".previous") if preserve else Path(tmp)/"previous")
        except BaseException:
            rollback(root)
            raise
        return safe

def auto(lib,folder,keep,hours,notify,*,probe=False):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    key=lib.root/"library.db"
    import hashlib
    prefix="Auto-"+hashlib.sha256(str(lib.root).encode()).hexdigest()[:16]+"-"
    files=sorted((p for p in folder.glob(prefix+"*.zip") if p.stem[len(prefix):].isdigit()),key=lambda p:p.stat().st_mtime,reverse=True)
    latest=max((p.stat().st_mtime for p in [key,lib.root/"preferences.json"] if p.exists()))
    if files and (time.time()-files[0].stat().st_mtime<hours*3600 or latest<=files[0].stat().st_mtime):
        return
    if probe:
        return True
    dest=folder/(prefix+str(time.time_ns())+".zip")
    backup(lib,dest,notify)
    for p in files[max(1,keep)-1:]:
        p.unlink()
    return dest
