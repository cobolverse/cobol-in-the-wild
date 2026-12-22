#!/usr/bin/env python3
"""Build the GitHub Pages site: python3 site/build.py [--out _site]

Reads projects/*.toml and results/, the same files as the table in the README.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "harness"))
import wild  # noqa: E402

PAGE = ["index.html", "kit.css", "theme.css", "kit.js", "app.js", "fonts"]
LOG = 700  # characters of a compiler's log to keep


def result(pid, cid):
    path = ROOT / f"results/{pid}/{cid}.json"
    return json.loads(path.read_text()) if path.exists() else None


def project(pid, compilers):
    p = wild.load_project(pid)
    runs = {cid: r for cid in compilers if (r := result(pid, cid))}
    files = sorted({(row["file"], row.get("generated", False)) for r in runs.values() for row in r["rows"]})
    where = {f: i for i, (f, _) in enumerate(files)}
    plates = {}
    for cid, r in runs.items():
        rows = [None] * len(files)
        for row in r["rows"]:
            rows[where[row["file"]]] = {"ok": True} if row["ok"] else {
                "error": row["error"], "kind": wild.kind(row["error"]), "log": row.get("log", "")[:LOG]}
        plates[cid] = {"version": r["compiler_version"], "ok": r["ok"], "files": r["files"], "rows": rows,
                       "blockers": [{"kind": b["kind"], "example": b["example"], "files": b["files"]} for b in r["blockers"]]}
        for b in r["blockers"]:
            assert sum(row is not None and row.get("kind") == b["kind"] for row in rows) == b["files"], (pid, cid, b)
    reference = result(pid, "reference")
    commit = next(iter(runs.values()))["project_commit"]
    return {"id": pid, "name": p["name"], "repo": p["repo"], "license": p["license"], "commit": commit, "format": p["format"],
            "files": [{"file": f, "generated": g} for f, g in files], "plates": plates, "reference": bool(reference and reference["ok"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="_site")
    out = pathlib.Path(ap.parse_args().out).resolve()
    shutil.rmtree(out, ignore_errors=True)
    (out / "data").mkdir(parents=True)
    for name in PAGE:
        (shutil.copytree if (HERE / name).is_dir() else shutil.copy)(HERE / name, out / name)
    compilers = wild.load_compilers()
    projects = [project(f.stem, compilers) for f in (ROOT / "projects").glob("*.toml") if (ROOT / "results" / f.stem).is_dir()]
    projects.sort(key=lambda p: -len(p["files"]))

    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()

    (out / "data/site.json").write_text(json.dumps({
        "commit": git("rev-parse", "HEAD"), "compilers": [{"id": i, "name": c["name"], "url": c["url"]} for i, c in compilers.items()],
        "projects": projects}))
    print(f"built {out}: {len(projects)} projects, {sum(len(p['files']) for p in projects)} files, {len(compilers)} compilers")


if __name__ == "__main__":
    main()
