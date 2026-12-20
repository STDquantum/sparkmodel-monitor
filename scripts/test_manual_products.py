import base64
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import manual_products as manual


class ManualImageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        paths = patch.multiple(manual, DOCS=root, FILE=root / 'manual-products.js',
                               CACHE=root / 'cache.json', CATALOG_FILE=root / 'catalog.json')
        paths.start()
        self.addCleanup(paths.stop)
        publish = patch('shards.publish')
        self.publish = publish.start()
        self.addCleanup(publish.stop)
        self.raw = b'GIF89a-test'
        self.src = 'manual-images/test-A-1.gif'
        self.path = root / self.src
        self.upload = {'data': base64.b64encode(self.raw).decode()}
        manual.CATALOG_FILE.write_text(json.dumps({'products': []}))

    def save(self, model, product_id='', **kwargs):
        return manual.save_product(dict(id=product_id, manufacturer='Test', model=model,
                                        year='2026', scale='1/43', availability='Available', **kwargs))

    def test_identical_uploads_are_independent(self):
        a = self.save('A', uploads=[self.upload, self.upload])['id']
        b = self.save('B', uploads=[self.upload])['id']
        entries = manual.read_data()['entries']
        self.assertEqual(entries[a]['images'], [self.src])
        self.assertEqual(entries[b]['images'], ['manual-images/test-B-1.gif'])
        other = manual.DOCS / entries[b]['images'][0]
        self.assertFalse(self.path.samefile(other))
        self.save('A', a, removeImages=[self.src])
        self.assertFalse(self.path.exists())
        self.assertNotIn(self.src, manual.read_data()['imageHashes'])
        self.assertEqual(other.read_bytes(), self.raw)

    def test_sku_change_and_reupload(self):
        a = self.save('A', uploads=[self.upload])['id']
        result = self.save('18-38292L', a)
        src = result['catalog']['products'][0]['images'][0]
        self.assertEqual(src, 'manual-images/test-18-38292L-1.gif')
        self.assertFalse(self.path.exists())
        result = self.save('18-38292L', a, removeImages=[src], uploads=[self.upload])
        new_src, = result['catalog']['products'][0]['images']
        self.assertEqual((manual.DOCS / new_src).read_bytes(), self.raw)

    def test_failed_publish_keeps_file(self):
        a = self.save('A', uploads=[self.upload])['id']
        self.publish.side_effect = OSError()
        with self.assertRaises(OSError):
            self.save('A', a, removeImages=[self.src])
        self.assertTrue(self.path.exists())

    def test_identical_catalog_copy_stays_hidden_and_on_disk(self):
        auto = manual.DOCS / 'auto.gif'
        auto.write_bytes(self.raw)
        manual.CATALOG_FILE.write_text(json.dumps({'products': [{'id': 'a', 'images': [auto.name]}]}))
        self.save('A', 'a', uploads=[self.upload])
        result = self.save('A', 'a', removeImages=[self.src])
        self.assertEqual(result['catalog']['products'][0]['images'], [])
        self.assertTrue(auto.exists())
        self.assertFalse(self.path.exists())
