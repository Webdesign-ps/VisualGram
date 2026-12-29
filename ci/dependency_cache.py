"""Export only successful dependency outputs from a Bazel 9 SHA-256 disk cache.

ActionResult (REAPI v2) may contain logs, execution metadata and inline data.
Rebuild the records from OutputFile paths and verified CAS digests alone.
Never traverse or copy unreferenced blobs, trees, symlinks or unknown records.
"""
import hashlib
import os
from pathlib import Path
import re
import sys

LIMIT = 3_500_000_000
HASH = re.compile(r"[a-f0-9]{64}")
OUTPUT = re.compile(
    rb"bazel-out/[^/]+/bin/(?:third-party/|build-system/lean/|external/|"
    rb"submodules/(?:TgVoipWebrtc|TelegramCore/SyncCore|ffmpeg)/)"
    rb".+\.(?:a|o|d|h|c|olean|ilean|pcm|swiftmodule|swiftdoc|modulemap)"
)


def integer(n):
    result = bytearray()
    while n > 127:
        result.append(128 | (n & 127))
        n >>= 7
    return bytes(result + bytes([n]))


def field(number, data):
    return integer(number * 8 + 2) + integer(len(data)) + data


def fields(data):
    pos = 0

    def read():
        nonlocal pos
        value = 0
        for shift in range(0, 70, 7):
            if pos >= len(data):
                raise ValueError()
            byte = data[pos]
            pos += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise ValueError()

    while pos < len(data):
        number, wire = divmod(read(), 8)
        if wire == 0:
            yield number, read()
        elif wire == 2:
            size = read()
            if size > len(data) - pos:
                raise ValueError()
            yield number, data[pos:pos + size]
            pos += size
        else:
            raise ValueError()


def clean_result(data):
    record = bytearray()
    blobs = {}
    for tag, value in fields(data):
        if tag in (5, 6, 7, 8, 9):  # stdout, stderr and execution metadata
            continue
        if tag != 2:
            raise ValueError()
        output = dict(fields(value))
        path = output[1]
        if set(output) - {1, 2, 4} or not OUTPUT.fullmatch(path) or b".." in path.split(b"/"):
            raise ValueError()
        digest = dict(fields(output[2]))
        name = digest[1].decode("ascii")
        size = digest.get(2, 0)
        if not HASH.fullmatch(name) or not 0 < size <= LIMIT:
            raise ValueError()
        blobs[name] = size
        packed = field(1, digest[1]) + b"\x10" + integer(size)
        executable = b"\x20\x01" if output.get(4) else b""
        record.extend(field(2, field(1, path) + field(2, packed) + executable))
    if not record:
        raise ValueError()
    return record, blobs


def export(source, target):
    target.mkdir(mode=0o700)
    total = count = 0
    seen = set()
    entries = sorted((source / "ac").glob("*/*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for ac in entries:
        if not HASH.fullmatch(ac.name) or ac.is_symlink() or ac.stat().st_size > 2**20:
            continue
        try:
            record, blobs = clean_result(ac.read_bytes())
            new = {k: v for k, v in blobs.items() if k not in seen}
            cost = sum(new.values()) + len(record) + 2048 * (1 + len(new))
            if total + cost > LIMIT:
                continue
            for name, size in new.items():
                blob = source / "cas" / name[:2] / name
                if blob.is_symlink() or blob.stat().st_size != size:
                    raise ValueError()
                with blob.open("rb") as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() != name:
                        raise ValueError()
        except (ValueError, TypeError, KeyError, AttributeError, FileNotFoundError):
            continue
        for name in new:
            rel = Path("cas", name[:2], name)
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            os.link(source / rel, target / rel)
            seen.add(name)
        dest = target / "ac" / ac.name[:2] / ac.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(record)
        total += cost
        count += 1
    return count


if __name__ == "__main__":
    count = export(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Dependency cache actions retained: {count}")
    if count:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("ready=true", file=out)
