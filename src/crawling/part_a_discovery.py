"""저장된 공식 목록 페이지에서 검토용 상품 목록 CSV를 생성."""

import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from part_a_common import DOMAINS, validate_url

MANIFEST_COLUMNS = (
    "product_no recipe_id url kind html_path product_name life_stage life_stage_evidence "
    "price_option_verified image_path image_url ingredient_crop nutrition_crop ocr_lang "
    "ingredients_verified_path nutrition_verified_path"
).split()
DETAILS = {
    "royalcanin": re.compile(r"^/kr/dogs/products/retail-products/[^/]+-(\d+)/?$"),
    "nowfresh": re.compile(r"^/(?:en|en-us)/dog-food/(?:dry|good-gravy)/([^/]+)/?$"),
}


def next_products(value):
    if isinstance(value, dict):
        slug = value.get("slug")
        if isinstance(slug, str) and slug.startswith(("dog-food/dry/", "dog-food/good-gravy/")):
            yield value
        for child in value.values():
            yield from next_products(child)
    elif isinstance(value, list):
        for child in value:
            yield from next_products(child)


def links(brand, html, base_url, nowfresh_locale="en-us"):
    soup = BeautifulSoup(html, "html.parser")
    if brand == "naturalcore":
        for item in soup.select('.prdList > li[id^="anchorBoxId_"]'):
            link = item.select_one(".thumbnail a[href]")
            if link:
                yield item["id"].removeprefix("anchorBoxId_"), urljoin(base_url, link["href"]), {}
    else:
        embedded = soup.select_one("script#__NEXT_DATA__")
        if brand == "nowfresh" and embedded and embedded.string:
            data = json.loads(embedded.string)
            products = data.get("props", {}).get("pageProps", {}).get("pageData", {}).get("fields", {}).get("products", [])
            for item in next_products(products):
                url = urljoin(base_url, f"/{nowfresh_locale}/" + item["slug"])
                match = DETAILS[brand].fullmatch(urlsplit(url).path)
                if match and item.get("productType") == "Bag":
                    yield match[1], url, {"recipe_id": match[1], "kind": "dry"}
        for link in soup.select("a[href]"):
            url = urljoin(base_url, link["href"])
            parsed = urlsplit(url)
            match = DETAILS[brand].fullmatch(parsed.path)
            if match:
                yield match[1], parsed._replace(query="", fragment="").geturl(), {}


def discover_html(brand, pages, *, nowfresh_locale="en-us"):
    found = {}
    for base_url, html in pages:
        for key, url, fields in links(brand, html, base_url, nowfresh_locale):
            try:
                validate_url(brand, url, nowfresh_locale=nowfresh_locale)
            except ValueError:
                continue
            found.setdefault(key, {"product_no": key, "url": url}).update(fields)
    return list(found.values())


def discover(brand, pages, *, nowfresh_locale="en-us"):
    base_url = f"https://{DOMAINS[brand]}"
    return discover_html(brand, ((base_url, page.read_text(encoding="utf-8-sig")) for page in pages),
                         nowfresh_locale=nowfresh_locale)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brand", choices=DOMAINS)
    parser.add_argument("pages", nargs="*", type=Path)
    parser.add_argument("--list-url", action="append", default=[], help="검토한 공식 목록 URL, 여러 번 지정 가능")
    parser.add_argument("--chromium", action="store_true")
    parser.add_argument("--nowfresh-locale", choices=("en", "en-us"), default="en-us")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if bool(args.pages) == bool(args.list_url):
        parser.error("로컬 목록 HTML 또는 --list-url 중 하나를 지정하세요.")
    if args.chromium and (not args.list_url or args.brand != "naturalcore"):
        parser.error("--chromium은 네츄럴코어 --list-url과 함께 사용합니다.")
    if args.list_url:
        from part_a_fetch import fetcher

        with fetcher(args.brand, chromium=args.chromium, nowfresh_locale=args.nowfresh_locale) as get:
            rows = discover_html(args.brand, ((url, get(url)) for url in args.list_url),
                                 nowfresh_locale=args.nowfresh_locale)
    else:
        rows = discover(args.brand, args.pages, nowfresh_locale=args.nowfresh_locale)
    if not rows:
        parser.error("저장된 목록 HTML에서 공식 상세 링크를 찾지 못했습니다.")
    with args.output.open("x", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"검토 후보 {len(rows)}개: {args.output}")


if __name__ == "__main__":
    main()
