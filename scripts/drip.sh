#!/usr/bin/env bash
# Move the next N commits from the `queue` branch onto `main`, re-dated to today.
# Commits already on main (same changes) are skipped automatically.
set -euo pipefail

N="${COMMITS_PER_DAY:-4}"
TZ_NAME="${DRIP_TZ:-Asia/Kolkata}"
START_DATE="${START_DATE:-2026-12-14}"

TODAY=$(TZ="$TZ_NAME" date +%Y-%m-%d)
if [[ "$TODAY" < "$START_DATE" ]]; then
  echo "Before start date $START_DATE - skipping."
  exit 0
fi

git fetch origin main queue
git checkout -B main origin/main

# commits on queue whose changes are not on main yet, oldest first
mapfile -t TODO < <(git cherry origin/main origin/queue | awk '$1=="+"{print $2}')
echo "pending in queue: ${#TODO[@]}"
if [ "${#TODO[@]}" -eq 0 ]; then
  echo "::warning::Queue is empty - nothing to push today. Add commits to the queue branch."
  exit 0
fi

COUNT=$(( ${#TODO[@]} < N ? ${#TODO[@]} : N ))
# stamp commits a few minutes apart, ending at the run time, never before today's midnight
NOW=$(date +%s)
MIDNIGHT=$(TZ="$TZ_NAME" date -d "$TODAY 00:00:30" +%s)
for i in $(seq 0 $((COUNT-1))); do
  SHA="${TODO[$i]}"
  T=$(( NOW - (COUNT-1-i) * (90 + RANDOM % 150) ))
  [ "$T" -lt $(( MIDNIGHT + i * 20 )) ] && T=$(( MIDNIGHT + i * 20 ))
  STAMP=$(TZ="$TZ_NAME" date -d "@$T" --iso-8601=seconds)
  AUTHOR_NAME=$(git log -1 --format=%an "$SHA")
  AUTHOR_EMAIL=$(git log -1 --format=%ae "$SHA")
  GIT_AUTHOR_DATE="$STAMP" GIT_COMMITTER_DATE="$STAMP" \
  GIT_AUTHOR_NAME="$AUTHOR_NAME" GIT_AUTHOR_EMAIL="$AUTHOR_EMAIL" \
  GIT_COMMITTER_NAME="$AUTHOR_NAME" GIT_COMMITTER_EMAIL="$AUTHOR_EMAIL" \
    git cherry-pick --allow-empty --keep-redundant-commits "$SHA" >/dev/null
  # cherry-pick keeps the old author date; reset it to the new one
  GIT_COMMITTER_DATE="$STAMP" GIT_COMMITTER_NAME="$AUTHOR_NAME" GIT_COMMITTER_EMAIL="$AUTHOR_EMAIL" \
    git commit --amend --no-edit --date="$STAMP" --allow-empty >/dev/null
  echo "added: $(git log -1 --format='%ad  %s' --date=iso)"
done

git push origin main
echo "left in queue: $(( ${#TODO[@]} - COUNT ))"
