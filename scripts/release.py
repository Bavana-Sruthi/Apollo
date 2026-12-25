"""Makes dist/elsewhere-<version>.zip: the committed source, and the interface already built, so that nobody needs Node.

    apps/nexus/.venv/Scripts/python.exe scripts/release.py

Only what is in the last commit goes in, so nothing that lies around in this folder can get out. It publishes nothing.
"""
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'^APP = "(.+)"', (ROOT / "apps/nexus/services/safekeeping.py").read_text(encoding="utf-8"), re.M)[1]
LEFT_OUT = re.compile(r"^(apps/nexus/(tests|benchmarks/results/(before|pages|endurance|speed)[^/]*)|apps/browser/(?!app/favicon\.ico)|\.claude|\.github|CLAUDE\.md$)")
SECRET = re.compile(rb"sk-ant-[A-Za-z0-9]{8}|ghp_[A-Za-z0-9]{20}|github_pat_[A-Za-z0-9]{20}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-{5}")


def run(*words: str, folder: Path = ROOT) -> bytes:
    tool = shutil.which(words[0]) or words[0]
    return subprocess.run([tool, *words[1:]], cwd=folder, check=True, stdout=subprocess.PIPE).stdout


def main() -> None:
    import compliance

    if (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8") != compliance.notices():
        sys.exit("THIRD_PARTY_NOTICES.md is out of date. Run scripts/compliance.py and commit it.")
    if run("git", "status", "--porcelain"):
        sys.exit("There are changes that are not committed. A release is made from a commit.")
    browser = ROOT / "apps" / "browser"
    shutil.rmtree(browser / "out", ignore_errors=True)
    run("npx", "next", "build", folder=browser)
    files: dict[str, tuple[bytes, int]] = {}
    with tarfile.open(fileobj=io.BytesIO(run("git", "archive", "--format=tar", "HEAD"))) as tar:
        for member in tar.getmembers():
            if member.isfile() and not LEFT_OUT.match(member.name):
                files[member.name] = tar.extractfile(member).read(), member.mode
    for file in sorted((browser / "out").rglob("*")):
        if file.is_file():
            files[file.relative_to(ROOT).as_posix()] = file.read_bytes(), 0o644
    commit, when = run("git", "log", "-1", "--format=%H %cI").decode().split()
    bill = json.dumps(compliance.bill(VERSION, commit, when), indent=1).encode() + b"\n"
    files["sbom.cdx.json"] = bill, 0o644
    for name, (data, _) in files.items():
        if SECRET.search(data) or Path(name).name == ".env":
            sys.exit(f"{name} looks like a secret. Nothing was made.")
    out = ROOT / "dist" / f"elsewhere-{VERSION}.zip"
    out.parent.mkdir(exist_ok=True)
    written: dict[str, bytes] = {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as new:
        for name, (data, mode) in sorted(files.items()):
            info = zipfile.ZipInfo(f"elsewhere-{VERSION}/{name}", (2026, 1, 1, 0, 0, 0))  # the same commit gives the same file
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, (mode if name != "elsewhere.sh" else 0o755) << 16
            if name.endswith((".cmd", ".ps1")):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            elif name.endswith(".sh"):
                data = data.replace(b"\r\n", b"\n")
            new.writestr(info, data)
            written[name] = data
    (out.parent / f"elsewhere-{VERSION}.cdx.json").write_bytes(bill)
    seal = hashlib.sha256(out.read_bytes()).hexdigest()
    manifest = {"name": "ELSEWHERE", "version": VERSION, "licence": "Apache-2.0", "copyright": "Copyright 2026 Bavana Sruthi", "commit": commit, "committed_at": when,
                "archive": {"name": out.name, "bytes": out.stat().st_size, "sha256": seal},
                "files": {name: hashlib.sha256(text).hexdigest() for name, text in sorted(written.items())}}
    beside = [out, out.parent / f"elsewhere-{VERSION}.cdx.json", out.parent / f"elsewhere-{VERSION}.manifest.json"]
    beside[2].write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out.parent / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n" for file in beside), encoding="ascii", newline="\n")
    notes = (ROOT / "docs" / "releases" / f"github-v{VERSION}.md").read_text(encoding="utf-8")
    (out.parent / "github-release.md").write_text(re.sub(r"<!--.*?-->\s*", "", notes, flags=re.S).replace("CHECKSUM", seal), encoding="utf-8", newline="\n")
    if missing := {"LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"} - set(files):
        print(f"{', '.join(sorted(missing))} is missing, so this must not be published.")
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB, {len(files)} files)\nsha256 {seal}")


if __name__ == "__main__":
    main()
