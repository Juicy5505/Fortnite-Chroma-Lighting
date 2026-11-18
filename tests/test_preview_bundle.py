import base64
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gallery_builder', ROOT / 'tools/build_workshop_preview.py')
gallery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gallery)

class PreviewBundleTests(unittest.TestCase):
    def test_gallery_matches_version_and_exports_every_frame(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'VERSION').write_text('test-build')
            out = root / 'workshop'
            with patch.object(gallery, 'ROOT', root), patch.object(gallery, 'OUT', out), contextlib.redirect_stdout(io.StringIO()):
                gallery.build()
            catalog = json.loads((out / 'catalog.json').read_text())
            page = (out / 'preview.html').read_text(encoding='utf-8')
            data = page.split('<script type="application/json" id="data">', 1)[1].split('</script>', 1)[0]
            entries = json.loads(data)
            self.assertEqual(catalog['controller_version'], 'test-build')
            self.assertEqual(catalog['effect_count'], 46)
            self.assertEqual(catalog['preview_count'], 60)
            ids = [entry['id'] for entry in entries]
            self.assertEqual(len(set(ids)), 60)
            for mode in ('fire', 'reload'):
                for rarity in gallery.RARITY_HUES:
                    self.assertIn(mode + ':' + rarity, ids)
            self.assertEqual([entry['id'] for entry in catalog['entries']], ids)
            for entry in entries:
                self.assertEqual(len(base64.b64decode(entry['rgb'], validate=True)), entry['frames'] * 6 * 22 * 3)
            self.assertFalse(catalog['physical_verified'])

if __name__ == '__main__':
    unittest.main()
