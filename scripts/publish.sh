#!/usr/bin/env bash
# Build a released tag here and publish it: the fonts, dsl.js, viewer.js and licences on its GitHub Release,
# a `dist-TAG` git tag that jsDelivr serves, and the npm package. Without --yes it only says what
# it would do.
set -euo pipefail

usage() {
    echo "usage: scripts/publish.sh [--yes] [TAG]    TAG is vX.Y.Z, by default the latest GitHub Release" >&2
    exit 2
}
fail() {
    echo "publish: $*" >&2
    exit 1
}

yes= tag=
for arg; do
    case $arg in
        --yes) yes=1 ;;
        -*) usage ;;
        *) [[ -z $tag ]] || usage; tag=$arg ;;
    esac
done
cd "$(dirname "$0")/.."

[[ -n $tag ]] || tag=$(gh release view --json tagName --jq .tagName) || fail "no GitHub Release found"
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "'$tag' is not a vX.Y.Z tag"
git fetch --quiet --tags origin
commit=$(git rev-parse --verify --quiet "refs/tags/$tag^{commit}") || fail "there is no tag $tag"
dist=dist-$tag
# A published ref never moves: jsDelivr and the pages that use it have cached it.
published=$(git ls-remote --tags origin "refs/tags/$dist")
# npm never takes a version twice.
on_npm=$(npm view "diagram.tff@${tag#v}" version 2> /dev/null) || true

fonts=(erDiagram erDiagram-lr flowchart flowchart-bt flowchart-lr flowchart-rl sequenceDiagram
    stateDiagram stateDiagram-bt stateDiagram-lr stateDiagram-rl classDiagram)
assets=(src/dsl.js src/viewer.js LICENSE assets/OFL.txt)
for font in "${fonts[@]}"; do
    assets+=("build/$font.woff2" "build/$font-webkit.woff2" "build/$font.ttf")
done

echo "Release $tag (commit ${commit:0:12}):"
echo "  1. build and test the files of $tag in a temporary directory"
echo "  2. upload to the GitHub Release $tag: ${assets[*]##*/}"
if [[ -n $published ]]; then
    echo "  3. leave the CDN ref $dist as it is: it is published already"
else
    echo "  3. push the tag $dist, which holds dist/*.woff2, dist/dsl.js, dist/viewer.js and the licences"
fi
if [[ -n $on_npm ]]; then
    echo "  4. leave npm as it is: diagram.tff@${tag#v} is published already"
else
    echo "  4. publish diagram.tff@${tag#v} to npm"
fi
if [[ -z $yes ]]; then
    echo "Nothing was done. Run it with --yes to do this."
    exit
fi
gh release view "$tag" --json tagName > /dev/null || fail "there is no GitHub Release $tag"
[[ -n $on_npm ]] || npm whoami > /dev/null || fail "not logged in to npm: run npm login"
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/tree"
git archive "$commit" | tar -x -C "$work/tree"
(cd "$work/tree" && uv run -m fontc.build && uv run pytest -q)

(cd "$work/tree" && gh release upload "$tag" "${assets[@]}" --clobber --repo "$repo")

if [[ -z $published ]]; then
    # A commit on top of the release that holds only dist/, made in an index of its own:
    # no branch, and no built file in the working tree.
    export GIT_INDEX_FILE=$work/index
    files=(src/dsl.js src/viewer.js LICENSE assets/OFL.txt)
    for font in "${fonts[@]}"; do
        files+=("build/$font.woff2" "build/$font-webkit.woff2")
    done
    for file in "${files[@]}"; do
        blob=$(git hash-object -w "$work/tree/$file")
        git update-index --add --cacheinfo "100644,$blob,dist/${file##*/}"
    done
    made=$(git commit-tree "$(git write-tree)" -p "$commit" -m "chore: dist files of $tag")
    unset GIT_INDEX_FILE
    git push --quiet origin "$made:refs/tags/$dist"
    git tag --force "$dist" "$made"
fi
# Last: it cannot be undone. The fonts are built already, so prepack need not run.
[[ -n $on_npm ]] || (cd "$work/tree" && npm publish --ignore-scripts)
echo "Published $tag: https://cdn.jsdelivr.net/gh/8bu/diagram.tff@$dist/dist/"
