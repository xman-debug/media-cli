#!/usr/bin/env bash
set -euo pipefail
dry=false
if [[ ${1-} == --dry-run ]]; then
    dry=true
    shift
fi
if [[ $# != 1 || -z ${1-} || ${1-} == -* ]]; then
    echo '使い方 install.sh [--dry-run] 対象フォルダ' >&2
    exit 2
fi
dest=$1
src=$(cd -- "$(dirname -- "$0")" && pwd -P)
tools=(anim-pack shot-delta loop-finder)
for name in "${tools[@]}"; do
    target=$dest/$name
    if [[ ! -f $src/$name || -d $target || $src/$name -ef $target ]]; then
        echo "コピー先または元が不正です $target" >&2
        exit 2
    fi
done
if ! "$dry"; then mkdir -p -- "$dest"; fi
for name in "${tools[@]}"; do
    target=$dest/$name
    if "$dry"; then
        if [[ -e $target || -L $target ]]; then echo "番号付きバックアップ $target"; fi
        echo "コピー予定 $target"
    else
        install -v -T -m 755 --backup=numbered -- "$src/$name" "$target"
    fi
done
