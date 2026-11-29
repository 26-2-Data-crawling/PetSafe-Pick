import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/crawling"))

from part_a_common import save
from royalcanin import BASE, SITEMAP, StaticClient, collect_sitemap

CHILD = f"{BASE}/kr/catalog.xml"
PRODUCTS = f"{BASE}/kr/dogs/products/retail-products/"


def xml(tag, item, urls):
    entries = "".join(f"<{item}><loc>{url}</loc></{item}>" for url in urls)
    return f'<{tag} xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</{tag}>'.encode()


def html(name, food="강아지 건식사료"):
    return (
        f"<h1>{name}</h1><h2>{food}</h2><h3>사용한 원료의 명칭</h3>"
        "<p>쌀, 육분</p><h3>등록성분량</h3><p>조단백 25% 이상, 수분 10% 이하</p>"
        "<h3>급여 가이드</h3><p>칼슘 99% 이상</p>"
    ).encode()


class SitemapTest(unittest.TestCase):
    def test_nested_sitemap_scope_dedup_and_raw(self):
        urls = [f"{PRODUCTS}food-{index}" for index in range(1, 5)]
        responses = {
            SITEMAP: xml("sitemapindex", "sitemap", [CHILD, CHILD, f"{BASE}/us/sitemap.xml"]),
            CHILD: xml("urlset", "url", [*urls, urls[0] + "?variant=1",
                                        f"{BASE}/kr/dogs/products/vet-products/item-7"]),
            urls[0]: html("테스트 어덜트 2 kg"),
            urls[1]: html("테스트 어덜트 4 kg"),
            urls[2]: html("테스트 파우치", "강아지 습식사료"),
            urls[3]: html("확인 필요", "반려견 사료"),
        }
        get = Mock(side_effect=responses.__getitem__)
        rows, logs = collect_sitemap(get)
        self.assertEqual(get.call_count, 6)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ingredients_raw"], "쌀, 육분")
        self.assertEqual(rows[0]["life_stage"], "adult")
        self.assertEqual(rows[0]["weight_g"], 2000)
        self.assertEqual(rows[0]["crude_protein"], 25)
        self.assertNotIn("calcium", rows[0])
        self.assertTrue({"__duplicate__", "__excluded__", "__review__"} <= {
            row["field_name"] for row in logs})
        with tempfile.TemporaryDirectory() as output:
            raw, _ = save("royalcanin", rows, logs, Path(output))
            with raw.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(len(reader.fieldnames), 33)
                self.assertEqual(len(list(reader)), 1)

    def test_403_and_429_stop_before_next_detail(self):
        for code in (403, 429):
            with self.subTest(code=code):
                first, second = f"{PRODUCTS}first-1", f"{PRODUCTS}second-2"
                session = Mock(spec=requests.Session)
                pause = Mock()

                def response(status, body):
                    result = requests.Response()
                    result.status_code, result._content = status, body
                    return result

                session.get.side_effect = [
                    response(200, b"User-agent: *\nCrawl-delay: 7\nDisallow: /admin"),
                    response(200, xml("urlset", "url", [first, second])),
                    response(code, b""),
                ]
                rows, logs = collect_sitemap(StaticClient(session, interval=5, pause=pause).get)
                self.assertEqual(rows, [])
                self.assertEqual(session.get.call_count, 3)
                self.assertEqual(session.get.call_args.args[0], first)
                self.assertFalse(session.get.call_args.kwargs["allow_redirects"])
                self.assertEqual([item.args[0] for item in pause.call_args_list], [7, 7])
                self.assertTrue(any(entry["field_name"] == "__stop__" and str(code) in entry["note"]
                                    for entry in logs))

    def test_resume_with_updated_english_composition_parser(self):
        prior, review = f"{PRODUCTS}first-1", f"{PRODUCTS}adult-8%2B-2"
        children = {SITEMAP: xml("urlset", "url", [prior, review.replace("%2B", "%2b")]),
                    prior: html("테스트 어덜트")}
        rows, logs = collect_sitemap(lambda url: children[url] if url in children else html("검토", "사료"))
        self.assertEqual(len(rows), 1)
        body = b"COMPOSITION: rice, poultry.\nADDITIVES (per kg): Vitamin A.\nANALYTICAL CONSTITUENTS: Crude ash: 6.5% - Protein: 30%. FEEDING INSTRUCTIONS: For RSA: Crude fat: 90%."
        children[review] = html("테스트 어덜트 8+").split(b"<p>")[0] + b"<p>" + body + b"</p>"
        get = Mock(side_effect=children.__getitem__)
        rows, logs = collect_sitemap(get, (rows, logs), retry_review=True)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(rows[-1]["crude_ash"], 6.5)
        self.assertNotIn("crude_fat", rows[-1])
        self.assertEqual(rows[-1]["ingredients_raw"], "COMPOSITION: rice, poultry.")
        self.assertEqual(rows[-1]["life_stage"], "senior")

    def test_percent_escape_redirect_stays_on_the_same_product(self):
        session = Mock(spec=requests.Session)
        robots, redirect = requests.Response(), requests.Response()
        robots.status_code = 200
        robots._content = b"User-agent: *\nDisallow: /admin"
        redirect.status_code = 301
        url = f"{PRODUCTS}adult-8%2B-2"
        target = url.replace("%2B", "%2b")
        redirect.headers["Location"] = target
        session.get.side_effect = [robots, redirect, redirect]
        pause = Mock()
        client = StaticClient(session, pause=pause)
        with patch("royalcanin.lowercase_escape_body", return_value=b"product") as request:
            self.assertEqual(client.get(url), b"product")
            request.assert_called_once_with(target)
            redirect.headers["Location"] = f"{PRODUCTS}unrelated-3"
            with self.assertRaises(ValueError):
                client.get(url)
            request.assert_called_once()
        self.assertEqual(pause.call_count, 3)
