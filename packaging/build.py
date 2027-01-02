"""Run with 64-bit Python on Windows from the repository root."""
from pathlib import Path
import os
import subprocess
import sys
import zipfile

out = Path("dist")
tools = out / "tools"
out.mkdir(exist_ok=True)
if not (tools / "bin/uv.exe").exists():
    subprocess.run([sys.executable, "-m", "pip", "install", "--target", str(tools),
                    "uv==0.14.0"], check=True)
with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for file in ["app.py", "requirements.txt", "ContractLint.cmd", "ContractLint-Web.cmd", "LICENSE",
                 "README.md", "README.en.md", *Path("contractlint").glob("*.py"),
                 *Path("examples").glob("*.txt"), *Path("examples").glob("*.json"), *Path("docs").glob("*.png")]:
        z.write(file)
    z.write(tools / "bin/uv.exe", "uv.exe")
    for name in ("LICENSE-MIT", "LICENSE-APACHE"):
        z.write(tools / "uv-0.14.0.dist-info/licenses" / name, "uv-" + name)

compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
subprocess.run([str(compiler), "/nologo", "/codepage:65001", "/platform:x64",
                "/r:System.IO.Compression.dll", "/r:System.IO.Compression.FileSystem.dll",
                "/resource:dist\\app.zip,payload", "/out:dist\\ContractLint-Setup-x64.exe",
                "packaging\\Setup.cs"], check=True)
