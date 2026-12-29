"""Verify the final archived iOS product on the disposable Apple host."""
import json
from pathlib import Path, PurePosixPath
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import zipfile


def check(condition):
    if not condition:
        raise ValueError("IPA validation failed")


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE)


def compatible(version):
    numbers = tuple(map(int, version.split(".")))
    return 1 <= len(numbers) <= 3 and (0,) < numbers <= (27, 0, 1)


def verify(folder):
    receipt = json.loads((folder / "BuildReceipt.json").read_text())
    ipa = folder / "VisualGram-Sideload-Candidate.ipa"
    with zipfile.ZipFile(ipa) as z:
        check(len(set(z.namelist())) == len(z.namelist()))
        for item in z.infolist():
            p = PurePosixPath(item.filename)
            check(not p.is_absolute() and ".." not in p.parts and "\\" not in item.filename)
            check(not stat.S_ISLNK(item.external_attr >> 16))
            check(p.parts[0] in {"Payload", "__MACOSX"})
        check(z.testzip() is None)
    with tempfile.TemporaryDirectory() as tmp:
        run("ditto", "-x", "-k", ipa, tmp)
        app, = (Path(tmp) / "Payload").glob("*.app")
        check(not any(app.rglob("*.appex")) and not any(app.rglob("*.mobileprovision")))
        check(not any(app.rglob("*.app")))
        info = plistlib.loads((app / "Info.plist").read_bytes())
        check(info["CFBundleIdentifier"] == receipt["bundleIDBeforeSigning"])
        check(1 in info["UIDeviceFamily"] and compatible(info["MinimumOSVersion"]))
        check(info["CFBundleSupportedPlatforms"] == ["iPhoneOS"])
        run("codesign", "--verify", "--deep", "--strict", app)
        ent = plistlib.loads(run("codesign", "-d", "--entitlements", ":-", app))
        check(ent == {"com.apple.security.application-groups": ["group." + info["CFBundleIdentifier"]]})
        binaries = [app / info["CFBundleExecutable"], *app.rglob("*.dylib")]
        for framework in app.rglob("*.framework"):
            plist = plistlib.loads((framework / "Info.plist").read_bytes())
            binaries.append(framework / plist["CFBundleExecutable"])
        for binary in binaries:
            check(binary.resolve().is_relative_to(app.resolve()))
            check(b"arm64" in run("xcrun", "lipo", "-archs", binary).split())
            commands = run("xcrun", "otool", "-arch", "arm64", "-l", binary).decode()
            check(not re.search(r"(?m)^\s*cryptid\s+[1-9]", commands))
            check("LC_CODE_SIGNATURE" in commands)
            if "LC_BUILD_VERSION" in commands:
                check(re.search(r"(?m)^\s*platform\s+(?:2|IOS|iOS)\s*$", commands))
                version = re.search(r"\bminos\s+([\d.]+)", commands)
            else:
                version = re.search(r"LC_VERSION_MIN_IPHONEOS\s+cmdsize\s+\d+\s+version\s+([\d.]+)", commands)
            check(version and compatible(version[1]))
            run("codesign", "--verify", "--strict", binary)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
