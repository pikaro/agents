#!/bin/bash
# Claude Code status line, mirroring the user's Starship prompt
# (~/.config/starship.toml): directory, git branch/status, terraform,
# aws profile, then a closing character prompt.
#
# Starship format = "$all$character " with:
#   [directory]  truncate_to_repo = false, truncation_length = 255, use_logical_path = false
#   [terraform]  symbol = " "
#   [character]  format = "$symbol$symbol$symbol"

input=$(cat)
cwd=$(echo "$input" | jq -r '.workspace.current_dir // .cwd')

# ----- directory (full, untruncated path with ~ for $HOME) -----
dir_display="${cwd/#$HOME/\~}"

# ----- git branch + status (mirrors git_branch / git_status modules) -----
git_branch=""
git_status=""
if git -C "$cwd" --no-optional-locks rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git_branch=$(git -C "$cwd" --no-optional-locks branch --show-current 2>/dev/null)
    if [ -z "$git_branch" ]; then
        git_branch=$(git -C "$cwd" --no-optional-locks rev-parse --short HEAD 2>/dev/null)
    fi

    status_flags=""
    porcelain=$(git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null)
    if [ -n "$porcelain" ]; then
        echo "$porcelain" | grep -q '^??' && status_flags="${status_flags}?"
        echo "$porcelain" | grep -qE '^.M|^M ' && status_flags="${status_flags}!"
        echo "$porcelain" | grep -qE '^A|^ A' && status_flags="${status_flags}+"
        echo "$porcelain" | grep -qE '^ D|^D ' && status_flags="${status_flags}✘"
        echo "$porcelain" | grep -qE '^R' && status_flags="${status_flags}»"
    fi

    ahead_behind=$(git -C "$cwd" --no-optional-locks rev-list --left-right --count 'HEAD...@{upstream}' 2>/dev/null)
    if [ -n "$ahead_behind" ]; then
        ahead=$(echo "$ahead_behind" | awk '{print $1}')
        behind=$(echo "$ahead_behind" | awk '{print $2}')
        [ -n "$ahead" ] && [ "$ahead" -gt 0 ] 2>/dev/null && status_flags="${status_flags}⇡${ahead}"
        [ -n "$behind" ] && [ "$behind" -gt 0 ] 2>/dev/null && status_flags="${status_flags}⇣${behind}"
    fi

    [ -n "$status_flags" ] && git_status="[${status_flags}]"
fi

# ----- terraform (mirrors [terraform] symbol = " ") -----
terraform_info=""
if compgen -G "${cwd}/*.tf" >/dev/null 2>&1 || [ -d "${cwd}/.terraform" ]; then
    ws="${TF_WORKSPACE:-}"
    if [ -z "$ws" ] && [ -f "${cwd}/.terraform/environment" ]; then
        ws=$(cat "${cwd}/.terraform/environment" 2>/dev/null)
    fi
    if [ -n "$ws" ]; then
        terraform_info=" via 󱁢 ${ws}"
    else
        terraform_info=" "
    fi
fi

# ----- aws (mirrors [aws] module: AWS_PROFILE / AWS_VAULT) -----
aws_info=""
profile="${AWS_VAULT:-${AWS_PROFILE:-}}"
[ -n "$profile" ] && aws_info=" on ☁️ ${profile}"

# ----- helpers for the agent-stats section beyond the >>> -----
fmt_tokens() {
    local n=$1
    [ -z "$n" ] || [ "$n" = "null" ] && return
    awk -v n="$n" 'BEGIN { printf (n>=1000) ? "%.1fK" : "%d", (n>=1000 ? n/1000 : n) }'
}
fmt_pct() {
    local p=$1
    [ -z "$p" ] || [ "$p" = "null" ] && return
    awk -v p="$p" 'BEGIN { printf "%.0f", p }'
}
pct_color() {
    # green < 50%, yellow < 80%, red >= 80%
    local p=$1
    if [ -z "$p" ] || [ "$p" = "null" ]; then
        printf '37'
        return
    fi
    awk -v p="$p" 'BEGIN { if (p>=80) print "31"; else if (p>=50) print "33"; else print "32" }'
}

# ----- Claude Code agent stats (model, context, rate limits, etc.) -----
model_name=$(echo "$input" | jq -r '.model.display_name // empty')
ctx_used_pct=$(echo "$input" | jq -r '.context_window.used_percentage // empty')
ctx_used_tok=$(echo "$input" | jq -r '.context_window.total_input_tokens // empty')
ctx_size=$(echo "$input" | jq -r '.context_window.context_window_size // empty')
five_h=$(echo "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
seven_d=$(echo "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty')
effort=$(echo "$input" | jq -r '.effort.level // empty')
thinking=$(echo "$input" | jq -r '.thinking.enabled // empty')
style=$(echo "$input" | jq -r '.output_style.name // empty')
vim_mode=$(echo "$input" | jq -r '.vim.mode // empty')
agent_name=$(echo "$input" | jq -r '.agent.name // empty')

stats=""
[ -n "$model_name" ] && stats="${stats}$(printf ' \033[2;36m%s\033[0m' "$model_name")"

if [ -n "$ctx_used_pct" ]; then
    c=$(pct_color "$ctx_used_pct")
    stats="${stats}$(printf ' \033[2;%sm⛁ %s%%\033[0m\033[2m (%s/%s)\033[0m' \
        "$c" "$(fmt_pct "$ctx_used_pct")" "$(fmt_tokens "$ctx_used_tok")" "$(fmt_tokens "$ctx_size")")"
fi

if [ -n "$five_h" ]; then
    c=$(pct_color "$five_h")
    stats="${stats}$(printf ' \033[2;%sm5h:%s%%\033[0m' "$c" "$(fmt_pct "$five_h")")"
fi

if [ -n "$seven_d" ]; then
    c=$(pct_color "$seven_d")
    stats="${stats}$(printf ' \033[2;%sm7d:%s%%\033[0m' "$c" "$(fmt_pct "$seven_d")")"
fi

[ -n "$effort" ] && stats="${stats}$(printf ' \033[2;35meffort:%s\033[0m' "$effort")"
[ "$thinking" = "true" ] && stats="${stats}$(printf ' \033[2;35m🧠think\033[0m')"
[ -n "$style" ] && [ "$style" != "default" ] && stats="${stats}$(printf ' \033[2;35m%s\033[0m' "$style")"
[ -n "$vim_mode" ] && stats="${stats}$(printf ' \033[2;35m[%s]\033[0m' "$vim_mode")"
[ -n "$agent_name" ] && stats="${stats}$(printf ' \033[2;35m🤖%s\033[0m' "$agent_name")"

# ----- assemble output (dimmed colors) -----
out=$(printf '\033[2;34m%s\033[0m' "$dir_display")
[ -n "$git_branch" ] && out="${out}$(printf ' \033[2;35m %s\033[0m' "$git_branch")"
[ -n "$git_status" ] && out="${out}$(printf ' \033[2;31m%s\033[0m' "$git_status")"
[ -n "$terraform_info" ] && out="${out}$(printf ' \033[2;36m%s\033[0m' "$terraform_info")"
[ -n "$aws_info" ] && out="${out}$(printf ' \033[2;33m%s\033[0m' "$aws_info")"
out="${out}$(printf ' \033[2;32m❯❯❯\033[0m')"
out="${out}${stats}"

printf '%s' "$out"
