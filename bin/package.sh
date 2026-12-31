#!/usr/bin/env bash
# Build the release outside the checkout, including its Git base for update checks.
set -euo pipefail
out="$(realpath -m -- "${1:-borg-toolkit.tar.gz}")"
cd "$(dirname "$0")/.."
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/borg-toolkit"
files=(.gitattributes .gitignore .github/workflows/checks.yml LICENSE README.md env.example
       ./*.sh bin/*.sh lib/*.sh systemd/*.service systemd/*.timer systemd/*.socket
       web/VERSION web/*.py web/*.html web/*.js web/*.css web/*.svg
       docs/*.png docs/*.md maintenance/TODO.md tests/*.sh tests/*.py)
tar -cf - -- "${files[@]}" | tar -xf - -C "$stage/borg-toolkit"
git rev-parse --verify HEAD >"$stage/borg-toolkit/REVISION"
tar --sort=name --owner=0 --group=0 --mode='u=rwX,go=rX' -czf "$stage/package.tar.gz" -C "$stage" borg-toolkit
install -m 0644 "$stage/package.tar.gz" "$out"
cd "$(dirname "$out")"
sha256sum "$(basename "$out")" >"$out.sha256"
sha256sum --check "$out.sha256"
