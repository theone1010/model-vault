#!/bin/bash
# model-vault: download Hugging Face models fast and archive them to Google Drive from a Mac.
# - 8-connection resumable downloads (pdl.py)
# - "keep" models go to LM Studio's folder AND Drive; "archive" models go to Drive only, then are freed locally
# - Waits for Google Drive for desktop to really finish uploading (upstate), re-adds dropped uploads
# Safe to re-run: finished files are skipped, partial downloads resume.
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
MANIFEST="${MANIFEST:-$DIR/../manifest.tsv}"
STAGE="${STAGE:-$HOME/model-vault/staging}"; LOG="${LOG:-$HOME/model-vault/progress.log}"
LMS="${LMS:-$HOME/.lmstudio/models}"
GD="${GD:-$(ls -d "$HOME"/Library/CloudStorage/GoogleDrive-*/"My Drive" 2>/dev/null | head -1)/AI-Model-Archive}"
RESERVE_GB=${RESERVE_GB:-10}
mkdir -p "$STAGE" "$LMS" "$(dirname "$LOG")"
log(){ echo "$(date '+%m/%d %H:%M:%S') $*" | tee -a "$LOG"; }
caffeinate -dimsu -w $$ &
pgrep -qf "Google Drive" || open -a "Google Drive" 2>/dev/null
mkdir -p "$GD/models" || { log "Google Drive folder not found - install/open Google Drive for desktop"; exit 1; }
free_gb(){ df -g "$HOME" | awk 'NR==2{print $4}'; }
size(){ stat -f%z "$1" 2>/dev/null; }
dl(){ [ "$(size "$2")" = "$3" ] && [ ! -f "$2.state" ] && return 0
  local t=0; until [ "$(size "$2")" = "$3" ] && [ ! -f "$2.state" ]; do t=$((t+1)); [ $t -gt 30 ] && return 1
    /usr/bin/python3 "$DIR/pdl.py" "$1" "$2" "$3" 8 </dev/null || sleep 15; done; }
UPS="$DIR/upstate"; [ -x "$UPS" ] || swiftc -O -o "$UPS" "$DIR/upstate.swift" 2>/dev/null
# Google Drive ignores re-added files until its sync restarts
kick_drive(){ osascript -e 'quit app "Google Drive"' >/dev/null 2>&1; sleep 15; open -a "Google Drive"; sleep 30; }
upload_wait(){ # $1 = file in Drive folder, $2 = original to re-copy from if Drive drops the upload
  local n=0 idle=0 st t0=$(date +%s) sz=$(stat -f%z "$1" 2>/dev/null)
  local limit=$(( ${sz:-0}/400000 + 1800 ))
  if [ ! -x "$UPS" ]; then sleep $(( ${sz:-0}/1000000 + 300 )); return 0; fi
  while :; do
    st=$("$UPS" "$1" 2>/dev/null); [ "$st" = uploaded ] && break
    if [ "$st" = uploading ]; then idle=0; else idle=$((idle+1)); fi
    if { [ $idle -ge 10 ] || [ $(( $(date +%s) - t0 )) -gt $limit ]; } && [ -n "$2" ] && [ -f "$2" ]; then idle=0
      log "      upload stalled - re-adding $(basename "$1")"; rm -f "$1"; sleep 5; cp "$2" "$1"; kick_drive; t0=$(date +%s); fi
    n=$((n+1)); [ $((n % 15)) = 0 ] && log "      ...still uploading $(basename "$1") ($st)"; sleep 60
  done
  # NOTE: never evict a file that is still uploading - it cancels the upload
  sleep 30; fileproviderctl evict "$1" >/dev/null 2>&1; return 0; }
need_space(){ while [ "$(free_gb)" -lt $(( $1 + RESERVE_GB )) ]; do log "      waiting for disk space"; sleep 300; done; }
log "=== START ==="
while IFS=$'\t' read -r MODE REPO FILE BYTES <&3; do
  case "$MODE" in \#*|"") continue;; esac
  URL="https://huggingface.co/$REPO/resolve/main/$FILE?download=true"; NAME=$(basename "$FILE"); GB=$(( BYTES/1000000000 + 1 ))
  DRV="$GD/models/$REPO/$FILE"; mkdir -p "$(dirname "$DRV")"
  ONDRIVE=0; [ "$(size "$DRV")" = "$BYTES" ] && ONDRIVE=1
  if [ "$MODE" = keep ]; then
    DEST="$LMS/$REPO/$NAME"; mkdir -p "$(dirname "$DEST")"
    if [ "$(size "$DEST")" != "$BYTES" ] || [ -f "$DEST.state" ]; then need_space "$GB"; log "KEEP  $NAME (${GB} GB)"; dl "$URL" "$DEST" "$BYTES" || { log "FAILED $NAME"; continue; }; fi
    [ $ONDRIVE = 1 ] || { need_space "$GB"; cp "$DEST" "$DRV"; }
    upload_wait "$DRV" "$DEST"; log "OK    $NAME (local + Drive)"; continue
  fi
  if [ $ONDRIVE = 1 ]; then upload_wait "$DRV" ""; log "SKIP  $NAME already on Drive"; continue; fi
  need_space "$GB"; log "GET   $NAME (${GB} GB)"
  TMP="$STAGE/$REPO/$FILE"; mkdir -p "$(dirname "$TMP")"
  dl "$URL" "$TMP" "$BYTES" || { log "FAILED download $NAME"; continue; }
  cp "$TMP" "$DRV" && upload_wait "$DRV" "$TMP" && rm -f "$TMP" && log "OK    $NAME on Drive (local copy freed)"
done 3< "$MANIFEST"
log "=== FINISHED ==="
