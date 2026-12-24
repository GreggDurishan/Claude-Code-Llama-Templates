#!/usr/bin/env bash
input=$(cat)

# Extract values
# Extract values
live_model=$(curl -s --max-time 0.2 http://localhost:9931/v1/models | jq -r '.data[0].id // empty' 2>/dev/null)
model_id="${live_model:-$(echo "$input" | jq -r '.model.id // ""')}"
model_display_name="${live_model:-$(echo "$input" | jq -r '.model.display_name // ""')}"
used_tokens=$(echo "$input" | jq -r '.context_window.total_input_tokens // 0')
# Effective window: prefer the model's autoCompactWindow from settings.json (the
# limit actually in use) over the harness-reported raw model window size.
ctx_limit=$(jq -r --arg m "$model_id" '.modelSettings[$m].autoCompactWindow // empty' "$USERPROFILE/.claude/settings.json" 2>/dev/null)
if [ -n "$ctx_limit" ]; then
  context_size="$ctx_limit"
  context_pct=$(( used_tokens * 100 / context_size ))
else
  context_size=$(echo "$input" | jq -r '.context_window.context_window_size // 131072')
  context_pct=$(echo "$input" | jq -r '.context_window.used_percentage // 0' | cut -d. -f1)
fi
tokens_in=$(echo "$input" | jq -r '.context_window.total_input_tokens // 0')
tokens_out=$(echo "$input" | jq -r '.context_window.total_output_tokens // 0')
duration_ms=$(echo "$input" | jq -r '.cost.total_duration_ms // 0')
lines_added=$(echo "$input" | jq -r '.cost.total_lines_added // 0')
lines_removed=$(echo "$input" | jq -r '.cost.total_lines_removed // 0')
cache_pct=$(echo "$input" | jq -r '.context_window.current_usage | (.cache_read_input_tokens // 0) as $r | ((.cache_read_input_tokens // 0) + (.cache_creation_input_tokens // 0) + (.input_tokens // 0)) as $t | if $t > 0 then ($r * 100 / $t | floor) else 0 end')
git_branch=$(git branch --show-current 2>/dev/null)

number() {
  local n=$1
  if [ "$n" -ge 1000000 ]; then
    printf "%d.%dM" $((n/1000000)) $(((n%1000000)*10/100000))
  elif [ "$n" -ge 1000 ]; then
    printf "%d.%dk" $((n/1000)) $(((n%1000)*10/1000))
  else
    printf "%d" "$n"
  fi
}

# CWD
cwd_display=$(echo "$input" | jq -r '.cwd // ""' | tr '\\' '/')
# Normalize both HOME and cwd to a common comparable form.
# Windows-style (C:/Users/... or C:\Users\...) -> /c/Users/... (MSYS)
normalize() {
  local p="$1"
  p=$(printf '%s' "$p" | tr '\\' '/')
  case "$p" in
    [A-Za-z]:/*) printf '/%s/%s' "$(echo "${p:0:1}" | tr 'A-Z' 'a-z')" "${p:3}";;
    *) printf '%s' "$p";;
  esac
}
home_norm=$(normalize "$HOME")
cwd_display=$(normalize "$cwd_display")
cwd_display=$(printf '%s' "$cwd_display" | sed "s|^$home_norm|~|")
[ "${#cwd_display}" -gt 40 ] && cwd_display="…${cwd_display: -39}"

# Colors
R='\033[0m'
C1='\033[38;2;51;51;51m'
C2='\033[38;2;80;80;80m'
C3='\033[38;2;208;208;208m'
C4='\033[38;2;20;154;23m'
C5='\033[38;2;140;194;74m'
C6='\033[38;2;61;190;181m'
C7='\033[38;2;180;180;180m'
C8='\033[38;2;147;154;225m'
C9='\033[38;2;123;146;70m'
C10='\033[38;2;211;160;77m'
C11='\033[38;2;165;60;35m'
C12='\033[38;2;220;60;60m'
C13='\033[38;2;220;200;60m'
C14='\033[38;2;55;55;55m'
C15='\033[38;2;146;152;226m'
C16='\033[38;2;136;136;180m'

ctx_label="$(( context_size / 1024 ))k"

fmt_dur() {
  local ms=$1; local s=$(( ms/1000 )); local m=$(( s/60 )); local h=$(( m/60 ))
  m=$(( m%60 )); s=$(( s%60 ))
  printf "%d:%02d:%02d" $h $m $s
}

bar_ctx() {
  local pct=${1:-0}
  local w=30
  local f=$(( (pct * w + 50) / 100 ))
  [ $f -gt $w ] && f=$w; [ $f -lt 0 ] && f=0
  local e=$(( w - f ))
  local c="${C9}"
  [ "$pct" -ge 50 ] && c="${C10}"
  [ "$pct" -ge 80 ] && c="${C11}"
  local s=""
  for ((i=0; i<f; i++)); do s+="●"; done
  printf "${c}%s${C1}" "$s"
  s=""
  for ((i=0; i<e; i++)); do s+="○"; done
  printf "%s${R}" "$s"
}

bar_cache() {
  local pct=${1:-0}
  local w=10
  local f=$(( (pct * w + 50) / 100 ))
  [ $f -gt $w ] && f=$w; [ $f -lt 0 ] && f=0
  local e=$(( w - f ))
  local c="${C12}"
  [ "$pct" -ge 50 ] && c="${C13}"
  [ "$pct" -ge 80 ] && c="${C5}"
  local s=""
  for ((i=0; i<f; i++)); do s+="⣿"; done
  printf "${c}%s${C14}" "$s"
  s=""
  for ((i=0; i<e; i++)); do s+="⣀"; done
  printf "%s${R}" "$s"
}

llama_speed() {
  local raw=$(curl -s --max-time 0.2 "${ANTHROPIC_BASE_URL:-http://localhost:9931}/metrics" 2>/dev/null)
  [ -z "$raw" ] && printf "${C2}pp — tg —${R}" && return
  read -r pt ps gt gs < <(printf '%s\n' "$raw" | awk '
    /^llamacpp:prompt_tokens_total / {pt=$2}
    /^llamacpp:prompt_seconds_total / {ps=$2}
    /^llamacpp:tokens_predicted_total / {gt=$2}
    /^llamacpp:tokens_predicted_seconds_total / {gs=$2}
    END {printf "%.0f %.6f %.0f %.6f", pt, ps, gt, gs}')
  local state="/tmp/llama_statusline_metrics"
  local ppt=0 pps=0 pgt=0 pgs=0
  [ -f "$state" ] && read -r ppt pps pgt pgs < "$state"
  printf "%s %s %s %s\n" "$pt" "$ps" "$gt" "$gs" > "$state"
  if [ "$pt" -lt "$ppt" ] || [ "$gt" -lt "$pgt" ]; then ppt=0; pps=0; pgt=0; pgs=0; fi
  awk -v pt="$pt" -v ps="$ps" -v gt="$gt" -v gs="$gs" \
      -v ppt="$ppt" -v pps="$pps" -v pgt="$pgt" -v pgs="$pgs" \
      -v c1="$C1" -v c2="$C2" -v c5="$C5" -v c6="$C6" -v c7="$C7" -v c8="$C8" -v c10="$C10" -v c12="$C12" -v r="$R" '
    BEGIN {
      avg_pp = (ps > 0.0001) ? pt / ps : 0;
      avg_tg = (gs > 0.0001) ? gt / gs : 0;
      dpt = pt - ppt; dps = ps - pps;
      dgt = gt - pgt; dgs = gs - pgs;
      cur_pp = (dps > 0.0001) ? dpt / dps : avg_pp;
      cur_tg = (dgs > 0.0001) ? dgt / dgs : avg_tg;
      tgc = (cur_tg >= 45) ? c5 : ((cur_tg >= 20) ? c10 : c12);
      printf "%spp %s%.0f%s-%s%.0f%savg%s ● %stg %s%.1f%s-%s%.1f%savg%s",
        c2, c6, cur_pp, c2, c7, avg_pp, c2, c1, r c2, tgc, cur_tg, c2, c8, avg_tg, c2, r;
    }'
}

# Build output
out=""
out+="${C2}★ ${R}${C4}${model_display_name}${R}${C2} ★${R}"
out+="${C1} ● ${R}"
out+="${C8}↑$(number "${tokens_out}")${R}${C6} ↓$(number "${tokens_in}")${R}"
out+="${C1} ● ${R}"
out+="${C3}${R}$(bar_ctx "${context_pct}")${C2} ${ctx_label} ${R}"
out+="${C1} ● ${R}"
out+="$(llama_speed)"
out+="${C1} ● ${R}"
out+="${C15}$(fmt_dur "${duration_ms}")${R}"
out+="${C1} ● ${R}"
out+="${C5}+$(number "${lines_added}")${R}${C2} ${R}${C12}-$(number "${lines_removed}")${R}"
out+="${C1} ● ${R}"
out+="${C3}${cwd_display}${R}"
out+="${C1} ● ${R}"
out+="${C3}⎇ ${git_branch}${R}"

printf "%b" "$out"
