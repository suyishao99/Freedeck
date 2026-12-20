from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo

from patch_n03 import sha256, write_copy


class PackagingTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.src = root / "official-test.zip"
        self.dst = root / "patched-test.zip"
        with ZipFile(self.src, "w") as z:
            z.writestr("NewFreedeck/main.py", b"version = 1\n")
            item = ZipInfo("NewFreedeck/bin/example")
            item.create_system = 3
            item.external_attr = 0o100755 << 16
            z.writestr(item, b"not a real program")
        self.digest = sha256(self.src)

    def test_original_unchanged_and_permissions_preserved(self):
        write_copy(self.src, self.dst, {"NewFreedeck/main.py": lambda _: b"version = 2\n"}, self.digest)
        self.assertEqual(sha256(self.src), self.digest)
        with ZipFile(self.dst) as z:
            self.assertEqual(z.read("NewFreedeck/main.py"), b"version = 2\n")
            self.assertEqual(z.getinfo("NewFreedeck/bin/example").external_attr >> 16, 0o100755)
            self.assertEqual(z.read("NewFreedeck/bin/example"), b"not a real program")

    def test_wrong_version_and_missing_member_leave_no_file(self):
        with self.assertRaises(ValueError):
            write_copy(self.src, self.dst, {"NewFreedeck/main.py": lambda _: b"version = 2\n"}, "0" * 64)
        with self.assertRaises(ValueError):
            write_copy(self.src, self.dst, {"missing.py": lambda _: b"version = 2\n"}, self.digest)
        self.assertFalse(self.dst.exists())

    def test_does_not_overwrite_a_file(self):
        self.dst.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            write_copy(self.src, self.dst, {"NewFreedeck/main.py": lambda _: b"version = 2\n"}, self.digest)
        self.assertEqual(self.dst.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
