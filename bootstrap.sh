#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
upstream=4334a025cfdfcbf10ed5d98d5f07914797e7c19f
dest="${1:-VisualGram-Client}"
if [[ -e "$dest" ]]; then
  printf '%s\n' 'The destination already exists; choose a new directory so the bootstrap does not overwrite files.' >&2
  exit 2
fi
if [[ "$#" -gt 2 || ( "$#" -eq 2 && "$2" != --with-submodules ) ]]; then
  printf '%s\n' "Usage: bash bootstrap.sh [new-directory] [--with-submodules]" >&2
  exit 2
fi
git clone --filter=blob:none --no-checkout -- https://github.com/TelegramMessenger/Telegram-iOS.git "$dest"
git -C "$dest" checkout --detach "$upstream"
test "$(git -C "$dest" rev-parse HEAD)" = "$upstream"
git -C "$dest" switch -c visualgram
git -C "$dest" apply --check --binary "$here/VisualGram.patch"
git -C "$dest" apply --binary "$here/VisualGram.patch"
git -C "$dest" apply --check "$here/ci/native.patch"
git -C "$dest" apply "$here/ci/native.patch"
if [[ "${2:-}" == --with-submodules ]]; then
  git -C "$dest" -c protocol.file.allow=never submodule update --init --recursive --jobs 4
fi
printf '%s\n' "VisualGram native source applied. Nothing was built or published. Read $dest/tools/visualgram/INSTALL-UK.md."
