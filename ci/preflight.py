"""Compile dependency tests only. No application credentials reach this step."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path.cwd()
sys.path.insert(0, str(root / "tools/visualgram"))
import build

if any(k in os.environ for k in ("VISUALGRAM_API_ID", "VISUALGRAM_API_HASH")):
    raise RuntimeError("Unexpected app secrets in dependency test")
config = build.load_inputs("sideload", {
    "VISUALGRAM_API_ID": "123456789",
    "VISUALGRAM_API_HASH": "0123456789abcdef" * 2,
})
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "fixture.json"
    path.write_text(json.dumps(config))
    subprocess.run([
        sys.executable, "build-system/Make/Make.py",
        "--cacheDir", str(Path(os.environ["RUNNER_TEMP"]) / "vg-disk"),
        "build", "--configurationPath", str(path), "--configuration", "release_arm64",
        "--buildNumber", os.environ["GITHUB_RUN_NUMBER"], "--sandbox", "--lock",
        "--xcodeManagedCodesigning", "--visualGramLocalPackaging", "--continueOnError",
    ], env={**os.environ, "VG_DEPENDENCY_CHECK": "1"}, check=True)
if (root / "bazel-bin/Telegram/Telegram.ipa").exists():
    raise RuntimeError("Unexpected application output in dependency-only step")
