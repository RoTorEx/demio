#!/bin/sh
set -eu
version=$(sed -n 's/^version = "\(.*\)"/\1/p' demio-cli/Cargo.toml)
tag="refs/tags/v$version"
[ -z "$(git status --porcelain)" ] || { echo 'Worktree must be clean' >&2; exit 1; }
[ "$(git branch --show-current)" = main ] || exit 1
test "$(git rev-parse --abbrev-ref --symbolic-full-name '@{upstream}')" = origin/main
[ "$(git rev-parse "$tag^{commit}")" = "$(git rev-parse HEAD)" ] || { echo 'Tag must point to HEAD' >&2; exit 1; }
[ "$(git cat-file -t "$tag")" = tag ] || { echo 'Annotated tag required' >&2; exit 1; }
git push --no-follow-tags origin refs/heads/main:refs/heads/main
git push --no-follow-tags origin "$tag:$tag"
