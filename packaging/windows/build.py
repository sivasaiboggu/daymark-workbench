"""Build the Daymark installer with a pinned PSF embeddable runtime and NSIS 3.11+."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

VERSION = "3.14.11"
RUNTIME = f"python-{VERSION}-embed-amd64.zip"
URL = f"https://www.python.org/ftp/python/{VERSION}/{RUNTIME}"
# PSF download table: https://www.python.org/downloads/release/python-31411/
SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
APP = ("server.py","LICENSE","NOTICE","README.md","typed_runner/__init__.py","typed_runner/__main__.py","typed_runner/desktop.py","typed_runner/model_setup.py",
       "typed_runner/README.md","web/index.html","web/app.js","web/style.css","web/favicon.svg")
HERE = Path(__file__).resolve().parent
RELEASE = "0.2.1"
TARGET = f"Daymark-Workbench-{RELEASE}-Windows-x64-Setup.exe"


def win(value):
    return str(value).replace("/", "\\")


def compile_path(path):
    """NSIS compile-time paths follow the builder OS, unlike target install paths."""
    value = str(path)
    if any(mark in value for mark in ('"', "\r", "\n", "\0", "${", "$%{")):
        raise ValueError("Choose a build path without quotes, controls, or NSIS macro syntax.")
    return value


def compiler_args(makensis, flag, stage, recipe, output):
    definitions = {
        "DAYMARK_SETUP_ICON": recipe / "daymark.ico",
        "DAYMARK_INSTALL_FILES": stage / "install-files.nsh",
        "DAYMARK_UNINSTALL_FILES": stage / "uninstall-files.nsh",
        "OUTFILE": output,
    }
    return [makensis, flag+"V2", f"{flag}DDAYMARK_VERSION={RELEASE}",
            *(f"{flag}D{name}={compile_path(path)}" for name, path in definitions.items()),
            compile_path(recipe / "installer.nsi")]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=HERE.parent.parent)
    p.add_argument("--runtime",type=Path,help="Verified local PSF runtime ZIP; otherwise fetch from python.org")
    p.add_argument("--out",type=Path,default=Path("dist"))
    p.add_argument("--stage-parent",type=Path,help="Temporary workspace parent")
    p.add_argument("--makensis",default="makensis")
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    output = (a.out/TARGET).resolve()
    with tempfile.TemporaryDirectory(dir=a.stage_parent) as root:
        stage=Path(root).resolve()
        archive=a.runtime
        if archive is None:
            archive=stage/RUNTIME
            with urllib.request.urlopen(URL,timeout=120) as r, archive.open("wb") as f:
                shutil.copyfileobj(r,f)
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=SHA256:
            raise SystemExit("Refusing a runtime whose bytes do not match the official PSF digest.")
        bundle=stage/"payload"
        run=bundle/"runtime"
        run.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z:
            for i in z.infolist():
                if Path(i.filename).name!=i.filename or "/" in i.filename or "\\" in i.filename:
                    raise ValueError("Unexpected runtime directory entry")
                (run/i.filename).write_bytes(z.read(i))
        # The PSF runtime is untouched except for this explicit, isolated import path.
        (run/"python314._pth").write_bytes(b"python314.zip\r\n.\r\n..\\app\r\n")
        for rel in APP:
            target=bundle/"app"/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(a.source/rel,target)
        shutil.copyfile(HERE/"launcher.py",bundle/"app"/"launcher.py")
        shutil.copyfile(HERE/"daymark.ico",bundle/"daymark.ico")
        shutil.copyfile(HERE/"Windows-Guide.txt",bundle/"Windows-Guide.txt")
        files=sorted(f.relative_to(bundle) for f in bundle.rglob("*") if f.is_file())
        def location(p):
            return "$INSTDIR"+("\\"+win(p) if str(p)!="." else "")
        install=[]
        uninstall=[]
        manifest=[]
        dirs=set()
        for f in files:
            install.append(f'SetOutPath "{location(f.parent)}"')
            install.append(f'File "{compile_path(bundle/f)}"')
            uninstall.append(f'Delete "{location(f)}"')
            dirs.update(f.parents)
            manifest.append(hashlib.sha256((bundle/f).read_bytes()).hexdigest()+"  "+f.as_posix())
        for directory in sorted(dirs,key=lambda x:len(x.parts),reverse=True):
            if str(directory)!=".": uninstall.append(f'RMDir "{location(directory)}"')
        def lines(items):
            return "\n".join(items)+"\n"
        (stage/"install-files.nsh").write_text(lines(install),encoding="utf-8")
        (stage/"uninstall-files.nsh").write_text(lines(uninstall),encoding="utf-8")
        flag="/" if os.name=="nt" else "-"
        subprocess.run(compiler_args(a.makensis, flag, stage, HERE, output),check=True)
        (a.out/"installed-manifest.sha256").write_text(lines(manifest),encoding="utf-8")
        print(hashlib.sha256(output.read_bytes()).hexdigest(),output.name)

if __name__=="__main__":
    main()
