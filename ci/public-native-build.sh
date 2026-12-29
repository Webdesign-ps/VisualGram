#!/usr/bin/env bash
# The caller must execute only on an authorized fresh standard GitHub-hosted macOS runner.
set -euo pipefail
umask 077
[[ "${RUNNER_DEBUG:-0}" == 0 ]] || { printf '%s\n' 'Debug execution is not allowed.' >&2; exit 1; }
[[ "${GITHUB_REPOSITORY:-}" == 'Webdesign-ps/VisualGram' && "${GITHUB_ACTOR:-}" == 'Webdesign-ps' && "${GITHUB_TRIGGERING_ACTOR:-}" == 'Webdesign-ps' && "${GITHUB_REF:-}" == 'refs/heads/main' && "${GITHUB_RUN_ATTEMPT:-}" == 1 && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch ]] || { printf '%s\n' 'Unapproved repository or trigger.' >&2; exit 1; }

source_dir="$RUNNER_TEMP/VisualGramClient"
age_bin="$RUNNER_TEMP/vg-age/age/age"
recipient_file="$GITHUB_WORKSPACE/ci/age-recipient.txt"
sealed="$RUNNER_TEMP/vg-public-sealed"
[[ ! -e "$sealed" && -d "$source_dir" && -x "$age_bin" ]] || { printf '%s\n' 'Fresh build setup not available.' >&2; exit 1; }
mkdir -m 700 "$sealed"
private="$(mktemp -d "$RUNNER_TEMP/vg-sensitive.XXXXXXXX")"
cleanup() { rm -rf -- "$private" "$source_dir"; }
trap cleanup EXIT
mkdir -m 700 "$private/payload" "$private/tmp"
export TMPDIR="$private/tmp"

# Verify the exact one authorized public recipient. Its private identity is never on this runner.
# All failures here report only static reasons; never echo variable values.
if ! printf '%s  %s\n' '7c010d0b11473b170b0d4e6b7d6e6bc8bfd650313da054d3e6ceeb056e225520' "$recipient_file" | shasum -a 256 -c - > "$private/recipient-check.log" 2>&1; then
  printf '%s\n' 'Recipient pin verification failed.' >&2
  exit 1
fi
recipient="$(cat "$recipient_file")"
[[ "$recipient" == age1pq1* && "$recipient" != *$'\n'* && ${#recipient} -eq 1959 ]] || { printf '%s\n' 'Invalid recipient.' >&2; exit 1; }
# GitHub masking is intentionally NOT our log confidentiality mechanism. Capture the whole
# native process including all compiler and Bazel stdout/stderr in the private directory.
# Do not enable shell tracing, upload these logs directly, or show tails on the public run.
build_status=0
if [[ "${VG_PREFLIGHT:-}" == passed ]]; then
[[ "${VISUALGRAM_API_ID:-}" =~ ^[1-9][0-9]{0,9}$ && "${VISUALGRAM_API_HASH:-}" =~ ^[0-9a-fA-F]{32}$ ]] || { printf '%s\n' 'Missing or invalid application credentials.' >&2; exit 1; }

(
  cd "$source_dir"
  VG_LOCAL_CACHE="$RUNNER_TEMP/vg-disk" python3 tools/visualgram/build.py sideload --build-number "$GITHUB_RUN_NUMBER" --output "$private/result"
) > "$private/native-build.log" 2>&1 || build_status=$?
else
  # Only the public fixture values were present during preflight.
  export VISUALGRAM_API_ID=123456789 VISUALGRAM_API_HASH=0123456789abcdef0123456789abcdef
  build_status=86
  mv "$RUNNER_TEMP/vg-preflight.log" "$private/native-build.log"
fi

if [[ "$build_status" == 0 ]]; then
  python3 "$GITHUB_WORKSPACE/ci/verify_ipa.py" "$private/result" >> "$private/native-build.log" 2>&1 || build_status=88
fi

# Stop any accidental output if genuine native packaging did not finish. Validate exact
# allow-listed result files and read hashes only locally, without logging plaintext digests.
if [[ "$build_status" == 0 ]]; then
  if ! python3 - "$private/result" <<'PY' > "$private/validation.log" 2>&1
import hashlib, json, pathlib, sys
folder = pathlib.Path(sys.argv[1])
names = {'BuildReceipt.json', 'SHA256SUMS', 'VisualGram-Sideload-Candidate.ipa'}
assert {p.name for p in folder.iterdir()} == names
assert all(p.is_file() and not p.is_symlink() for p in folder.iterdir())
assert sum(p.stat().st_size for p in folder.iterdir()) <= 389_000_000
ipa = folder / 'VisualGram-Sideload-Candidate.ipa'
with ipa.open('rb') as handle:
    observed = hashlib.file_digest(handle, 'sha256').hexdigest()
expected = (folder / 'SHA256SUMS').read_text().split()[0]
receipt = json.loads((folder / 'BuildReceipt.json').read_text())
assert expected == observed == receipt['sha256']
assert receipt['mode'] == 'sideload' and receipt['upstream'] == '4334a025cfdfcbf10ed5d98d5f07914797e7c19f'
PY
  then
    build_status=87
  fi
fi

if [[ "$build_status" == 0 ]]; then
  # Never place a plaintext output in the public upload directory.
  payload="$private/result"
  kind=device
  member_names=(VisualGram-Sideload-Candidate.ipa SHA256SUMS BuildReceipt.json)
else
  # Confidential, bounded diagnostic only. It is additionally redacted for the local reviewer,
  # but its authenticated encryption, not log masking/redaction, is the confidentiality boundary.
  payload="$private/payload"
  kind=diagnostic
  # Recheck the patch-pinned collector after the build, before executing it.
  if ! printf '%s  %s\n' 'de7e5a2eacc65faadb8e4687b87a7c813528e0e7b4a412bcda45758bdf7f87ef' "$source_dir/tools/visualgram/redact_build_logs.py" | shasum -a 256 -c - > "$private/redact-check.log" 2>&1; then
    printf '%s\n' 'Private diagnostic collector integrity check failed; no output uploaded.' >&2
    exit 1
  fi
  python3 "$source_dir/tools/visualgram/redact_build_logs.py" "$private/native-build.log" "$private/validation.log" "$payload/BuildFailure.log" > "$private/redact.log" 2>&1
  member_names=(BuildFailure.log)
fi

# No application credential environment is present in the encryption process or subsequent
# upload action. The identity cannot be derived from the recipient (native age hybrid).
unset VISUALGRAM_API_ID VISUALGRAM_API_HASH
if ! (COPYFILE_DISABLE=1 tar -C "$payload" -cf - "${member_names[@]}" | "$age_bin" --recipient "$recipient" --output "$sealed/result.tar.age") > "$private/encrypt.log" 2>&1; then
  rm -f -- "$sealed/result.tar.age"
  printf '%s\n' 'Authenticated artifact encryption failed; no artifact will be uploaded.' >&2
  exit 1
fi
if ! python3 - "$sealed" "$kind" <<'PY' > "$private/ciphertext-check.log" 2>&1
import hashlib, json, os, pathlib, sys
folder = pathlib.Path(sys.argv[1]); kind = sys.argv[2]
blob = folder / 'result.tar.age'
assert {p.name for p in folder.iterdir()} == {'result.tar.age'}
assert blob.is_file() and not blob.is_symlink() and 100 < blob.stat().st_size <= 390_000_000
with blob.open('rb') as handle:
    assert handle.readline(64) == b'age-encryption.org/v1\n'
    handle.seek(0); checksum = hashlib.file_digest(handle, 'sha256').hexdigest()
receipt = {'schema':'visualgram-private-ciphertext-v1','algorithm':'age v1.4.0 native ML-KEM-768+X25519 recipient','recipient_file_sha256':'7c010d0b11473b170b0d4e6b7d6e6bc8bfd650313da054d3e6ceeb056e225520','ciphertext':'result.tar.age','ciphertext_sha256':checksum,'bytes':blob.stat().st_size,'kind':kind,'run_id':os.environ['GITHUB_RUN_ID'],'run_attempt':os.environ['GITHUB_RUN_ATTEMPT'],'commit':os.environ['GITHUB_SHA']}
(folder / 'CIPHERTEXT-RECEIPT.json').write_text(json.dumps(receipt,indent=2)+'\n')
PY
then
  rm -f -- "$sealed/result.tar.age" "$sealed/CIPHERTEXT-RECEIPT.json"
  printf '%s\n' 'Ciphertext validation failed; no artifact will be uploaded.' >&2
  exit 1
fi
printf 'sealed=true\n' >> "$GITHUB_OUTPUT"
if [[ "$build_status" == 0 ]]; then
  printf 'built=true\n' >> "$GITHUB_OUTPUT"
  printf '%s\n' 'Native candidate encrypted. Physical installation remains unverified.'
else
  printf 'built=false\n' >> "$GITHUB_OUTPUT"
  printf 'Native build did not complete (exit code %d); confidential diagnostic encrypted.\n' "$build_status"
fi
# Exit trap promptly removes native logs, output and source build configuration, even on failure.
