#!/usr/bin/env bash
# compilers/install.sh ID...  - fetch and build Daniel's compilers at their
# pinned commits into $WILD_TOOLS (default .tools/). GnuCOBOL 3.2 and
# gcobol 16.2 come from Ubuntu 26.10 packages (see docker/Dockerfile).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/pins.sh"
TOOLS=${WILD_TOOLS:-$here/../.tools}
mkdir -p "$TOOLS"
fetch() { # fetch NAME REV
  local d=$TOOLS/$1
  [ "$(git -C "$d" rev-parse HEAD 2>/dev/null)" = "$2" ] && return 0
  rm -rf -- "$d"
  git init -q "$d"
  git -C "$d" fetch -q --depth 1 "https://github.com/cobolverse/$1" "$2"
  git -C "$d" checkout -q FETCH_HEAD
}
for id in "$@"; do
  case $id in
    gnucobol-32|gcobol-16) ;;
    ferrobol)
      fetch ferrobol "$FERROBOL_REV"
      # its rust-toolchain.toml pins the Windows GNU target; build for the host
      (cd "$TOOLS/ferrobol" && RUSTUP_TOOLCHAIN=stable cargo build --release --quiet) ;;
    ourobol)
      fetch ourobol "$OUROBOL_REV"
      make -C "$TOOLS/ourobol" --quiet ;;
    cobol2rust)
      fetch cobol2rust "$COBOL2RUST_REV"
      "$TOOLS/cobol2rust/tools/get-cobfront.sh" ;;
    *) echo "unknown compiler: $id" >&2; exit 2 ;;
  esac
done
