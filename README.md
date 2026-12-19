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

Its own build and tests with GnuCOBOL 3.2: **pass**.

| Compiler | Files that compile | First blocking error (files) |
|---|---|---|
| [GnuCOBOL 3.2](https://gnucobol.sourceforge.io/) | 182 / 182 (100%) | none |
| [gcobol 16](https://gcc.gnu.org/onlinedocs/gcc-16.1.0/gcobol/) | 134 / 182 (73%) | `no such function: STORED-CHAR-LENGTH` (31) |
| [ferrobol](https://github.com/iladin/ferrobol) | 0 / 182 (0%) | `expected an OCCURS count, found 'CHUNK-QUEUE-LENGTH'` (83) |
| [ourobol](https://github.com/iladin/ourobol) | 0 / 182 (0%) | `hexadecimal literals are not supported` (49) |
| [cobol2rust](https://github.com/iladin/cobol2rust) | 10 / 182 (5%) | `expected an OCCURS count, found 'CHUNK-QUEUE-LENGTH'` (83) |

<!-- results:end -->

### What stops each compiler

**CobolCraft** (GnuCOBOL, free format). GnuCOBOL 3.2 compiles every file,
and the project's own build (code generation from Mojang's `server.jar`,
the server binary, its unit tests) passes in CI's `prepare` job.

- **gcobol 16** reads it with `-dialect gnu -Wno-call-literal`, plus the
  `STORED-CHAR-LENGTH` function that gcobol ships for GnuCOBOL code (GCC's
  `gcobc` wrapper adds it; Ubuntu's `gcobc-16` snapshot looks for it in the
  wrong directory, so the adapter adds it by hand). What is left:
  bitwise `B-AND`/`B-OR`/`B-SHIFT-L`/`B-SHIFT-R` (still commented out in
  GCC trunk's scanner), hexadecimal numeric literals `H'05'`, `LOCATION` as
  a data name (reserved in gcobol), `PROCEDURE DIVISION CHAINING`, `MOVE`
  from an index, and an internal compiler error on
  `PERFORM item(subscript) TIMES ... END-PERFORM`, already rewritten in GCC
  trunk (Ubuntu's `gcobol-16` is a March 2026 snapshot).
- **ferrobol** and **cobol2rust** read through cobfront. Its first gap now
  is `OCCURS` with a level-78 constant as the count (`OCCURS
  CHUNK-QUEUE-LENGTH TIMES`). Then ferrobol's own: `FUNCTION TRIM` outside
  `COMPUTE`, `ANY LENGTH`, `FLOAT-LONG`, `PROGRAM-POINTER`, `BINARY-DOUBLE`;
  and cobol2rust's: `LINKAGE SECTION`, more than one program per file,
  `>>IF`, `USAGE POINTER`.
- **ourobol** gets each file after `cobc -E` (copybooks and `>>IF`
  expanded), reflowed to fixed format; CI checks the reflow by compiling
  every expanded file with GnuCOBOL. Then: hexadecimal literals `X'..'`,
  level 78, `LINKAGE SECTION`, `PROGRAM-POINTER`, `EXTERNAL`, `GLOBAL`.

**cobol-web-app** (GnuCOBOL, free format, one file). GnuCOBOL builds it
with the README's own command. gcobol 16 hits an internal compiler error
on a level-01 `REDEFINES ... OCCURS` table under `-dialect gnu`.

**AWS CardDemo, batch programs** (IBM Enterprise COBOL, fixed format). The
CICS transactions (`CO*`) are left out. Two programs refer to a field that
isn't in their record (`EXPORT-SEQUENCE-NUM`), so GnuCOBOL and gcobol both
reject them: the code, not the compilers. gcobol rejects `EXIT` as a
statement inside a paragraph, where IBM accepts it. ourobol stops at
`ASSIGN TO ddname`: mainframe code names files by DD name, not a literal.

**COBOL Programming Course labs** (IBM Enterprise COBOL, fixed format).
gcobol 16 compiles every lab. GnuCOBOL 3.2 rejects 14 of them, even with
`-std=ibm`: `PROGRAM-ID. CBL0001` has no period, which IBM's compiler
tolerates. cobfront stops on the same line, so ferrobol and cobol2rust
match GnuCOBOL there.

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
