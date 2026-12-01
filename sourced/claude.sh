# Route shell launches before Claude reads its subagent model configuration.
# `command claude` deliberately bypasses this wrapper; scripts call the helper.
# Remove an older alias before defining the function (especially in zsh).
unalias claude 2>/dev/null || true
function claude {
    "$MY_WORKFLOW_DIR/scripts/a_s_claude_model_route" "$@"
}
