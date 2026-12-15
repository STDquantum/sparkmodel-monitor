"""Regression checks for the shared SF-25 / SF-26 catalogue."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import catalog
import monitor
import updates


class FerrariTests(unittest.TestCase):
    def setUp(self):
        self.ls = dict(source="looksmart", product_number="ls123", year="2025",
                       url="ls", image_url="cover")
        self.shop = dict(source="sparkmodelshop", manufacturer="Looksmart",
                         product_number="LS123", year="2025", url="shop")

    def test_identity_and_failed_crawls(self):
        old = {"original": self.ls}
        merged = monitor.merge_ferrari({"a": self.shop, "b": self.ls}, old, set())
        self.assertEqual(merged, {"original": dict(self.shop, looksmart=self.ls)})
        for fresh, failed in [
            (self.shop, ("looksmart", ("looksmart", "SF-25"))),
            (self.ls, ("sparkmodelshop", ("shopferrari", "SF-25"))),
        ]:
            self.assertEqual(monitor.merge_ferrari({"new": fresh}, merged, {failed}), merged)
            single = monitor.merge_ferrari({"new": fresh}, merged, set())
            self.assertEqual(single["original"]["source"], fresh["source"])
            self.assertNotIn("looksmart", single["original"])

    def test_gallery_and_cover_cache(self):
        listing = dict(self.shop, looksmart=self.ls)
        with TemporaryDirectory() as tmp, patch.object(catalog, "DOCS", Path(tmp)), \
                patch.object(monitor, "request") as request, \
                patch.object(catalog, "build_product", side_effect=lambda *_: {"images": ["primary"]}), \
                patch.object(catalog, "download_unique_images") as download:
            Path(tmp, "primary").write_bytes(b"shop")
            request.return_value = ('<span class="sku">LS123</span>'
                                    '<div class="woocommerce-product-gallery__wrapper">'
                                    '<a href="/wp-content/uploads/a.jpg"><img src="thumb.jpg"></a></div>')
            first = catalog.refresh_product("id", listing, None, {})
            self.assertEqual(first["images"], ["primary"])
            download.assert_not_called()
            catalog.refresh_product("id", listing, None, first)
            request.assert_called_once()
            self.ls["image_url"] = "new"
            request.return_value = request.return_value.replace("</div>", '<img src="b.jpg"></div>')
            download.return_value = ["looksmart-LS123-pending-1.jpg", "looksmart-LS123-pending-2.jpg"]
            for name in download.return_value:
                Path(tmp, name).write_text(name)
            second = catalog.refresh_product("id", listing, None, first)
            updates.compare_images(first, second, ["a"], ["a", "b", "c"])
            self.assertEqual(second["images"], ["primary", "looksmart-LS123-1.jpg", "looksmart-LS123-2.jpg"])


if __name__ == "__main__":
    unittest.main()
