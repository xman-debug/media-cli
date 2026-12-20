#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
export LC_ALL=C
tools=(anim-pack loop-finder shot-delta)
version=$(./anim-pack --version)
version=${version#anim-pack }
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
files=(README.md CHANGELOG.md COOKBOOK.md OSS-SURVEY.md LICENSE Makefile install.sh package.sh
       test_tools.py check_readme.py eval_{loop,holdout,diversity,confidence}.py
       completions/build.py
       completions/deps/shtab/*.py completions/deps/shtab-*.dist-info/{METADATA,licenses/LICENCE})
for tool in "${tools[@]}"; do
    if [[ $(./"$tool" --version) != "$tool $version" ]]; then
        echo "version mismatch: $tool" >&2
        exit 1
    fi
    files+=("$tool" "man/$tool.1" "schemas/$tool.schema.json"
            "completions/_$tool" "completions/$tool.bash" "completions/$tool.fish")
done
base=media-cli-$version
mkdir -p dist
stage=$(mktemp -d dist/.build-XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/$base"
for file in "${files[@]}"; do
    [[ -f $file && ! -L $file ]] || { echo "invalid file: $file" >&2; exit 1; }
done
cp --parents -- "${files[@]}" "$stage/$base/"
if command -v gitleaks >/dev/null; then
    gitleaks dir --redact --no-banner "$stage/$base"
fi
(
    cd "$stage"
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --mode='u+rwX,go+rX,go-w' -cf - "$base" |
        gzip -n > "$base.tar.gz"
    sha256sum "$base.tar.gz" > "$base.tar.gz.sha256"
    sha256sum -c "$base.tar.gz.sha256"
)
mv -- "$stage/$base.tar.gz" "$stage/$base.tar.gz.sha256" dist/
