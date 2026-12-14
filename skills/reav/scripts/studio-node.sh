#!/bin/sh
# Only the runtime directory goes to stdout: the studio uses it across npx calls.
set -eu

version=v24.24.0
case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) build=darwin-arm64; sha=a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14 ;;
    Darwin-x86_64) build=darwin-x64; sha=584e8ea7a28ae61bd74d550c23883026b6febf7c0def35588a0ff62128875272 ;;
    Linux-aarch64) build=linux-arm64; sha=b6f6681e3560e4d61ffbcd6686e25640624276f4b6b28015647bbeee0fb9a5a8 ;;
    Linux-x86_64) build=linux-x64; sha=dde10a3a9dc4b3a942ecd0aef322dd9ed3ad869eebe7988cfba8101efd6ea937 ;;
    *) echo 'No temporary Node build for this platform.' >&2; exit 1 ;;
esac

# A relative directory would change meaning on the next call from another folder.
case "${TMPDIR:-/tmp}" in
    *:*|[!/]*) echo 'Use an absolute temporary directory without a colon.' >&2; exit 1 ;;
esac
root=$(mktemp -d "${TMPDIR:-/tmp}/reav-node.XXXXXXXX")
trap 'rm -rf -- "$root"' EXIT
trap 'exit 1' HUP INT TERM
(
    cd "$root"
    curl -qfsS --max-time 180 -o node.tar.gz "https://nodejs.org/dist/$version/node-$version-$build.tar.gz"
    if command -v sha256sum >/dev/null; then
        printf '%s  node.tar.gz\n' "$sha" | sha256sum -c -
    else
        printf '%s  node.tar.gz\n' "$sha" | shasum -a 256 -c -
    fi
    tar -xzf node.tar.gz --strip-components=1
    rm node.tar.gz
    ./bin/node --version
    PATH="$PWD/bin:$PATH" npm_config_cache="$PWD/npm-cache" ./bin/npx --version
) >&2
printf '%s\n' "$root"
trap - EXIT
