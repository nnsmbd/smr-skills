#!/usr/bin/env bash
set -euo pipefail

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
runtime_dir="$HOME/.local/share/smr-video-skills"
mkdir -p "$runtime_dir"
temporary_dir="$(mktemp -d "$runtime_dir/.install.XXXXXXXX")"
trap 'rm -rf -- "$temporary_dir"' EXIT

while IFS=$'\t' read -r name url revision; do
    destination="$runtime_dir/$name"
    if [[ -e "$destination" || -L "$destination" ]]; then
        if [[ "$(git -C "$destination" rev-parse --verify HEAD 2>/dev/null)" == "$revision" ]]; then
            printf '%s already at %s\n' "$name" "$revision"
            continue
        fi
        printf 'Existing runtime differs from the pin: %s\n' "$destination" >&2
        exit 1
    fi
    checkout="$temporary_dir/$name"
    git init -q "$checkout"
    if [[ "$name" == "hyper" ]]; then
        git -C "$checkout" remote add origin "$url"
        git -C "$checkout" sparse-checkout set --cone skills
        git -C "$checkout" fetch -q --depth=1 --filter=blob:none origin "$revision"
    else
        git -C "$checkout" fetch -q --depth=1 "$url" "$revision"
    fi
    git -C "$checkout" checkout -q --detach FETCH_HEAD
    test "$(git -C "$checkout" rev-parse HEAD)" = "$revision"
    mv -n "$checkout" "$destination"
    test ! -e "$checkout"
    printf '%s installed at %s\n' "$name" "$revision"
done < "$source_dir/sources.tsv"
