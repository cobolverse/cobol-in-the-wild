# Sourced by every compile script. Turns the WILD_* environment into arrays:
#   INCS (one copybook dir each), DEFS (NAME=VALUE each), FLAGS (extra flags)
# and sets SRC, OUT and BASE (source file name without directory or suffix).
set -euo pipefail
SRC=$1
OUT=$2
BASE=$(basename "${SRC%.*}")
IFS=: read -r -a INCS <<< "${WILD_INCLUDES:-}"
read -r -a DEFS <<< "${WILD_DEFINES:-}"
read -r -a FLAGS <<< "${WILD_FLAGS:-}"
TOOLS=${WILD_TOOLS:-$(cd "$(dirname "$0")/../.." && pwd)/.tools}
