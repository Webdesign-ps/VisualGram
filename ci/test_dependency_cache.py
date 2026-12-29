import hashlib
from pathlib import Path
import tempfile
import unittest

from dependency_cache import clean_result, export, field, integer


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.blob = b"compiled object"
        self.name = hashlib.sha256(self.blob).hexdigest()
        self.digest = field(1, self.name.encode()) + b"\x10" + integer(len(self.blob))
        self.path = b"bazel-out/ios_arm64-opt/bin/third-party/webrtc/_objs/webrtc/frame.o"
        self.output = field(1, self.path) + field(2, self.digest)
        self.record = field(2, self.output)

    def test_drop_all_logs_and_metadata(self):
        dirty = self.record + b"".join(field(i, b"private") for i in range(5, 10))
        self.assertEqual(clean_result(dirty), (self.record, {self.name: len(self.blob)}))

    def test_reject_unapproved_actions(self):
        for record in (
            self.record + b"\x20\x01", self.record + field(3, b"tree"),
            field(2, self.output + field(5, b"inline")),
            self.record.replace(b"frame.o", b"app.ipa"),
            self.record.replace(b"third-party", b"application"),
            self.record[:-1], field(5, b"only stdout"),
        ):
            with self.assertRaises(ValueError):
                clean_result(record)

    def test_only_referenced_verified_blobs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            blob = root / "cas" / self.name[:2] / self.name
            ac = root / "ac" / "aa" / ("a" * 64)
            ac.parent.mkdir(parents=True)
            blob.parent.mkdir(parents=True)
            ac.write_bytes(self.record + field(6, b"private"))
            blob.with_name("b" * 64).write_bytes(b"private")
            blob.write_bytes(b"x" * len(self.blob))
            self.assertEqual(export(root, root / "bad"), 0)
            blob.write_bytes(self.blob)
            self.assertEqual(export(root, root / "ok"), 1)
            files = {p.read_bytes() for p in (root / "ok").rglob("*") if p.is_file()}
            self.assertEqual(files, {self.blob, self.record})


if __name__ == "__main__":
    unittest.main()
