# cobol-in-the-wild

COBOL projects people actually wrote, compiled by five COBOL compilers, one
source file at a time, with a record of how far each compiler gets and what
stops it.

| Compiler | What it is |
|---|---|
| [GnuCOBOL 3.2](https://gnucobol.sourceforge.io/) | the reference: COBOL to C, Ubuntu 26.04's `gnucobol3` |
| [gcobol 16](https://gcc.gnu.org/onlinedocs/gcc-16.1.0/gcobol/) | GCC's COBOL front end, Ubuntu 26.04's `gcobol-16` |
| [ferrobol](https://github.com/iladin/ferrobol) | COBOL to bytecode and native code, in Rust, on cobfront |
| [ourobol](https://github.com/iladin/ourobol) | the self-hosting COBOL-to-C compiler written in COBOL |
| [cobol2rust](https://github.com/iladin/cobol2rust) | COBOL to Rust, one Python file, on cobfront |

The projects are used unmodified, pinned to a commit, under their own
licenses. Nothing from them is copied into this repository; CI fetches them.

## Results

The table is rewritten by `harness/wild.py report` (CI does it on `main`).
"Files that compile" counts each source file compiled on its own, with the
project's copybook directories and defines. The error is the most common
first error, with the number of files it stops.

<!-- results:start -->
### [CobolCraft](https://github.com/meyfa/CobolCraft) @ [`e8c420d`](https://github.com/meyfa/CobolCraft/tree/e8c420df7a901b51b10c70bc08b56af7310d00f2) (MIT)

| Compiler | Files that compile | First blocking error (files) |
|---|---|---|
| [GnuCOBOL 3.2](https://gnucobol.sourceforge.io/) | 178 / 178 (100%) * | none |
| [gcobol 16](https://gcc.gnu.org/onlinedocs/gcc-16.1.0/gcobol/) | 130 / 178 (73%) * | `no such function: STORED-CHAR-LENGTH` (31) |
| [ferrobol](https://github.com/iladin/ferrobol) | 0 / 178 (0%) * | `unexpected 'BINARY-LONG-LONG' in a data description entry` (55) |
| [ourobol](https://github.com/iladin/ourobol) | 0 / 178 (0%) * | `hexadecimal literals are not supported` (49) |
| [cobol2rust](https://github.com/iladin/cobol2rust) | 7 / 178 (3%) * | `copybook DD-PACKET not found (searched play, copy, copylib)` (127) |

\* without the generated sources (the run had no access to the project's [prepare] step).

<!-- results:end -->

### CobolCraft: what stops each compiler

GnuCOBOL 3.2 is what CobolCraft is written for. Every file compiles, and
the project's own build (code generation from Mojang's `server.jar`, the
server binary, its unit tests) runs in CI's `prepare` job.

**gcobol 16** gets furthest. Read with `-dialect gnu -Wno-call-literal`,
what is left is GnuCOBOL extensions plus one crash:

- `FUNCTION STORED-CHAR-LENGTH` (a GnuCOBOL intrinsic): 31 files.
- Bitwise operators `B-AND`, `B-OR`, `B-SHIFT-L`, `B-SHIFT-R` in `COMPUTE`: 6 files.
- Hexadecimal numeric literals `H'05'` (read as a data item named `H`): 3 files.
- `LOCATION` taken as a reserved word, so a data item of that name is a syntax error: 3 files.
- `PROCEDURE DIVISION CHAINING`: 1 file (`codegen.cob`).
- `MOVE` from an index to a numeric item: 1 file.
- **Internal compiler error** in `parser_perform_inline_times` on
  `PERFORM PATTERN-SLOT-OPTIONS(MULTI-CHOICE-SLOT-INDEX) TIMES`
  (`src/parsers/recipe/shaped.cob`), worth reporting upstream.

**ferrobol** and **cobol2rust** both read through cobfront, so its gaps
stop both first:

- `BINARY-LONG-LONG` (GnuCOBOL's other name for `BINARY-DOUBLE`): 55 files.
  Fixed in [cobfront#4](https://github.com/iladin/cobfront/pull/4); both
  compilers need a cobfront pin bump to see it.
- `OCCURS` with a level-78 constant as the count (`OCCURS PLAYER-CAPACITY TIMES`): 40 files.
- `>>IF` conditional compilation, and no `-D` to define `GCVERSION`: 8 files.

Then ferrobol's own: `FUNCTION TRIM` outside `COMPUTE` (21), `ANY LENGTH`
linkage items, `PROGRAM-POINTER`, `FLOAT-LONG`/`FLOAT-SHORT` and `EXTERNAL`.
cobol2rust's own: `LINKAGE SECTION` (39 files), more than one program per
file (13), `USAGE POINTER`/`FLOAT`, `INITIALIZE`. cobol2rust ignored `-I`
with its default backend, so every file stopped at "copybook not found";
that is fixed in [cobol2rust#18](https://github.com/iladin/cobol2rust/pull/18),
which moves its blockers to the ones above (7 files compile either way).

**ourobol** reads fixed format without `COPY`, so it gets each file after
`cobc -E` (copybooks and `>>IF` expanded) reflowed to fixed format. CI
checks the reflow by compiling every expanded file with GnuCOBOL again.
What stops it: hexadecimal literals `X'..'` (49 files), level 78 (43),
`LINKAGE SECTION` (34), `PROGRAM-POINTER` and other USAGEs, `EXTERNAL`,
`GLOBAL`, `LOCAL-STORAGE`.

Every CobolCraft file is a subprogram called from `main.cob` and uses
linkage items, so `LINKAGE SECTION` and `CALL ... USING` are the gate for
cobol2rust and ourobol, which don't have them yet.

## Adding a project

1. Write `projects/NAME.toml`: repo, commit, license, format, source globs,
   copybook dirs, defines. `projects/cobolcraft.toml` has every field, with
   comments. `[prepare]` (code generation) and `[reference]` (the project's
   own build) are optional.
2. Push. The `wild` workflow picks it up: `plan` builds the matrix from
   `projects/*.toml` and `compilers/compilers.toml`.

## Adding a compiler

1. Add a table to `compilers/compilers.toml`.
2. Add `compilers/ID/compile` (compiles one file: `compile SRC OUTDIR`, with
   `WILD_FORMAT`, `WILD_INCLUDES`, `WILD_DEFINES`, `WILD_DIALECT` and
   `WILD_FLAGS` in the environment) and `compilers/ID/version`.
3. If it needs building, add it to `compilers/install.sh` and pin it in
   `compilers/pins.sh`.

## Running it locally

```
docker build -t cobol-in-the-wild docker
docker run --rm -v "$PWD":/w -w /w cobol-in-the-wild bash -c '
  compilers/install.sh ferrobol ourobol cobol2rust
  python3 harness/wild.py prepare cobolcraft     # needs Java and Mojang'"'"'s server.jar
  python3 harness/wild.py run cobolcraft gcobol-16
  python3 harness/wild.py report'
```

`results/PROJECT/COMPILER.json` has every file's result and the tail of
its log.

## License

The harness is MIT (see `LICENSE`). Each project keeps its own license;
CobolCraft is MIT, by Fabian Meyer.
