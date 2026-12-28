import tempfile
import unittest
import zipfile
from pathlib import Path
import studio


class StudioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.p = self.root / 'demo'
        self.clip = self.p / 'temporales/0123456789abcdef/a.mp4'
        self.clip.parent.mkdir(parents=True)
        self.clip.write_bytes(b'frames')
        self.orig = self.p / 'temporales/a.mp4'
        self.orig.write_bytes(b'frames')
        studio.record(self.p, [self.clip, self.orig])

    def test_preview_and_apply(self):
        self.assertEqual(studio.clean(self.p)['clean_bytes'], 6)
        self.assertEqual(studio.inspect(self.p)['duplicate_bytes'], 6)
        self.assertEqual(studio.clean(self.p, True)['removed_bytes'], 6)
        self.assertFalse(self.clip.exists())
        self.assertTrue(self.orig.exists())
        self.assertEqual(studio.clean(self.p, True)['removed_bytes'], 0)

    def test_modified(self):
        self.clip.write_bytes(b'edited')
        self.assertEqual(studio.clean(self.p, True)['removed_bytes'], 0)

    def test_reference(self):
        (self.p / 'proyecto.json').write_text('{"input":"temporales/0123456789abcdef/a.mp4"}')
        self.assertEqual(studio.clean(self.p, True)['removed_bytes'], 0)

    def test_archive(self):
        out = self.root / 'demo.zip'
        studio.archive(self.p, out)
        self.assertFalse(out.exists())
        self.assertTrue(studio.archive(self.p, out, True)['verified'])
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.read('temporales/a.mp4'), b'frames')
            self.assertNotIn('temporales/0123456789abcdef/a.mp4', z.namelist())
        self.assertTrue(self.clip.exists())
        with self.assertRaises(ValueError):
            studio.archive(self.p, out, True)

    def test_boundaries(self):
        with self.assertRaises(ValueError):
            studio.project('../demo', self.root)
        with self.assertRaises(ValueError):
            studio.archive(self.p, self.p / 'demo.zip', True)
        (self.p/'.env').touch()
        with self.assertRaises(ValueError):
            studio.archive(self.p, self.root/'test.zip', True)

    def test_link(self):
        try:
            (self.p / 'link').symlink_to(self.orig)
        except OSError:
            import os
            import subprocess
            if os.name != 'nt':
                self.skipTest('Symlinks unavailable')
            other = self.root / 'other'
            other.mkdir()
            subprocess.run(['cmd.exe','/d','/c','mklink','/J',str(self.p/'link'),str(other)],
                           check=True, capture_output=True)
        with self.assertRaises(ValueError):
            studio.clean(self.p, True)
