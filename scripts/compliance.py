"""Says what ELSEWHERE is made of, for people and for programs.

    apps/nexus/.venv/Scripts/python.exe scripts/compliance.py     (or .venv/bin/python)

Writes THIRD_PARTY_NOTICES.md, which has to go wherever the release goes, and is called by release.py for the software bill of materials
(CycloneDX 1.6). Versions and checksums come from the lock files. Which packages end up in the interface was read from its source maps;
if one is added, SHIPPED has to be brought up to date.
"""
import importlib.metadata
import json
import re
import subprocess
import tomllib
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "apps" / "browser" / "node_modules"
MIT = """Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE."""
# In the interface, and so in the release itself: name -> (licence, where its text is). React comes inside Next.js.
SHIPPED = {
    "next": ("MIT", "next/license.md"), "react": ("MIT", "next/dist/compiled/react/LICENSE"), "react-dom": ("MIT", "next/dist/compiled/react-dom/LICENSE"),
    "scheduler": ("MIT", "next/dist/compiled/scheduler/LICENSE"), "motion": ("MIT", "motion/LICENSE.md"), "framer-motion": ("MIT", "framer-motion/LICENSE.md"),
    "motion-dom": ("MIT", "motion-dom/LICENSE.md"), "motion-utils": ("MIT", "motion-utils/LICENSE.md"), "zustand": ("MIT", "zustand/LICENSE"),
    "@swc/helpers": ("Apache-2.0", "@swc/helpers/LICENSE"), "tailwindcss": ("MIT", "tailwindcss/LICENSE"),
    "@fontsource/im-fell-double-pica": ("OFL-1.1", "@fontsource/im-fell-double-pica/LICENSE"), "@fontsource/martian-mono": ("OFL-1.1", "@fontsource/martian-mono/LICENSE"),
}
# Parts of Next.js that have an author and a notice of their own, and no entry in a lock file.
WITHIN = [("core-js", "3.38.1", "MIT", "Copyright (c) 2014-2024 Denis Pushkarev (zloirock.ru)"), ("process", None, "MIT", "next/dist/compiled/process/LICENSE")]
SAID = {"@fontsource/im-fell-double-pica": "IM Fell Double Pica. The Fell Types are digitally reproduced by Igino Marini, www.iginomarini.com."}
# Fetched on the computer of whoever installs ELSEWHERE, from where it is published. Not in the release.
FETCHED = [
    {"type": "container", "name": "pgvector/pgvector", "version": "pg17", "licence": "PostgreSQL", "what": "PostgreSQL 17 with pgvector, on Debian, which has licences of its own", "url": "https://github.com/pgvector/pgvector",
     "purl": "pkg:docker/pgvector/pgvector@pg17"},
    {"type": "machine-learning-model", "name": "qwen3:4b", "version": "359d7dd4bcda", "licence": "Apache-2.0", "what": "Qwen3 4B by the Qwen team, Alibaba Cloud. The language model", "url": "https://ollama.com/library/qwen3",
     "sha256": "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"},
    {"type": "machine-learning-model", "name": "minishlab/potion-base-8M", "version": "bf8b056651a2", "licence": "MIT", "what": "Word vectors by MinishLab, for search by meaning", "url": "https://huggingface.co/minishlab/potion-base-8M",
     "sha256": "f65d0f325faadc1e121c319e2faa41170d3fa07d8c89abd48ca5358d9a223de2"},
]
NEEDED = [("uv", "MIT OR Apache-2.0", "https://github.com/astral-sh/uv"), ("Python 3.12 or later", "PSF-2.0", "https://www.python.org"), ("Ollama", "MIT", "https://github.com/ollama/ollama"),
          ("Docker Desktop", "Docker Subscription Service Agreement. Free for personal use, education, and companies with fewer than 250 people and less than 10 million US dollars a year; others need a paid plan",
           "https://www.docker.com/legal/docker-subscription-service-agreement/")]
SPDX = {"MIT License": "MIT", "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0"}


def npm() -> dict:
    return {key.rpartition("node_modules/")[2]: value for key, value in json.loads((ROOT / "apps/browser/package-lock.json").read_text(encoding="utf-8"))["packages"].items() if key}


def python_packages() -> list[dict]:
    """What NEXUS needs to run: everything its own dependencies lead to, on any system."""
    locked = {one["name"]: one for one in tomllib.loads((ROOT / "apps/nexus/uv.lock").read_text(encoding="utf-8"))["package"]}
    seen, queue = {}, [(one["name"], tuple(one.get("extra", ()))) for one in locked["nexus"]["dependencies"]]
    while queue:
        name, extras = queue.pop()
        package = locked[name]
        more = [*package.get("dependencies", []), *(one for extra in extras for one in package.get("optional-dependencies", {}).get(extra, []))]
        if name in seen and not extras:
            continue
        seen[name] = package
        queue += [(one["name"], tuple(one.get("extra", ()))) for one in more if one["name"] not in seen or one.get("extra")]
    out = []
    for name, package in sorted(seen.items()):
        try:
            about = importlib.metadata.metadata(name)
            licence = about.get("License-Expression") or next((line.rpartition("::")[2].strip() for line in about.get_all("Classifier") or [] if line.startswith("License ::")), about.get("License") or "")
        except importlib.metadata.PackageNotFoundError:
            licence = {"uvloop": "MIT OR Apache-2.0", "colorama": "BSD-3-Clause"}.get(name, "")  # only used on other systems
        if not licence:
            raise SystemExit(f"Nobody has looked up the licence of {name}.")
        out.append({"name": name, "version": package["version"], "licence": SPDX.get(licence, licence), "sha256": (package.get("sdist") or package["wheels"][0])["hash"].removeprefix("sha256:")})
    return out


def text(where: str) -> str:
    said = (MODULES / where).read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    return "\n".join(line.rstrip() for line in said.split("\n"))


def notices() -> str:
    lock, texts = npm(), {}
    for name, (licence, where) in SHIPPED.items():
        texts.setdefault(text(where), []).append((name, lock[name]["version"], licence))
    for name, version, licence, said in WITHIN:
        texts.setdefault(f"{said}\n\n{MIT}" if said.startswith("Copyright") else text(said), []).append((name, version or "", licence))
    lines = ["# Third-party notices", "", "ELSEWHERE is Copyright 2026 Bavana Sruthi, under the Apache License 2.0 (`LICENSE`, `NOTICE`). It is built with the work of others, which is listed here with its licences. This file has to stay with any copy of the release. It is written by `scripts/compliance.py`.", "",
             "## In the release", "", "Parts of these are in the files under `apps/browser/out`.", "", "| | Version | Licence |", "|---|---|---|",
             *(f"| {name} | {version} | {licence} |" for group in texts.values() for name, version, licence in group), "",
             "## Fetched when ELSEWHERE is installed", "", "Not in the release. They come from where their authors publish them, with their licences.", "", "| | Version | Licence |", "|---|---|---|",
             *(f"| [{one['name']}]({one['url']}): {one['what']} | {one['version']} | {one['licence']} |" for one in FETCHED),
             *(f"| {one['name']} (Python) | {one['version']} | {one['licence']} |" for one in python_packages()), "",
             "**psycopg** is under the LGPL 3.0. ELSEWHERE uses it as it is published, as a separate package that can be replaced: "
             "`uv pip install` another version into `apps/nexus/.venv`. **certifi** is under the MPL 2.0 and also used unchanged.", "",
             "## Programs it needs", "", "| | Licence |", "|---|---|", *(f"| [{name}]({url}) | {licence} |" for name, licence, url in NEEDED), "",
             "Names of products and companies belong to their owners, who have nothing to do with ELSEWHERE.", "", "## Texts", ""]
    for said, group in texts.items():
        names = ", ".join(name for name, _, _ in group)
        lines += [f"### {names}", "", *(f"{SAID[name]}\n" for name, _, _ in group if name in SAID), "```text", said, "```", ""]
    return "\n".join(lines)


def _licence(said: str) -> list[dict]:
    return [{"expression": said}] if " OR " in said or " AND " in said else [{"license": {"id": said}}]


def bill(version: str, commit: str, when: str) -> dict:
    lock = npm()

    def where(value: str) -> list[dict]:
        return [{"name": "elsewhere:delivered", "value": value}]

    parts = [{"type": "library", "bom-ref": f"npm:{name}", "name": name, "version": lock[name]["version"], "licenses": _licence(licence), "purl": f"pkg:npm/{name.replace('@', '%40', 1)}@{lock[name]['version']}",
              "properties": where("in the release")} for name, (licence, _) in SHIPPED.items()]
    parts += [{"type": "library", "bom-ref": f"within:{name}", "name": name, **({"version": version_} if version_ else {}), "licenses": _licence(licence), "properties": where("in the release, as a part of next")}
              for name, version_, licence, _ in WITHIN]
    parts += [{"type": "library", "bom-ref": f"pypi:{one['name']}", "name": one["name"], "version": one["version"], "licenses": _licence(one["licence"]), "purl": f"pkg:pypi/{one['name']}@{one['version']}",
               "hashes": [{"alg": "SHA-256", "content": one["sha256"]}], "properties": where("fetched when installed")} for one in python_packages()]
    parts += [{"type": one["type"], "bom-ref": one["name"], "name": one["name"], "version": one["version"], "description": one["what"], "licenses": _licence(one["licence"]),
               **({"purl": one["purl"]} if "purl" in one else {}), **({"hashes": [{"alg": "SHA-256", "content": one["sha256"]}]} if "sha256" in one else {}),
               "externalReferences": [{"type": "distribution", "url": one["url"]}], "properties": where("fetched when installed or first started")} for one in FETCHED]
    return {"$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json", "bomFormat": "CycloneDX", "specVersion": "1.6", "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'elsewhere {version} {commit}')}", "version": 1,
            "metadata": {"timestamp": when, "component": {"type": "application", "bom-ref": "elsewhere", "name": "elsewhere", "version": version, "licenses": _licence("Apache-2.0"), "copyright": "Copyright 2026 Bavana Sruthi",
                                                             "properties": [{"name": "elsewhere:commit", "value": commit}]}},
            "components": parts, "dependencies": [{"ref": "elsewhere", "dependsOn": [part["bom-ref"] for part in parts]}]}


if __name__ == "__main__":
    (ROOT / "THIRD_PARTY_NOTICES.md").write_text(notices(), encoding="utf-8", newline="\n")
    print("THIRD_PARTY_NOTICES.md")
