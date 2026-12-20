#!/usr/bin/env python3
"""cobol-in-the-wild: build outside COBOL projects with several compilers.

  wild.py fetch   PROJECT            clone the project at its pinned commit
  wild.py prepare PROJECT            run its [prepare] step (codegen etc.)
  wild.py reference PROJECT          run its own full build and tests
  wild.py run     PROJECT COMPILER   compile every source file, one at a time
  wild.py report                     rewrite the results table in README.md
  wild.py plan                       the CI matrix (every project x compiler)
  wild.py pack    PROJECT DEST       copy the [prepare] step's generated
                                     sources to DEST, same relative paths

PROJECT is a file name under projects/ without .toml; COMPILER is a table
name in compilers/compilers.toml. Results go to results/PROJECT/*.json.
Standard library only (Python 3.11+).
"""
import fnmatch
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("WILD_WORK", ROOT / "work"))
RESULTS = ROOT / "results"
TIMEOUT = int(os.environ.get("WILD_TIMEOUT", "300"))  # seconds per file


def load_project(pid):
    with open(ROOT / "projects" / f"{pid}.toml", "rb") as f:
        p = tomllib.load(f)
    p["id"] = pid
    p["dir"] = WORK / "src" / pid
    return p


def load_compilers():
    with open(ROOT / "compilers" / "compilers.toml", "rb") as f:
        return tomllib.load(f)


def sh(cmd, cwd=None, env=None, timeout=None):
    return subprocess.run(cmd, cwd=cwd, env=env, timeout=timeout, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          errors="replace")


# ---------------------------------------------------------------- fetch


def fetch(p):
    d = p["dir"]
    head = sh(["git", "-C", str(d), "rev-parse", "HEAD"])
    if head.returncode == 0 and head.stdout.strip() == p["commit"]:
        return
    d.mkdir(parents=True, exist_ok=True)
    for cmd in (["git", "init", "-q", str(d)],
                ["git", "-C", str(d), "fetch", "-q", "--depth", "1",
                 p["repo"], p["commit"]],
                ["git", "-C", str(d), "checkout", "-q", "FETCH_HEAD"]):
        r = sh(cmd)
        if r.returncode:
            sys.exit(r.stdout)


# ------------------------------------------------------------ sources


def expand(p, patterns):
    out = []
    for pat in patterns:
        out += sorted(glob.glob(str(p["dir"] / pat), recursive=True))
    return out


def sources(p):
    files = expand(p, p["sources"])
    rel = lambda f: os.path.relpath(f, p["dir"])
    files = [f for f in files
             if not any(fnmatch.fnmatch(rel(f), x) for x in p.get("exclude", []))]
    gen = expand(p, p.get("prepare", {}).get("generated", []))
    return [(rel(f), False) for f in files] + [(rel(f), True) for f in gen]


def includes(p):
    return [d for d in expand(p, p.get("copybook_dirs", [])) if os.path.isdir(d)]


def defines(p):
    return " ".join(f"{k}={v}" for k, v in p.get("defines", {}).items())


# ----------------------------------------------- expanded fixed format


def expand_fixed(p, src, dst):
    """cobc -E the file (COPY, REPLACE and >>IF done by GnuCOBOL), then
    reflow it to fixed format: code in columns 8-72, long literals continued
    with '-' in column 7. Returns None or the error text."""
    cmd = [os.environ.get("COBC", "cobc"), "-E", f"-{p.get('format', 'fixed')}"]
    for d in includes(p):
        cmd += ["-I", d]
    for kv in defines(p).split():
        cmd.append("-D" + kv)
    # the project's GnuCOBOL flags (-std=ibm and the like) shape -E too
    cmd += shlex.split(p.get("flags", {}).get("gnucobol-32", ""))
    r = subprocess.run(cmd + [src], text=True, capture_output=True,
                       errors="replace")
    if r.returncode:
        return "cobc -E: " + r.stderr.strip()
    with open(dst, "w") as f:
        for line in r.stdout.splitlines():
            if line.startswith("#"):
                continue
            for out in reflow(line.strip(), area_b=not area_a(line.strip())):
                f.write(out + "\n")
    return None


VERBS = {"GOBACK", "EXIT", "CONTINUE", "STOP", "NEXT", "ELSE"}


def area_a(text):
    """Does this cobc -E line start in Area A? cobc -E doesn't keep the
    columns (fixed-format input comes out indented by one space), so go by
    what the line is: a division or section header, a level 01/77/78 or
    file description, or a paragraph name (one word and a period)."""
    words = text.split()
    if not words:
        return False
    first = words[0].rstrip(".").upper()
    if len(words) >= 2 and words[1].rstrip(".").upper() in ("DIVISION", "SECTION"):
        return True
    if first in ("01", "1", "77", "78", "FD", "SD", "RD", "CD", "PROGRAM-ID",
                 "FUNCTION-ID", "AUTHOR", "INSTALLATION", "DATE-WRITTEN",
                 "DATE-COMPILED", "SECURITY", "SOURCE-COMPUTER",
                 "OBJECT-COMPUTER", "SPECIAL-NAMES", "REPOSITORY",
                 "FILE-CONTROL", "I-O-CONTROL"):
        return True
    if first == "END" and len(words) > 1 and words[1].upper() in ("PROGRAM", "FUNCTION"):
        return True
    return (len(words) == 1 and text.endswith(".") and first not in VERBS
            and not first.startswith("END-"))


TOKEN = re.compile(r"""[xXzZnNgGbB]?("(?:[^"]|"")*"|'(?:[^']|'')*')|\S+""")


def reflow(text, area_b=False):
    """Split one free-format line into fixed-format lines: Area A starts in
    column 8, Area B in column 12, both end in column 72. Breaks between
    tokens; a literal longer than a line is split and continued with '-' in
    column 7."""
    if not text:
        return [""]
    lines, cur, cont = [], "", False
    first = True

    def flush():
        nonlocal cur, cont, first
        lead = " " * 7 if first and not area_b else " " * 11
        if cont:
            lead = " " * 6 + "-" + " " * 4
        lines.append(lead + cur)
        cur, cont, first = "", False, False

    def room():
        return 65 if first and not area_b and not cont else 61

    for m in TOKEN.finditer(text):
        tok = m.group(0)
        if cur and len(cur) + 1 + len(tok) <= room():
            cur += " " + tok
            continue
        if cur:
            flush()
        # a literal too long for the line: fill to column 72, then go on
        # in area B of a continuation line, starting with the quote again
        while tok[-1:] in ("\"", "'") and len(tok) > room():
            n = room()
            cur = tok[:n]
            flush()
            tok, cont = tok[-1] + tok[n:], True
        cur = tok
    flush()
    return lines


# ---------------------------------------------------------- errors


LOC = re.compile(r"^\s*(?:\S+?\.(?:cob|cbl|cpy|cobol|rs|c)|<[^>]+>)?(?::\d+)+:?\s*")
WHO = re.compile(r"^(?:parse error|codegen error|error|cobol1|cobfront|ourobol|"
                 r"error\[\w+\])\s*:\s*", re.I)


def first_error(log):
    """The line most worth showing: the first one that says error (or
    panicked / not supported / unknown), file names, line numbers and tool
    prefixes removed, cut at the first '; ' (tools that list several)."""
    lines = [l for l in log.splitlines() if l.strip()]
    pick = None
    for l in lines:
        if re.search(r"\berror\b|panicked|not (yet )?supported|unsupported|"
                     r"unknown|unexpected|cannot|can't", l, re.I):
            pick = l
            break
    if pick is None:
        pick = lines[-1] if lines else "(no output)"
    pick = re.sub(r"(?:/[\w.+-]+)+/", "", pick).strip()   # directories
    for _ in range(4):                                     # stacked prefixes
        pick = WHO.sub("", LOC.sub("", pick)).strip()
        pick = re.sub(r"^line \d+:\s*", "", pick)
    pick = re.sub(r"\s+\[-W[\w-]+\]$", "", pick)        # gcobol's option tag
    return pick.split("; ")[0][:160]


def kind(err):
    """The error with names masked, so one gap counts once however many
    data items or files it hits."""
    k = re.sub(r"(['\"‘’`])[^'\"‘’`]*\1|‘[^’]*’", "'…'", err)
    k = re.sub(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b", "NAME", k)
    k = re.sub(r"\(NAME\)|\(\w+\)$", "(NAME)", k)
    k = re.sub(r"\s*\(searched [^)]*\)", "", k)
    return re.sub(r"\d+", "N", k)


# ------------------------------------------------------------- run


def run(p, cid):
    comps = load_compilers()
    c = dict(comps[cid])
    # WILD_INPUT=expanded checks the reflow itself: GnuCOBOL must still
    # compile everything from the expanded fixed-format files.
    c["input"] = os.environ.get("WILD_INPUT", c["input"])
    tag = cid if c["input"] == comps[cid]["input"] else f"{cid}@{c['input']}"
    script = ROOT / "compilers" / cid / "compile"
    env = dict(os.environ,
               WILD_FORMAT=p.get("format", "fixed"),
               WILD_INCLUDES=":".join(includes(p)),
               WILD_DEFINES=defines(p),
               WILD_DIALECT=p.get("dialect", ""),
               WILD_FLAGS=p.get("flags", {}).get(cid, ""))
    if c["input"] == "expanded":
        env.update(WILD_FORMAT="fixed", WILD_INCLUDES="", WILD_DEFINES="")
    version = sh([str(ROOT / "compilers" / cid / "version")]).stdout.strip()
    rows = []
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        for rel, generated in sources(p):
            src = str(p["dir"] / rel)
            out = Path(tmp) / "out"
            out.mkdir(exist_ok=True)
            row = {"file": rel, "generated": generated}
            if c["input"] == "expanded":
                fixed = str(Path(tmp) / (Path(rel).stem + ".cob"))
                err = expand_fixed(p, src, fixed)
                if err:
                    rows.append(row | {"ok": False, "error": first_error(err)})
                    continue
                src = fixed
            try:
                r = sh([str(script), src, str(out)], cwd=tmp, env=env,
                       timeout=TIMEOUT)
                ok, log = r.returncode == 0, r.stdout
            except subprocess.TimeoutExpired:
                ok, log = False, f"timed out after {TIMEOUT}s"
            row["ok"] = ok
            # directories can hold spaces; leave just the file names
            log = log.replace(os.path.dirname(src) + "/", "")
            log = log.replace(str(p["dir"]) + "/", "").replace(tmp + "/", "")
            if not ok:
                row["error"] = first_error(log)
                row["log"] = log[-1500:]
            rows.append(row)
            print(("ok   " if ok else "FAIL ") + rel +
                  ("" if ok else "\n     " + row["error"]), flush=True)
            for f in out.iterdir():
                f.unlink()
    blockers = {}  # kind -> {files, examples: {error: files}}
    for r in rows:
        if not r["ok"]:
            b = blockers.setdefault(kind(r["error"]), {"files": 0, "examples": {}})
            b["files"] += 1
            b["examples"][r["error"]] = b["examples"].get(r["error"], 0) + 1
    result = {
        "project": p["name"], "project_commit": p["commit"],
        "compiler": c["name"], "compiler_id": cid, "compiler_version": version,
        "input": c["input"],
        "files": len(rows), "ok": sum(r["ok"] for r in rows),
        "generated_included": any(r["generated"] for r in rows),
        "seconds": round(time.time() - t0, 1),
        "blockers": sorted(
            ({"kind": k, "files": b["files"],
              "example": max(b["examples"], key=b["examples"].get)}
             for k, b in blockers.items()), key=lambda b: -b["files"]),
        "rows": rows,
    }
    save(p, tag, result)
    print(f"{c['name']}: {result['ok']}/{result['files']} files compile")


def save(p, name, data):
    d = RESULTS / p["id"]
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"{name}.json", "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")


# ------------------------------------------------- prepare / reference


def step(p, key):
    s = p.get(key)
    if not s:
        return True
    r = sh(["bash", "-c", s["run"]], cwd=p["dir"])
    print(r.stdout[-6000:])
    return r.returncode == 0


def reference(p):
    if "reference" not in p:
        print(f"{p['name']}: no [reference] build in its manifest")
        return True
    ok = step(p, "reference")
    cid = p["reference"]["compiler"]
    version = sh([str(ROOT / "compilers" / cid / "version")]).stdout.strip()
    save(p, "reference", {"project": p["name"], "project_commit": p["commit"],
                          "compiler_id": cid, "compiler_version": version,
                          "command": p["reference"]["run"], "ok": ok})
    return ok


# ---------------------------------------------------------- report


def report():
    comps = load_compilers()
    out = []
    for pdir in sorted(RESULTS.iterdir()):
        if not pdir.is_dir():
            continue
        p = load_project(pdir.name)
        ref = {}
        if (pdir / "reference.json").exists():
            ref = json.loads((pdir / "reference.json").read_text())
        out.append(f"### [{p['name']}]({p['repo']}) "
                   f"@ [`{p['commit'][:7]}`]({p['repo']}/tree/{p['commit']}) "
                   f"({p['license']})\n")
        if ref:
            out.append(f"Its own build and tests with {comps[ref['compiler_id']]['name']}: "
                       f"**{'pass' if ref['ok'] else 'FAIL'}**.\n")
        out.append("| Compiler | Files that compile | First blocking error (files) |")
        out.append("|---|---|---|")
        for cid, c in comps.items():
            f = pdir / f"{cid}.json"  # cid@mode files are checks, not results
            if not f.exists():
                out.append(f"| [{c['name']}]({c['url']}) | not run | |")
                continue
            r = json.loads(f.read_text())
            pct = 100 * r["ok"] // r["files"] if r["files"] else 0
            b = r["blockers"][0] if r["blockers"] else None
            err = (f"`{b['example'].replace('|', '/')}` ({b['files']})"
                   if b else "none")
            missing = p.get("prepare") and not r["generated_included"]
            note = " *" if missing else ""
            out.append(f"| [{c['name']}]({c['url']}) | {r['ok']} / {r['files']} "
                       f"({pct}%){note} | {err} |")
        if p.get("prepare") and any(
                not json.loads(f.read_text()).get("generated_included", True)
                for f in pdir.glob("*.json")
                if f.name != "reference.json" and "@" not in f.name):
            out.append("\n\\* without the generated sources (the run had no "
                       "access to the project's [prepare] step).")
        out.append("")
    readme = ROOT / "README.md"
    text = readme.read_text()
    new = re.sub(r"(<!-- results:start -->\n).*?(<!-- results:end -->)",
                 lambda m: m.group(1) + "\n".join(out) + "\n" + m.group(2),
                 text, flags=re.S)
    readme.write_text(new)


def main(argv):
    if not argv:
        sys.exit(__doc__)
    cmd, *rest = argv
    if cmd == "report":
        return report()
    if cmd == "plan":
        projects = sorted(f.stem for f in (ROOT / "projects").glob("*.toml"))
        print(json.dumps({
            "projects": projects,
            "matrix": [{"project": p, "compiler": c}
                       for p in projects for c in load_compilers()]}))
        return
    p = load_project(rest[0])
    fetch(p)
    if cmd == "fetch":
        return
    if cmd == "prepare":
        sys.exit(0 if step(p, "prepare") else 1)
    if cmd == "reference":
        sys.exit(0 if reference(p) else 1)
    if cmd == "run":
        return run(p, rest[1])
    if cmd == "pack":
        import shutil
        for rel, generated in sources(p):
            if generated:
                dst = Path(rest[1]) / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p["dir"] / rel, dst)
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
