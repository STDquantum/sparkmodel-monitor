import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import carmodel
import catalog
from image_names import image_prefix


class ImageNameTests(unittest.TestCase):
    def test_carmodel_uses_manufacturer_number(self):
        listing = dict(name='Test', url='test', year='2026', model='VCARB-03',
                       product_number='18-38292L', availability='Available')
        detail = ({}, {'Product number': '18-38292L'}, ['cover.jpg'])
        with TemporaryDirectory() as tmp, patch.object(catalog, 'DOCS', Path(tmp)), \
                patch.object(carmodel, 'request'), patch.object(carmodel, 'parse_detail', return_value=detail), \
                patch.object(carmodel, 'image_bytes', return_value=b'cover'):
            p = carmodel.build_product('burago-203646', listing)
            self.assertEqual(p['id'], 'burago-203646')
            self.assertEqual(p['images'], ['images/burago-18-38292L-1.jpg'])
            self.assertEqual((Path(tmp) / p['images'][0]).read_bytes(), b'cover')

    def test_minichamps_and_bbr_use_sku(self):
        for number, expected in [('417250101', 'minichamps-417250101'), ('BBR231T38', 'bbr-bbr231t38')]:
            listing = dict(name='Test', url='test', source='minichamps', product_number=number)
            with patch.object(catalog, 'download_unique_images') as download:
                catalog.build_product('minichamps-site-id', listing, ({}, {}, ['a.jpg']))
                download.assert_called_once_with(['a.jpg'], expected)

    def test_filename_escapes_separators(self):
        prefix = image_prefix('AC/DC', '../123')
        self.assertNotIn('/', prefix)
        self.assertNotIn('..', prefix)
