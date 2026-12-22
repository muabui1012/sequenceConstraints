#!/usr/bin/env bash
# Prepare only the Classic and HADDOCK sources. Run from any directory.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
url=https://bitbucket.org/ldmbouge/minicpp.git
tag=v1.1
commit=58e42e4c060b004f03150a66011e3aefd193255f
dst="$here/source"

die() { printf '%s\n' "$*" >&2; exit 1; }
usage='Usage: bash minicpp/prepare.sh [--archive /path/to/trusted-minicpp-v1.1.tar]'
case $# in
  0) ;;
  1) [[ $1 == --help ]] && { echo "$usage"; exit 0; }; die "$usage" ;;
  2) [[ $1 == --archive && -f $2 ]] || die "$usage" ;;
  *) die "$usage" ;;
esac

verify_models() {
    (cd "$dst" && sha256sum -c "$here/frontends.sha256")
}

# Never overwrite local edits or reuse a partial installation.
if [[ -e $dst || -L $dst ]]; then
    [[ -f $dst/.prepared && $(<"$dst/.prepared") == "$commit" ]] ||
        die "Unrecognized source tree. Inspect and move $dst aside before retrying."
    verify_models || die "Nurse model files changed. Preserving the existing source tree."
    echo "MiniCPP $tag is already prepared."
    exit 0
fi

if (( $# == 0 )); then
    # Keep Git metadata outside the release, including when it is a Git checkout.
    cache="${XDG_CACHE_HOME:-$HOME/.cache}/sequence-constraints/minicpp-$commit.git"
    if [[ ! -e $cache ]]; then
        mkdir -p -- "$(dirname -- "$cache")"
        git clone --bare --depth 1 --single-branch --branch "$tag" "$url" "$cache"
    fi
    actual=$(git --git-dir="$cache" rev-parse --verify "refs/tags/$tag^{commit}")
    [[ $actual == "$commit" ]] || die "Unexpected MiniCPP $tag commit: $actual"
    mkdir -- "$dst"
    git -c core.autocrlf=false --git-dir="$cache" archive "$commit" | tar -xf - -C "$dst"
else
    # Offline users supply a trusted, unprefixed git archive of the pinned commit.
    mkdir -- "$dst"
    tar -xf "$2" -C "$dst"
fi

cd "$dst"
[[ -f CMakeLists.txt && -f RuntimeMonitor.cpp ]] || die "Expected a MiniCPP source tree at the archive root."
# The original examples may be checked out with CRLF. Patch the LF form.
for file in examples/mdd/{amongNurse,sequenceNurse}.cpp; do
    [[ -f $file && ! -L $file ]] || die "Missing original example: $file"
    sed -i 's/\r$//' "$file"
done
sha256sum -c - <<'ORIGINAL'
fbae9dee9d24ad61284e5f3222a8840ebe9c0dcba2f2afd9612e6ce971a2d6f4  examples/mdd/amongNurse.cpp
0dfd9a3cb00a590a007690a27eb4db00c7f00cb8cfe73f7a2c32875c8e951865  examples/mdd/sequenceNurse.cpp
ORIGINAL
patch --batch --forward --fuzz=0 -p1 < "$here/nurse-models.patch"
for header in "$here"/include/*.hpp; do
    target="examples/mdd/${header##*/}"
    [[ ! -e $target && ! -L $target ]] || die "Unexpected upstream file: $target"
    sed 's/\r$//' "$header" > "$target"
done
verify_models
printf '%s\n' "$commit" > .prepared
echo "MiniCPP $tag prepared in $dst."
