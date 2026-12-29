"""Package only the allowlisted portable tree. Never include the user's library."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import hashlib
root=Path(__file__).resolve().parents[1]
out=root/'dist'/'DocExtract-0.7.0-win64'
target=out.with_name(out.name+'-preview.zip')
with ZipFile(target,'x',compression=ZIP_DEFLATED,compresslevel=2) as z:
    for folder in ['runtime','src','resources','models','docs','智文识别.exe']:
        p=out/folder
        assert p.exists()
        for f in ([p] if p.is_file() else p.rglob('*')):
            rel=f.relative_to(out)
            if not f.is_file() or any(x in rel.parts for x in ('__pycache__','.cache','.tmp','.git')):continue
            if 'future/backports/test/' in rel.as_posix() or f.suffix.lower() in ('.pyc','.log','.sqlite','.db','.pfx','.key'):continue
            if f.suffix.lower()=='.pem' and f.name!='cacert.pem':continue
            assert not f.is_symlink() and f.resolve().is_relative_to(out)
            z.write(f,Path(out.name)/rel)
with ZipFile(target) as z:
    assert z.testzip() is None
    print(len(z.namelist()),target.stat().st_size)
with target.open('rb') as s:
    target.with_suffix('.sha256').write_text(hashlib.file_digest(s,'sha256').hexdigest()+'  '+target.name+'\n',encoding='ascii')
