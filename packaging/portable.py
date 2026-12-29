"""Assemble a self-contained Windows directory with an isolated CPython runtime."""
import sys,shutil,subprocess,os
from pathlib import Path
root=Path(__file__).resolve().parents[1]
out=root/'dist'/'DocExtract-0.7.0-win64'
rt=out/'runtime'
base=Path(sys.base_prefix)
site=root/'.venv/Lib/site-packages'
def copy(src,dst):
    dst.parent.mkdir(exist_ok=True,parents=True)
    shutil.copy2(src,dst)
def tree(src,dst,*exclude):
    shutil.copytree(src,dst,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.git','*.pdb',*exclude))
if __name__=="__main__":
    if sys.platform!='win32' or sys.version_info[:2]!=(3,12):raise RuntimeError("Requires Windows CPython 3.12")
    out.mkdir(parents=True,exist_ok=False)
    for file in base.iterdir():
        if file.suffix in ('.dll','.exe') or file.name=='LICENSE.txt':copy(file,rt/file.name)
    tree(base/'DLLs',rt/'DLLs')
    tree(base/'Lib',rt/'Lib','site-packages','test','tests','idlelib','tkinter','ensurepip','venv')
    (rt/'python312._pth').write_text('.\nDLLs\nLib\nLib/site-packages\n../src\nimport site\n',encoding='ascii')
    dest=rt/'Lib/site-packages'
    for file in site.iterdir():
        if file.name.lower().startswith(('pip-','pyinstaller','_pyinstaller','__pycache__','~')) or file.name in ('pip','PySide6'):continue
        if file.is_dir():tree(file,dest/file.name)
        elif file.suffix not in ('.pth','.pyc'):copy(file,dest/file.name)
    qt=site/'PySide6'
    for f in qt.iterdir():
        if f.is_file() and (f.suffix=='.py' or f.name in ('QtCore.pyd','QtGui.pyd','QtWidgets.pyd','QtTest.pyd','Qt6Core.dll','Qt6Gui.dll','Qt6Widgets.dll','Qt6Test.dll','Qt6Svg.dll') or f.name.lower().startswith(('pyside6','msvcp','vcruntime','d3dcompiler'))):copy(f,dest/'PySide6'/f.name)
    for folder in ('plugins/platforms','plugins/styles','plugins/imageformats','plugins/iconengines','support'):
        if (qt/folder).exists():tree(qt/folder,dest/'PySide6'/folder)
    for f in (qt/'translations').glob('qtbase_zh_CN.qm'):copy(f,dest/'PySide6/translations'/f.name)
    for name in ('PP-OCRv5_mobile_det','PP-OCRv5_mobile_rec'):
        for ext in ('json','yml','pdiparams'):
            p=Path('models/official_models')/name/('inference.'+ext)
            copy(root/p,out/p)
    tree(root/'src/docextract',out/'src/docextract')
    for f in ('third_party.md','user_manual.md','backup_restore.md','known_issues.md'):copy(root/'docs'/f,out/'docs'/f)
    print('runtime ready')
    copy(root/'resources/doc.ico',out/'resources/doc.ico')
    for f in ('README.zh-CN.md','README.en.md'):copy(root/'packaging'/f,out/'docs'/f)
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([str(compiler),"/nologo","/target:winexe","/platform:x64","/win32icon:"+str(root/"resources/doc.ico"),"/out:"+str(out/"智文识别.exe"),str(root/"packaging/Launcher.cs")],check=True)
