#!/usr/bin/env bash
set -euo pipefail

tag="${1:?expected a release tag}"
status=0
git ls-remote --exit-code --tags origin "refs/tags/${tag}" >/dev/null || status=$?
case "${status}" in
  0) echo "publish=false" ;;
  2) echo "publish=true" ;;
  *)
    echo "Could not check remote tag ${tag} (git exited ${status})" >&2
    exit "${status}"
    ;;
esac
