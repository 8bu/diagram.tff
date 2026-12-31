#!/usr/bin/env bash
# DEPRECATED: CI (.github/workflows/release-please.yml) opens the release pull request, and tags and
# releases when it is merged. Keep this only for when GitHub Actions does not run.
# It runs release-please here on what is pushed to main: `pr` opens or updates the release pull
# request, `tag` (after its merge) creates the tag and the GitHub Release. Without --yes it is a dry run.
set -euo pipefail

usage() {
    echo "usage: scripts/release.sh [--yes] pr|tag" >&2
    exit 2
}

yes= command=
for arg; do
    case $arg in
        --yes) yes=1 ;;
        pr) [[ -z $command ]] || usage; command=release-pr ;;
        tag) [[ -z $command ]] || usage; command=github-release ;;
        *) usage ;;
    esac
done
[[ -n $command ]] || usage
cd "$(dirname "$0")/.."

token=$(gh auth token) || { echo "release: not logged in to GitHub: run gh auth login" >&2; exit 1; }
args=("$command" --token="$token" --repo-url=8bu/diagram.tff --target-branch=main)
[[ -n $yes ]] || args+=(--dry-run)
npx --yes release-please@17.13.1 "${args[@]}"
[[ -n $yes ]] || echo "Nothing was done. Run it with --yes to do this."
