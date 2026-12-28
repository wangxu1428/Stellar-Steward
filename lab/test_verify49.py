import os
import tempfile
import unittest
import zipfile

from .verify49 import inspect_mod


def package(path, outer=None, inner=None, extras=()):
    outer = outer or 'name="Synthetic"\nversion="1.2"\nsupported_version="3.4.*"\npath="mod/demo"\n'
    inner = inner or 'name="Synthetic"\nversion="1.2"\nsupported_version="3.4.*"\n'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("demo.mod", outer)
        z.writestr("demo/descriptor.mod", inner)
        z.writestr("demo/readme.txt", "synthetic")
        for name, value in extras:
            z.writestr(name, value)


class InspectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "demo.zip")

    def tearDown(self):
        self.tmp.cleanup()

    def test_accepts_matching_archive(self):
        package(self.path)
        result = inspect_mod(self.path, "demo", "1.2")
        self.assertEqual(result["file_count"], 3)
        self.assertEqual(len(result["sha256"]), 64)

    def test_rejects_descriptor_mismatch(self):
        package(self.path, inner='name="Other"\nversion="1.2"\nsupported_version="3.4.*"\n')
        with self.assertRaises(ValueError):
            inspect_mod(self.path, "demo", "1.2")

    def test_rejects_unsafe_and_forbidden_paths(self):
        for member in ("../evil.txt", "demo/Run.EXE", "demo/model.safetensors", "DEMO/readme.txt",
                       "demo/con.txt", "demo/aux/file.txt", "demo/a. /file.txt", "demo/dir/../file.txt",
                       "demo/README.txt", "demo/data:s.txt", "demo/bin/x.cmd"):
            with self.subTest(member=member):
                package(self.path, extras=((member, "x"),))
                with self.assertRaises(ValueError):
                    inspect_mod(self.path, "demo", "1.2")

    def test_rejects_wrong_outer_path_and_inner_path(self):
        package(self.path, outer='name="Synthetic"\nversion="1.2"\nsupported_version="3.4.*"\npath="mod/other"\n')
        with self.assertRaises(ValueError):
            inspect_mod(self.path, "demo", "1.2")
        package(self.path, inner='name="Synthetic"\nversion="1.2"\nsupported_version="3.4.*"\npath="mod/demo"\n')
        with self.assertRaises(ValueError):
            inspect_mod(self.path, "demo", "1.2")


if __name__ == "__main__":
    unittest.main()
