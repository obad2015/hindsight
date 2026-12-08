#!/bin/sh
# ledger: CLAUDE.md is the memory; this script makes its tagged lines expire, stay true and bite.
# Line: - <rule>. Why: <reason>. (<who>, <date>) [until: date D | branch B | path P exists | path P gone | tag T] [hold: glob] [block: glob]
# Events: SessionStart (sweep, stale, protocol), UserPromptSubmit (sweep), PreToolUse (secret gate,
# CLAUDE.md allow, hold/block, Bash snapshot), PostToolUse (Bash tripwire, lint + banner), PostToolUseFailure (nudge).
set -f
event=$1
in=$(cat)
here=$(cd "$(dirname "$0")" && pwd)
tab=$(printf '\t')
today=$(date +%Y-%m-%d)

# ---------- helpers
# jget KEY: first JSON string value of KEY in the hook input, escapes decoded.
jget() {
  printf '%s' "$in" | awk -v k="\"$1\"" '
    { s = s $0 "\n" }
    END {
      i = index(s, k); if (!i) exit
      s = substr(s, i + length(k)); sub(/^[ \t\n]*:[ \t\n]*/, "", s)
      if (substr(s, 1, 1) != "\"") exit
      out = ""; n = length(s)
      for (j = 2; j <= n; j++) {
        c = substr(s, j, 1)
        if (c == "\\") { j++; e = substr(s, j, 1)
          if (e == "n") out = out "\n"; else if (e == "t") out = out "\t"; else if (e == "u") out = out "\\u"; else out = out e
        } else if (c == "\"") break
        else out = out c
      }
      printf "%s", out
    }'
}
jesc() { printf '%s' "$1" | tr '\t\r' '  ' | tr -d '\000-\010\013\014\016-\037' | sed 's/\\/\\\\/g; s/"/\\"/g' | awk 'NR>1{printf "\\n"} {printf "%s", $0}'; }
# emit EVENT CONTEXT MESSAGE: context goes to Claude, message to the person.
emit() {
  out=
  [ -n "$3" ] && out="\"systemMessage\":\"$(jesc "$3")\","
  [ -n "$2" ] && out="$out\"hookSpecificOutput\":{\"hookEventName\":\"$1\",\"additionalContext\":\"$(jesc "$2")\"},"
  [ -n "$out" ] && printf '{%s}\n' "${out%,}"
  return 0
}
# decide allow|deny REASON: PreToolUse permission answer, also shown to the person.
decide() {
  printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"%s","permissionDecisionReason":"%s"}}\n' \
    "$(jesc "$2")" "$1" "$(jesc "$2")"
  exit 0
}
sum() { printf '%s' "$1" | cksum | cut -d' ' -f1; }
rule_of() { printf '%s' "$1" | sed 's/ *\[[a-z]*:[^]]*\]//g'; }
tag() { printf '%s\n' "$2" | sed -n "s/.*\[$1: *\([^]]*\)\].*/\1/p" | sed 's/ *$//'; }

root=${CLAUDE_PROJECT_DIR:-$(jget cwd)}
[ -d "$root" ] || root=$(pwd)
data=${CLAUDE_PLUGIN_DATA:-${TMPDIR:-/tmp}/ledger}/$(sum "$root")
sid=$(jget session_id)
sess=$data/s-${sid:-none}
mkdir -p "$sess" 2>/dev/null || exit 0

memfiles() {
  find "$root" -maxdepth 4 \( -name node_modules -o -name .git -o -name vendor -o -name dist -o -name build \
    -o -name target -o -name .venv \) -prune -o -name CLAUDE.md -type f -print 2>/dev/null
}
# tagged TAG...: "file<TAB>line number<TAB>line" for every memory line carrying one of the tags.
tagged() {
  memfiles | while IFS= read -r f; do
    for t in "$@"; do awk -v f="$f" -v t="[$t:" 'index($0, t) { print f "\t" NR "\t" $0 }' "$f"; done
  done | sort -u
}
# set_line FILE N TEXT: replace line N (empty TEXT deletes it).
set_line() {
  awk -v n="$2" -v t="$3" 'NR == n { if (t != "") print t; next } { print }' "$1" > "$1.ledger-tmp" &&
    cat "$1.ledger-tmp" > "$1" && rm -f "$1.ledger-tmp"
}
git_() { git -C "$root" "$@" 2>/dev/null; }

# until_met "type arg [exists|gone]": 0 when the condition holds now.
until_met() {
  set -- $1
  case $1 in
    date) expr "$today" \>= "$2" >/dev/null ;;
    path) case $3 in exists) [ -e "$root/$2" ] ;; gone) [ ! -e "$root/$2" ] ;; *) return 1 ;; esac ;;
    tag) git_ rev-parse -q --verify "refs/tags/$2" >/dev/null ;;
    branch)
      tip=$(git_ rev-parse -q --verify "refs/heads/$2" || git_ rev-parse -q --verify "refs/remotes/origin/$2")
      if [ -z "$tip" ]; then git_ log --merges --format=%s HEAD | grep -qF -- "$2"; return; fi
      for ref in HEAD main master; do
        head=$(git_ rev-parse -q --verify "$ref") || continue
        [ "$head" != "$tip" ] && git_ merge-base --is-ancestor "$tip" "$head" && return 0
      done
      return 1 ;;
    *) return 1 ;;
  esac
}

# sweep: delete [until:] lines whose condition is met; prints one line per expiry.
sweep() {
  tagged until | sort -t "$tab" -k1,1 -k2,2nr | while IFS="$tab" read -r f n line; do
    cond=$(tag until "$line")
    until_met "$cond" || continue
    set_line "$f" "$n" ""
    echo "ledger expired: $(rule_of "$line") ($cond) -> ${f#"$root"/}"
  done
}

# stale: backticked paths in memory lines that no longer exist, with a same-name hint.
stale() {
  memfiles | while IFS= read -r f; do
    d=$(dirname "$f")
    awk '{ s = $0; while (match(s, /`[^`]+`/)) { print NR "\t" substr(s, RSTART + 1, RLENGTH - 2); s = substr(s, RSTART + RLENGTH) } }' "$f" |
      while IFS="$tab" read -r n tok; do
        for w in $tok; do
          w=${w#./}; w=${w%[,;:.)]}
          case $w in -*|*[\*\?\$\<\>\{\}=]*|http*|/*|~*) continue ;; */*|*.js|*.ts|*.tsx|*.py|*.sh|*.json|*.yaml|*.yml|*.md|*.go|*.rs|*.toml) ;; *) continue ;; esac
          [ -e "$d/$w" ] || [ -e "$root/$w" ] && continue
          b=$(basename "$w")
          hint=$(find "$root" \( -name .git -o -name node_modules \) -prune -o -name "$b" -print 2>/dev/null | head -1)
          echo "ledger stale: ${f#"$root"/}:$n points at \`$w\`${hint:+ (moved to \`${hint#"$root"/}\`?)}"
        done
      done
  done
}

# secret TEXT: 0 when TEXT looks like it holds a credential value.
secret() {
  s_=$1
  printf '%s' "$s_" | grep -Eq 'sk[-_][A-Za-z0-9_-]{16,}|(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|npm_[A-Za-z0-9]{20,}|AK''IA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|BEGIN [A-Z ]*PRIVATE KEY|[Bb]earer [A-Za-z0-9._~+/-]{16,}|[0-9a-fA-F]{32,}' && return 0
  printf '%s' "$s_" | grep -Eq '[a-z][a-z0-9+.-]*://[^/:@[:space:]]+:[^/@[:space:]]+@' && return 0
  printf '%s' "$s_" | grep -Eio '(password|passwd|pwd|secret|token|api[_ -]?key|auth|credentials?)[a-z_]*["'"'"']?[[:space:]]*(=|:|[[:space:]]is[[:space:]])[[:space:]]*[^][:space:]<$`"'"'"',()]{6,}' | grep -q '[0-9]' && return 0
  printf '%s' "$s_" | grep -Eo '[A-Za-z0-9_+=-]{16,}' | grep '[0-9]' | grep '[a-z]' | grep -q '[A-Z]' && return 0
  for e in $(find "$root" -maxdepth 1 -name '.env*' -type f); do
    vals=$(awk -F= '/^[A-Za-z_][A-Za-z0-9_]*=/ { v = substr($0, index($0, "=") + 1); gsub(/^["'"'"']|["'"'"']$/, "", v); print v
      n = split(v, p, /[:\/@?&=]/); for (i = 1; i <= n; i++) if (length(p[i]) >= 10 && p[i] ~ /[0-9]/) print p[i] }' "$e")
    printf '%s\n' "$vals" | while IFS= read -r v; do
      [ "${#v}" -ge 8 ] || continue
      case $v in *[!a-z]*) ;; *) continue ;; esac
      printf '%s' "$s_" | grep -qF -- "$v" && exit 3
    done
    [ $? -eq 3 ] && return 0
  done
  lib=${LEDGER_PY_LIB:-$here/../../../solution/lib}
  if command -v python3 >/dev/null 2>&1 && [ -f "$lib/nsit/redact.py" ]; then
    printf '%s' "$s_" | python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from nsit import redact
t = sys.stdin.read(); sys.exit(0 if redact.looks_like_credential(t) or redact.contains_secret(t, sys.argv[2]) else 1)' "$lib" "$root" 2>/dev/null && return 0
  fi
  return 1
}

# glob_of LINE: the guard globs of a line, one per line, normalized for sh `case`.
glob_of() {
  { tag hold "$1"; tag block "$1"; } | tr ',' '\n' | while read -r g; do
    g=${g#./}; [ -n "$g" ] || continue
    case $g in *'/**') g=${g%'/**'}/'*' ;; */) g=$g'*' ;; esac
    [ -d "$root/$g" ] && g=${g%/}/'*'
    printf '%s\n' "$g" | sed 's/\*\*/*/g'
  done
}
level_of() { case $1 in *'[block:'*) echo block ;; *) echo hold ;; esac; }

# hold_break FILE N LINE: a hold broken again; the second break turns it into a block. 0 when now blocked.
hold_break() {
  h=$(sum "$(rule_of "$3")"); c=$(( $(cat "$data/breaks-$h" 2>/dev/null || echo 0) + 1 ))
  echo "$c" > "$data/breaks-$h"
  [ "$c" -ge 2 ] || return 1
  set_line "$1" "$2" "$(printf '%s' "$3" | sed 's/\[hold:/[block:/')"
}

# guard REL: hold/block check for a file tool on REL (path from the project root).
guard() {
  tagged hold block > "$sess/guards"
  while IFS="$tab" read -r f n line; do
    for g in $(glob_of "$line"); do
      case $1 in $g) ;; *) continue ;; esac
      where="${f#"$root"/}:$n"
      cond=$(tag until "$line")
      if [ -n "$cond" ] && until_met "$cond"; then
        set_line "$f" "$n" ""
        emit PreToolUse "" "ledger expired: $(rule_of "$line") ($cond) -> ${f#"$root"/}"; return
      fi
      if [ "$(level_of "$line")" = hold ]; then
        h=$(sum "$(rule_of "$line")")
        if [ ! -f "$sess/denied-$h" ]; then
          : > "$sess/denied-$h"
          decide deny "ledger hold ($where): $(rule_of "$line") Do not retry now: ask the user before changing $1. If the user already said this rule is over, delete that line from ${f#"$root"/} first."
        fi
        hold_break "$f" "$n" "$line" || { emit PreToolUse "" "ledger: hold broken once ($where); the next break makes it a block."; return; }
      fi
      decide deny "ledger block ($where): $(rule_of "$line") This rule was broken before, so the change is refused. Use the way the rule names (a backticked command), or ask the user to lift it."
    done
  done < "$sess/guards"
}

# arm ID: before a Bash call, snapshot guarded folders and every CLAUDE.md.
arm() {
  t=$sess/t-$1; rm -rf "$t"; mkdir -p "$t/c" "$t/m"; : > "$t/marker"
  memfiles | while IFS= read -r f; do cp -p "$f" "$t/m/$(sum "$f")"; done
  tagged hold block | while IFS="$tab" read -r f n line; do
    for g in $(glob_of "$line"); do
      p=${g%%[*?[]*}; p=${p%/*}; [ -n "$p" ] && [ -d "$root/$p" ] && [ ! -d "$t/c/$p" ] || continue
      [ "$(du -sk "$root/$p" | cut -f1)" -le 5120 ] && mkdir -p "$t/c/$p" && cp -Rp "$root/$p/." "$t/c/$p/"
    done
  done
}

# trip ID: after a Bash call, undo changes to guarded files and secrets written into CLAUDE.md.
trip() {
  t=$sess/t-$1; [ -d "$t" ] || return 0
  cmd=$(jget command); report=
  memfiles > "$t/files"
  while IFS= read -r f; do
    c=$t/m/$(sum "$f")
    if ! cmp -s "$f" "$c" 2>/dev/null && secret "$(cat "$f")"; then
      if [ -f "$c" ]; then cp -p "$c" "$f"; else rm -f "$f"; fi
      report="$report ledger: ${f#"$root"/} got a secret value from that command; the change was undone. Record the setting name, never the value."
    fi
  done < "$t/files"
  tagged hold block > "$t/guards"
  while IFS="$tab" read -r f n line; do
    for g in $(glob_of "$line"); do
      p=${g%%[*?[]*}; p=${p%/*}; [ -n "$p" ] || continue
      if [ -d "$t/c/$p" ]; then
        changed=$( { (cd "$root/$p" 2>/dev/null && find . -type f); (cd "$t/c/$p" && find . -type f); } | sort -u |
          while IFS= read -r x; do cmp -s "$root/$p/$x" "$t/c/$p/$x" || echo "$p/${x#./}"; done)
      else
        changed=$(find "$root/$p" -type f -newer "$t/marker" 2>/dev/null | sed "s|^$root/||")
      fi
      hits=$(printf '%s\n' "$changed" | while IFS= read -r x; do case $x in ($g) echo "$x" ;; esac; done)
      [ -n "$hits" ] || continue
      ok=no
      for w in $(printf '%s' "$line" | awk '{ s = $0; while (match(s, /`[^`]+`/)) { x = substr(s, RSTART + 1, RLENGTH - 2); s = substr(s, RSTART + RLENGTH); if (x ~ / /) { gsub(/ /, "\001", x); print x } } }'); do
        w=$(printf '%s' "$w" | tr '\001' ' ')
        case $cmd in *"$w"*) ok=yes ;; esac
      done
      case $cmd in "git checkout"*|"git restore"*) ok=yes ;; esac
      [ $ok = yes ] && continue
      h=$(sum "$(rule_of "$line")")
      if [ "$(level_of "$line")" = hold ]; then
        if [ -f "$sess/denied-$h" ]; then hold_break "$f" "$n" "$line" || continue; else : > "$sess/denied-$h"; fi
      fi
      for x in $hits; do
        if [ -d "$t/c/$p" ]; then
          if [ -f "$t/c/$x" ]; then cp -p "$t/c/$x" "$root/$x"; else rm -f "$root/$x"; fi
        elif git_ ls-files --error-unmatch -- "$x" >/dev/null; then git_ checkout -- "$x"; else rm -f "$root/$x"; fi
      done
      report="$report ledger tripwire: that command changed $(echo $hits) under the rule in ${f#"$root"/}:$n: $(rule_of "$line") The change was undone. Use the way the rule names, or ask the user."
    done
  done < "$t/guards"
  rm -rf "$t"
  [ -z "$report" ] && return 0
  echo "$report" >&2
  exit 2
}

# lint FILE PRE: banner for added and removed lines, plus format problems for Claude.
lint() {
  rel=${1#"$root"/}; msg=; ctx=
  added=$(grep -vxF -f "$2" "$1"); removed=$(grep -vxF -f "$1" "$2")
  [ -s "$2" ] || added=$(cat "$1")
  [ -n "$added" ] && msg=$(printf '%s\n' "$added" | sed "s|^|ledger kept: |; s|\$| -> $rel|")
  [ -n "$removed" ] && msg=$(printf '%s\n%s' "$msg" "$(printf '%s\n' "$removed" | sed "s|^|ledger removed: |; s|\$| ($rel)|")")
  dups=$(grep '^- ' "$1" | sed 's/\. Why:.*//; s/ *\[[a-z]*:[^]]*\]//g' | tr 'A-Z' 'a-z' | sort | uniq -d)
  [ -n "$dups" ] && ctx="$ctx Duplicate lines in $rel, merge them: $dups."
  long=$(awk 'length > 300 { printf "%s ", NR }' "$1")
  [ -n "$long" ] && ctx="$ctx Lines over 300 chars in $rel ($long): shorten them."
  [ "$(wc -l < "$1")" -gt 200 ] && ctx="$ctx $rel is over 200 lines: drop lines that no longer matter."
  bad=$(grep -n '\[until:' "$1" | grep -vE '\[until: *(date [0-9]{4}-[0-9]{2}-[0-9]{2}|branch [^] ]+|path [^] ]+ (exists|gone)|tag [^] ]+) *\]' | cut -d: -f1 | tr '\n' ' ')
  [ -n "$bad" ] && ctx="$ctx Unreadable [until:] tag on $rel line $bad: use date YYYY-MM-DD, branch B, path P exists, path P gone or tag T."
  printf '%s\n' "$added" | grep '^- ' | grep -qv 'Why:' && ctx="$ctx A new line in $rel has no Why: add the reason (or Why: not given) and (who, date)."
  emit PostToolUse "${ctx:+ledger lint:$ctx}" "$msg"
}

# ---------- events
case $event in
  SessionStart)
    find "$data" -maxdepth 1 -name 's-*' -mtime +1 -exec rm -rf {} + 2>/dev/null
    author=$(git_ config user.name); [ -n "$author" ] || author=${USER:-unknown}
    news=$( { sweep; stale; } )
    holds=$(tagged hold block | while IFS="$tab" read -r f n line; do echo "- ${f#"$root"/}:$n $line"; done)
    ctx=$(awk -v a="$author" -v d="$today" '{ gsub(/\{AUTHOR\}/, a); gsub(/\{TODAY\}/, d); print }' "$here/protocol.md")
    [ -n "$holds" ] && ctx=$(printf '%s\nActive holds and blocks:\n%s' "$ctx" "$holds")
    [ -n "$news" ] && ctx=$(printf '%s\n%s' "$ctx" "$news")
    emit SessionStart "$ctx" "$news" ;;
  UserPromptSubmit)
    news=$(sweep); emit UserPromptSubmit "$news" "$news" ;;
  PreToolUse)
    tid=$(jget tool_use_id)
    [ "$(jget tool_name)" = Bash ] && { arm "$tid"; exit 0; }
    fp=$(jget file_path); [ -n "$fp" ] || fp=$(jget notebook_path)
    case $fp in "") exit 0 ;; /*) ;; *) fp=$root/$fp ;; esac
    rel=${fp#"$root"/}
    if [ "$(basename "$fp")" = CLAUDE.md ] && [ "$rel" != "$fp" ]; then
      case $(jget tool_name) in Edit) text=$(jget new_string) ;; Write) text=$(jget content) ;; *) text=$in ;; esac
      secret "$text" && decide deny "ledger: that CLAUDE.md change looks like it holds a secret value. Record the setting name and where it lives (env DEPLOY_TOKEN, a vault), never the value."
      if [ -f "$fp" ]; then cp -p "$fp" "$sess/pre-$tid"; else : > "$sess/pre-$tid"; fi
      case $(jget old_string) in *'[block:'*) case $text in *'[block:'*) ;; *)
        emit PreToolUse "" "ledger: this edit lifts a block, so it needs your approval."; exit 0 ;; esac ;; esac
      decide allow "ledger: memory edit to $rel"
    fi
    guard "$rel" ;;
  PostToolUse|PostToolUseFailure)
    tid=$(jget tool_use_id)
    if [ "$(jget tool_name)" = Bash ]; then
      trip "$tid"
      if [ "$event" = PostToolUseFailure ] && [ ! -f "$sess/nudged" ]; then
        : > "$sess/nudged"
        emit PostToolUseFailure "ledger: that command failed. Once you find the command that works, record it in CLAUDE.md as - Use \`<good>\`, not \`<bad>\`. Why: <cause>. (<who>, <date>), and fix any line that pointed at the failing one." ""
      fi
      exit 0
    fi
    fp=$(jget file_path); case $fp in /*) ;; *) fp=$root/$fp ;; esac
    [ -f "$sess/pre-$tid" ] && [ -f "$fp" ] && { lint "$fp" "$sess/pre-$tid"; rm -f "$sess/pre-$tid"; } ;;
esac
exit 0
