import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/crawling"))

from part_a_catalog import collect
from part_a_common import save
from part_a_discovery import MANIFEST_COLUMNS, discover


class CatalogTest(unittest.TestCase):
    def test_naturalcore_label_match_checks_rgb_pixels(self):
        from PIL import Image
        from naturalcore_label_audit import compare

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            original, current = path / "original.png", path / "current.png"
            image = Image.new("RGB", (4, 4), (240, 241, 242))
            image.save(original)
            current.write_bytes(original.read_bytes())
            self.assertEqual(compare(current, original)[0], "identical_bytes")
            image.save(current, compress_level=0)
            self.assertEqual(compare(current, original)[0], "identical_pixels")
            image.putpixel((0, 0), (0, 0, 0))
            image.save(current)
            self.assertEqual(compare(current, original)[0], "different_image")

    def test_nowfresh_uses_catalog_cards_and_includes_good_gravy(self):
        def card(slug, product_type="Bag"):
            return {"fields": {"slug": slug, "productType": product_type}}

        page = {"props": {"pageProps": {
            "pageData": {"fields": {"products": [
                card("dog-food/dry/adult"),
                card("dog-food/good-gravy/beef"),
                card("dog-food/good-gravy/wet", "Can"),
                card("cat-food/dry/cat"),
            ]}},
            "globalData": {"popularSearchProducts": [card("dog-food/dry/search-only")]},
        }}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "list.html"
            path.write_text(f'<script id="__NEXT_DATA__">{json.dumps(page)}</script>', encoding="utf-8")
            found = discover("nowfresh", [path])
            international = discover("nowfresh", [path], nowfresh_locale="en")
        self.assertEqual([row["product_no"] for row in found], ["adult", "beef"])
        self.assertTrue(all(row["kind"] == "dry" for row in found))
        self.assertEqual([row["url"] for row in international], [
            "https://nowfresh.com/en/dog-food/dry/adult",
            "https://nowfresh.com/en/dog-food/good-gravy/beef",
        ])

    def test_nowfresh_international_rejects_us_detail(self):
        from part_a_common import validate_url

        validate_url("nowfresh", "https://nowfresh.com/en/dog-food/dry/adult", nowfresh_locale="en")
        with self.assertRaises(ValueError):
            validate_url("nowfresh", "https://nowfresh.com/en-us/dog-food/dry/adult", nowfresh_locale="en")

    def test_discovery_and_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "list.html").write_text(
                '<a href="/en-us/dog-food/dry/adult">Adult</a>'
                '<a href="/en-us/dog-food/dry/adult?x=1">Same</a>'
                '<a href="/en-ca/dog-food/dry/adult">Other locale</a>', encoding="utf-8"
            )
            found = discover("nowfresh", [path / "list.html"])
            self.assertEqual(len(found), 1)
            (path / "detail.html").write_text(
                '<h1>Adult</h1><p class="ingredientDetail_text_a">Pe'
                '<span class="dots">...</span><span class="expanded">as, turkey</span></p>'
                '<h3>Pet Nutrition Facts</h3><table>'
                '<tr><th>Dietary Fiber (max)</th><td>12.5%</td></tr>'
                '<tr><th>Crude protein (min)</th><td>27%</td></tr>'
                '<tr><th>Moisture (max)</th><td>10%</td><td>11 g</td></tr></table>'
                '<p>388 kcal/cup (110 g)</p>', encoding="utf-8"
            )
            first = dict(found[0], recipe_id="recipe", kind="dry", html_path="detail.html")
            manifest = path / "manifest.csv"
            with manifest.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, MANIFEST_COLUMNS)
                writer.writeheader()
                writer.writerows([
                    dict(first, product_no="broken", html_path="missing.html"),
                    first, dict(first, product_no="large-bag"),
                    dict(first, product_no="wet", kind="wet"),
                ])
            rows, logs = collect("nowfresh", manifest)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["ingredients_raw"], "Peas, turkey")
            self.assertNotIn("crude_fiber", rows[0])
            self.assertEqual(rows[0]["crude_protein"], 27)
            self.assertEqual(rows[0]["moisture"], 10)
            self.assertEqual(rows[0]["kcal_per_kg"], 3527.27)
            self.assertTrue({"__error__", "__duplicate__", "__excluded__"} <= {
                row["field_name"] for row in logs})
            raw, _ = save("nowfresh", rows, logs, path / "out")
            self.assertTrue(raw.read_bytes().startswith(b"\xef\xbb\xbf"))
            with raw.open(encoding="utf-8-sig", newline="") as handle:
                self.assertEqual(len(next(csv.reader(handle))), 33)

    def test_royalcanin_live_stops_before_request(self):
        from unittest.mock import patch
        from part_a_fetch import AccessStopped, fetcher

        with patch("part_a_fetch.requests.Session") as session:
            with self.assertRaises(AccessStopped), fetcher("royalcanin"):
                self.fail("Live fetch was enabled")
            session.assert_not_called()

    def test_naturalcore_ocr_reaches_log_and_reviewed_values(self):
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "detail.html").write_text(
                "<h1>시험 사료 2kg</h1><table><caption>보증성분</caption>"
                "<tr><th>조단백질</th></tr><tr><td>24% 이상</td></tr></table>"
                "<p>판매가 21,900원</p>", encoding="utf-8"
            )
            (path / "review.txt").write_text("원료 A, 원료 B", encoding="utf-8")
            (path / "nutrition.json").write_text(
                '[{"field":"calcium","value":0.9,"unit":"%","condition":"MIN","original":"0.9% 이상"}]',
                encoding="utf-8"
            )
            manifest = path / "manifest.csv"
            with manifest.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, MANIFEST_COLUMNS)
                writer.writeheader()
                writer.writerow(dict(product_no="1", recipe_id="a", kind="dry", html_path="detail.html",
                                     url="https://naturalcore.co.kr/product/detail.html?product_no=1",
                                     price_option_verified="yes", image_path="label.jpg",
                                     ingredient_crop="0,0,1,1", ingredients_verified_path="review.txt",
                                     nutrition_verified_path="nutrition.json"))
            ocr = Mock()
            ocr.read.return_value = "검증 전 OCR"
            rows, logs = collect("naturalcore", manifest, ocr)
            self.assertEqual(rows[0]["ingredients_raw"], "원료 A, 원료 B")
            self.assertEqual(rows[0]["crude_protein"], 24)
            self.assertEqual(rows[0]["calcium"], 0.9)
            self.assertEqual(rows[0]["price_per_100g"], 1095)
            self.assertTrue(any(x["extraction_method"] == "paddleocr" and not x["verified"] for x in logs))


if __name__ == "__main__":
    unittest.main()
