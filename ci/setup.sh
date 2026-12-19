#!/usr/bin/env bash
# ci/setup.sh [COMPILER]  - inside an ubuntu:26.04 container: the packages
# from docker/apt-packages.txt, Rust when the compiler needs it, then the
# compiler itself at its pinned commit (compilers/install.sh).
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
apt-get update -qq
DEBIAN_FRONTEND=noninteractive xargs -a "$here/docker/apt-packages.txt" \
  apt-get install -y -qq --no-install-recommends >/dev/null
case ${1:-} in
  ferrobol|cobol2rust)
    curl -sSf https://sh.rustup.rs | sh -s -- -y -q --profile minimal
    echo "$HOME/.cargo/bin" >> "${GITHUB_PATH:-/dev/null}"
    export PATH=$HOME/.cargo/bin:$PATH ;;
esac
[ -n "${1:-}" ] && "$here/compilers/install.sh" "$1"
exit 0
