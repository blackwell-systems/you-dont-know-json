#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# tag::failure-count[]
jq -r 'select(.status >= 400) | .status' profile_events.jsonl |
    sort |
    uniq -c
# end::failure-count[]
