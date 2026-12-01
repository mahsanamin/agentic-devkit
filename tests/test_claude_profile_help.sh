#!/usr/bin/env bash
# Help must work with BSD sed on macOS as well as GNU sed on Linux, without
# reading or changing the user's profile settings.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
checks=0
fail() { echo "FAIL: $*" >&2; exit 1; }
mkdir -p "$tmp/home"

# The help text is the opening comment block, without its comment markers.
while IFS= read -r line; do
    [ -n "$line" ] || { printf '\n'; break; }
    case "$line" in
        '#!'*) continue ;;
        '# '*) printf '%s\n' "${line#\# }" ;;
        '#') printf '\n' ;;
        *) fail "unexpected content in the help header" ;;
    esac
done < "$root/scripts/a_c_claude_profile" > "$tmp/expected"

check_help() {
    local label="$1"
    shift
    HOME="$tmp/home" bash "$root/scripts/a_c_claude_profile" "$@" \
        > "$tmp/out" 2> "$tmp/err" || fail "$label: help failed"
    [ ! -s "$tmp/err" ] || fail "$label: help wrote to stderr"
    cmp -s "$tmp/expected" "$tmp/out" || fail "$label: incomplete or unexpected help output"
    checks=$((checks + 1))
}

check_help --help --help
check_help -h -h
check_help 'no arguments'
[ ! -e "$tmp/home/.claude-profiles" ] || fail "help created profile folders"
[ ! -e "$tmp/home/.local" ] || fail "help created launcher folders"

echo "PASS: $checks help forms"
