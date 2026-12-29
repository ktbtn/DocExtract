"""Serial worker isolated from Qt and its native DLLs."""
import sys

def offline(event, args):
    # Worker communication uses stdin/stdout and files only.
    if event=="subprocess.Popen":
        import logging,os
        exe=os.path.basename(str(args[0] or str(args[1]).split(" ")[0]).strip('"')).lower()
        logging.getLogger("local").info("child %s",exe if exe in {"where.exe","where","cmd.exe","vswhere.exe","vctip.exe","cl.exe","git.exe"} else "other")
    if event=="subprocess.Popen" and any(cmd in str(args[:2]).lower() for cmd in
            ("vswhere","vcvars","vsdevcmd","msbuild","vstelemetry","vctip.exe")):
        raise PermissionError("识别无需启动开发工具")
    if event in {"socket.connect", "socket.sendto", "socket.sendmsg",
                 "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}:
        import logging
        logging.getLogger("local").warning("blocked %s",event)
        raise PermissionError("本地识别进程禁止网络访问")

if __name__ == "__main__":
    sys.addaudithook(offline)

import json
from pathlib import Path
from .library import Library, Cancelled
from .recognition import RecognitionService

def main(job):
    config = json.loads(job.read_text(encoding="utf-8"))
    root = Path.cwd()
    lib = Library(config["data"])
    service = RecognitionService(root,lib)
    service.options=config.get("enhance",{})
    service.dpi=config.get("dpi",144)
    def report(**record):
        print("@DOC@" + json.dumps(record),flush=True)
    try:
        for i, item in enumerate(config["items"]):
            if job.with_suffix(".stop").exists():
                break
            try:
                if config["mode"]=="region":
                    from .render import render_page
                    from .imaging import crop
                    from .ocr_engine import LocalOCR
                    uid,n,box,angle=item
                    with render_page(lib.source_path(uid),n,service.dpi/72) as image:
                        with crop(image,box,angle) as part:
                            blocks=LocalOCR(root).recognize_image(part)
                    report(index=i,text="\n".join(x["text"] for x in blocks))
                elif config["mode"]=="import":
                    def progress(done,total):
                        if job.with_suffix(".stop").exists():
                            raise Cancelled()
                        if done==total or done % (8*1024**2)==0:
                            report(index=i,bytes_done=done,bytes_total=total)
                    added = lib.import_document(item,progress)
                    if job.stem.startswith("zw07-"):
                        config["offset"]=i+1
                        with lib.db:
                            lib.db.execute("UPDATE tasks SET config=? WHERE token=?",(json.dumps(config),job.stem))
                    report(index=i,doc=added.document_id,duplicate=added.duplicate)
                else:
                    uid,number,force = item
                    result=service.process_page(uid,number,force_ocr=force or not config.get("layer",True))
                    report(index=i,doc=uid,source=result["source"])
            except Cancelled:
                break
            except Exception as error:
                from .runtime import failure
                failure(config["mode"],error)
                report(index=i,error=str(error) or type(error).__name__)
    finally:
        service.close()
        lib.close()

if __name__=="__main__":
    from . import runtime
    runtime.configure(Path.cwd(),"worker")
    job=Path(sys.argv[1])
    with runtime.lock(json.loads(job.read_text(encoding="utf8"))["data"],"worker"):
        main(job)
