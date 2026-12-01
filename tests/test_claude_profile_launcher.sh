#!/usr/bin/env bash
# Generated launchers must keep the caller's profile, including the original
# login whose Keychain entry requires CLAUDE_CONFIG_DIR to stay unset.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
checks=0
fail() { echo "FAIL: $*" >&2; exit 1; }
unset CLAUDE_CONFIG_DIR A_CLAUDE_PROFILE_ORIGINAL
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL CLAUDE_CODE_OAUTH_TOKEN

# Execute the emitted lines with a different zellij server environment.
check_launcher() {
    local file="$1" expected="$2" label="$3" out
    # shellcheck disable=SC2016
    out="$(env CLAUDE_CONFIG_DIR=/server/other A_CLAUDE_PROFILE_ORIGINAL=1 ANTHROPIC_API_KEY=leaked \
        bash -c '. "$1"; printf "%s|%s|%s" "${CLAUDE_CONFIG_DIR-UNSET}" "${A_CLAUDE_PROFILE_ORIGINAL-UNSET}" "${ANTHROPIC_API_KEY:-}"' _ "$file")"
    [ "$out" = "$expected" ] || fail "$label: got '$out', expected '$expected'"
    checks=$((checks + 1))
}

for sh in bash zsh; do
    command -v "$sh" >/dev/null 2>&1 || { echo "SKIP: $sh is not installed"; continue; }

    # An explicit config wins over a stale original marker in either environment.
    env CLAUDE_CONFIG_DIR="$tmp/profiles/my profile" A_CLAUDE_PROFILE_ORIGINAL=1 \
        "$sh" -c ". '$root/scripts/a_s_task_common.sh'; a_task_emit_claude_profile" > "$tmp/named"
    check_launcher "$tmp/named" "$tmp/profiles/my profile|UNSET|" "$sh named profile"

    # A fresh caller follows the selected default, not the server's original marker.
    "$sh" -c ". '$root/scripts/a_s_task_common.sh'; a_task_emit_claude_profile" > "$tmp/default"
    check_launcher "$tmp/default" 'UNSET|UNSET|' "$sh default selection"

    env A_CLAUDE_PROFILE_ORIGINAL=1 \
        "$sh" -c ". '$root/scripts/a_s_task_common.sh'; a_task_emit_claude_profile" > "$tmp/original"
    check_launcher "$tmp/original" 'UNSET|1|' "$sh original profile"

    # A parent's API key is never written into the launcher file.
    env ANTHROPIC_API_KEY=parent-secret "$sh" -c ". '$root/scripts/a_s_task_common.sh'; a_task_emit_claude_profile" > "$tmp/auth"
    grep -q parent-secret "$tmp/auth" && fail "$sh: API key written into the launcher"
    grep -q 'unset ANTHROPIC_API_KEY' "$tmp/auth" && fail "$sh: parent's API key would be cleared"
    checks=$((checks + 1))
done

# Exercise the standalone zellij emitter through its real launcher-generation path.
mkdir "$tmp/bin"
cat > "$tmp/bin/zellij" <<'SH'
#!/bin/bash
case "$*" in
    'list-sessions -n') printf 'fixture\n' ;;
    '--session fixture action query-tab-names')
        [ ! -f "$ZELLIJ_FIXTURE/tab" ] || printf 'profile-test\n' ;;
    '--session fixture action new-tab --layout '*)
        launcher="$(grep 'pane command=' "$6" | cut -d '"' -f 2)"
        cp "$launcher" "$ZELLIJ_FIXTURE/launcher"
        touch "$ZELLIJ_FIXTURE/tab" ;;
    *) exit 1 ;;
esac
SH
chmod +x "$tmp/bin/zellij"
for profile in named default original; do
    rm -f "$tmp/tab"
    case "$profile" in
        named) selection=(CLAUDE_CONFIG_DIR="$tmp/profiles/my profile" A_CLAUDE_PROFILE_ORIGINAL=1)
               expected="$tmp/profiles/my profile|UNSET|" ;;
        original) selection=(A_CLAUDE_PROFILE_ORIGINAL=1); expected='UNSET|1|' ;;
        default) selection=(-u CLAUDE_CONFIG_DIR -u A_CLAUDE_PROFILE_ORIGINAL); expected='UNSET|UNSET|' ;;
    esac
    env "${selection[@]}" PATH="$tmp/bin:$PATH" ZELLIJ_FIXTURE="$tmp" TMPDIR="$tmp" \
        bash "$root/scripts/a_c_zellij_tab" fixture profile-test --cwd "$tmp" \
        --cmd ':' --close-on-exit --no-focus
    check_launcher "$tmp/launcher" "$expected" "zellij $profile profile"
done

# PR launchers use the shared emitter rather than maintaining another copy.
grep -q 'a_task_emit_claude_profile' "$root/scripts/a_c_review_pr" || fail 'PR launcher does not set the profile'
checks=$((checks + 1))

echo "PASS: $checks checks"
