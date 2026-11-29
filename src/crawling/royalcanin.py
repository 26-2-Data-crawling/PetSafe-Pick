"""로얄캐닌 한국 상품의 사전 테스트 재현 및 사이트맵 수집."""

import argparse
import csv
import gzip
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from collections import deque
from pathlib import Path
from time import sleep
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from part_a_catalog import royalcanin as parse_sections
from site_test import is_allowed, parse_robots_rules

from part_a_common import ROOT, korean_percentages, notebook_output, product, record, save

BRAND = "royalcanin"
SOURCE = "사이트테스트.ipynb"
URL = "https://www.royalcanin.com/kr/dogs/products/retail-products/mini-adult-3001"
BASE = "https://www.royalcanin.com"
SITEMAP = f"{BASE}/kr/sitemap.xml"
USER_AGENT = "PetSafePick"
POLICY = ("한국 robots.txt 및 사이트의 적용 약관을 확인합니다. "
          "Mars 공통 약관의 한국 상품 페이지 적용 여부는 미확인입니다.")
RETAIL = re.compile(r"/kr/dogs/products/retail-products/[^/]*-(\d+)/?$")
SIZE = r"\d+(?:\.\d+)?\s*(?:kg|g|㎏)"
KIBBLE = re.compile(r"건식\s*(?:주식\s*)?사료|건사료|dry dog food", re.I)
EXCLUDED = re.compile(
    r"습식|파우치|처방|트릿|트리츠|간식|분유|샘플(?:러|팩)|체험팩|묶음|wet dog food|milk replacer", re.I
)


class AccessStopped(RuntimeError):
    """이 사이트의 추가 HTTP 요청을 중단해야 하는 응답."""


class CanonicalRedirect(ValueError):
    def __init__(self, url, response):
        super().__init__(f"HTTP {response.status_code} 리디렉션 생략: {url}")
        self.location = response.headers.get("Location", "")


def lowercase_escape_body(url):
    """Requests가 대문자로 정규화하는 퍼센트 표기를 그대로 전송."""
    try:
        result = subprocess.run(
            ["curl.exe", "--disable", "--silent", "--show-error", "--max-time", "30",
             "--path-as-is", "--user-agent", USER_AGENT, "--write-out", "\n%{http_code}", url],
            check=True, capture_output=True, timeout=35,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f"공식 표준 주소 요청 실패: {url}") from error
    body, status = result.stdout.rsplit(b"\n", 1)
    code = int(status)
    if code in {401, 403, 429}:
        raise AccessStopped(f"HTTP {code}: {url}")
    if code != 200:
        raise ValueError(f"HTTP {code}: {url}")
    return body


class StaticClient:
    def __init__(self, session, interval=5, pause=sleep):
        if not interval >= 1 or interval == float("inf"):
            raise ValueError("요청 간격은 유한한 1초 이상이어야 합니다.")
        self.session, self.interval, self.pause = session, interval, pause
        self.robots = RobotFileParser()
        body = self._request(f"{BASE}/robots.txt").decode("utf-8-sig")
        if not re.search(r"^\s*user-agent\s*:", body, re.I | re.M):
            raise AccessStopped("robots.txt에서 접근 규칙을 확인하지 못했습니다.")
        self.robots.parse(body.splitlines())
        self.rules, delay = parse_robots_rules(body)
        rate = self.robots.request_rate(USER_AGENT)
        rate_delay = rate.seconds / rate.requests if rate and rate.requests else 0
        self.interval = max(interval, delay or 0, self.robots.crawl_delay(USER_AGENT) or 0, rate_delay)

    def _request(self, url):
        response = self.session.get(url, headers={"User-Agent": USER_AGENT},
                                    timeout=30, allow_redirects=False)
        if response.status_code in {401, 403, 429}:
            raise AccessStopped(f"HTTP {response.status_code}: {url}")
        if 300 <= response.status_code < 400:
            raise CanonicalRedirect(url, response)
        response.raise_for_status()
        return response.content

    def get(self, url):
        address = urlsplit(url)
        if address.scheme != "https" or address.netloc != "www.royalcanin.com" or not address.path.startswith("/kr/"):
            raise ValueError(f"한국 공식 경로가 아닙니다: {url}")
        if not self.robots.can_fetch(USER_AGENT, url) or not is_allowed(url, self.rules):
            raise AccessStopped(f"robots.txt 접근 제한: {url}")
        self.pause(self.interval)
        try:
            return self._request(url)
        except CanonicalRedirect as error:
            # 의미가 같은 주소에 한해 서버가 반환한 퍼센트 이스케이프 대소문자를 유지한다.
            target = urljoin(url, error.location)
            normalized = re.sub(r"%[\da-fA-F]{2}", lambda match: match[0].upper(), target)
            if target == url or normalized != url or not RETAIL.fullmatch(address.path):
                raise
            if not self.robots.can_fetch(USER_AGENT, target) or not is_allowed(target, self.rules):
                raise AccessStopped(f"robots.txt 접근 제한: {target}") from error
            self.pause(self.interval)
            return lowercase_escape_body(target)


def sitemap_products(get, sitemap=SITEMAP):
    pending, visited, products = deque([sitemap]), set(), {}
    while pending:
        url = pending.popleft()
        if url in visited:
            continue
        visited.add(url)
        body = get(url)
        if body.startswith(b"\x1f\x8b"):
            body = gzip.decompress(body)
        root = ET.fromstring(body)
        kind = root.tag.rsplit("}", 1)[-1]
        if kind not in {"sitemapindex", "urlset"}:
            raise ValueError(f"사이트맵 XML 형식 오류: {url}")
        for entry in root:
            loc = entry.find("{*}loc")
            if loc is None or not loc.text:
                continue
            address = urlsplit(loc.text.strip())
            if address.scheme != "https" or address.netloc != "www.royalcanin.com":
                continue
            # 사이트맵의 소문자 퍼센트 인코딩을 공식 페이지의 표준 표기로 맞춘다.
            path = re.sub(r"%[\da-fA-F]{2}", lambda match: match[0].upper(), address.path)
            canonical = address._replace(path=path, query="", fragment="").geturl()
            if kind == "sitemapindex":
                if address.path.startswith("/kr/"):
                    pending.append(canonical)
            else:
                match = RETAIL.fullmatch(address.path)
                if match:
                    products.setdefault(match[1], canonical)
    return products


def detail(url, html, logs):
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    if heading is None or not heading.get_text(strip=True):
        return None, "상품명 확인 실패"
    name = heading.get_text(" ", strip=True)
    header = [name]
    for section in heading.find_all_next(["h2", "h3"], limit=4):
        label = section.get_text(" ", strip=True)
        if re.search(r"제품\s*상세|원료|등록성분|급여 가이드", label):
            break
        header.append(label)
    type_text = " ".join(header)
    if EXCLUDED.search(type_text):
        return None, "상품명 또는 유형에 제외 대상 표시"
    if not KIBBLE.search(type_text):
        return None, "공식 상품 머리말에서 건식 표기 미확인"
    key = RETAIL.fullmatch(urlsplit(url).path)[1]
    row = product(f"{BRAND}_{key}", "www.royalcanin.com", "Royal Canin", name, url)
    for stage, pattern in {
        "puppy": r"퍼피|puppy", "senior": r"시니어|노령견|senior|(?:에이징|어덜트)\s*\d+\+",
        "adult": r"어덜트|성견용|adult", "all": r"전연령|all life stages",
    }.items():
        if re.search(pattern, name, re.I):
            row["life_stage"] = stage
            record(row, logs, "life_stage", name, "official_html")
            break
    description = soup.select_one('meta[property="og:description"][content]')
    if description and description["content"].strip():
        row["description"] = description["content"].strip()
    body = soup.get_text(" ", strip=True)
    options = re.search(r"제공\s*중인\s*사이즈\s*(.*?)(?=적정\s*급여량|제품\s*상세정보|$)", body, re.S)
    size_text = options[1] if options else name
    sizes = list(dict.fromkeys(re.findall(rf"(?<![\w.])({SIZE})(?!\w)", size_text, re.I)))
    if sizes:
        row["sizes_raw"] = ", ".join(dict.fromkeys(sizes))
        if len(set(sizes)) == 1:
            value, unit = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(kg|g|㎏)", sizes[0], re.I).groups()
            row["weight_g"] = float(value) * (1 if unit.lower() == "g" else 1000)
            record(row, logs, "weight_g", sizes[0], "official_html", unit=unit)
    parse_sections(soup, row, logs)
    if not row.get("ingredients_raw"):
        return None, "원재료 구간 미확인"
    record(row, logs, "ingredients_raw", row["ingredients_raw"], "official_html")
    return row, ""


def recipe_key(row, logs):
    def normalized(value):
        return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).casefold())

    name = re.sub(rf"(?<![\w.]){SIZE}(?!\w)", "", row["product_name"], flags=re.I)
    name = re.sub(r"[()\[\]/,·-]", "", name)
    nutrients = tuple(sorted((item["field_name"], float(item["normalized_value"]), item["condition"])
                             for item in logs if item["original_unit"] == "%"
                             and item["normalized_value"] not in (None, "")))
    return normalized(name), normalized(row["ingredients_raw"]), nutrients


def collect_sitemap(get, previous=None, *, retry_review=False):
    rows, logs = ([], []) if previous is None else previous
    recipes = {
        recipe_key(row, [entry for entry in logs if entry["product_id"] == row["product_id"]]):
        row["product_id"] for row in rows
    }
    completed = {row["product_id"] for row in rows}
    for entry in logs:
        if entry["field_name"] == "__stop__":
            entry["field_name"] = "__previous_stop__"
        if entry["field_name"] == "__error__":
            entry["field_name"] = "__previous_error__"
        if entry["field_name"] == "__review__" and retry_review:
            entry["field_name"] = "__previous_review__"
        if entry["field_name"] in {"__excluded__", "__review__", "__duplicate__"}:
            completed.add(entry["product_id"])
    try:
        products = sitemap_products(get)
    except (AccessStopped, requests.RequestException, ValueError, ET.ParseError, OSError) as error:
        record({"product_id": ""}, logs, "__error__", SITEMAP, "sitemap", verified=False, note=str(error))
        return rows, logs
    record({"product_id": ""}, logs, "__scope__", len(products), "sitemap",
           note="한국 일반 반려견 상품 상세 후보")
    for key, url in products.items():
        marker = {"product_id": f"{BRAND}_{key}"}
        if marker["product_id"] in completed:
            continue
        fields = []
        try:
            row, reason = detail(url, get(url), fields)
        except AccessStopped as error:
            record(marker, logs, "__stop__", url, "official_html", verified=False, note=str(error))
            break
        except (requests.RequestException, ValueError, OSError) as error:
            record(marker, logs, "__error__", url, "official_html", verified=False, note=str(error))
            continue
        if row is None:
            status = "__excluded__" if reason.startswith("상품명 또는 유형") else "__review__"
            record(marker, logs, status, url, "official_html", verified=False, note=reason)
            continue
        fingerprint = recipe_key(row, fields)
        if fingerprint in recipes:
            record(marker, logs, "__duplicate__", url, "recipe_comparison",
                   note=f"동일 레시피: {recipes[fingerprint]}")
            continue
        recipes[fingerprint] = row["product_id"]
        rows.append(row)
        logs.extend(fields)
    return rows, logs


def crawl(interval, previous=None, *, retry_review=False):
    with requests.Session() as session:
        try:
            client = StaticClient(session, interval)
        except (AccessStopped, requests.RequestException, ValueError) as error:
            logs = []
            record({"product_id": ""}, logs, "__stop__", f"{BASE}/robots.txt",
                   "policy_review", verified=False, note=str(error))
            return [], logs
        return collect_sitemap(client.get, previous, retry_review=retry_review)


def load_partial(directory):
    with (directory / f"{BRAND}_raw.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = [{key: value for key, value in row.items() if value and key != "collected_at"}
                for row in csv.DictReader(handle)]
    with (directory / f"{BRAND}_collection_log.csv").open(encoding="utf-8-sig", newline="") as handle:
        logs = list(csv.DictReader(handle))
    return rows, logs


def collect(source_dir):
    source = notebook_output(source_dir, SOURCE, 2).split("===== 등록성분량 =====")[0]
    source = source.split("===== 사용한 원료의 명칭 =====", 1)[-1]
    sections = re.search(
        r"사용한 원료의 명칭\s*(.*?)\s*등록성분량\s*(.*?)(?=※|급여가이드|$)", source, re.S
    )
    if not sections:
        raise ValueError("셀 2의 원재료 및 등록성분 구간을 찾지 못했습니다.")
    ingredients, nutrition = (section.strip() for section in sections.groups())
    expected = notebook_output(source_dir, SOURCE, 3).split("\n", 1)[1].strip()
    if ingredients != expected:
        raise ValueError("원재료와 사전 검증 출력이 일치하지 않습니다.")
    row = product("royalcanin_3001", "www.royalcanin.com", "Royal Canin", "미니 어덜트",
                  URL, life_stage="adult", ingredients_raw=ingredients)
    logs = []
    record(row, logs, "ingredients_raw", ingredients, "notebook_saved_html",
           note="사이트테스트.ipynb 셀 2와 셀 3 대조")
    korean_percentages(row, logs, nutrition, "notebook_saved_html")
    if sum(item["original_unit"] == "%" for item in logs) != 7:
        raise ValueError("사전 확인한 등록성분 7개와 일치하지 않습니다.")
    record(row, logs, "__policy__", "", "policy_review", verified=False, note=POLICY)
    return [row], logs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-dir", type=Path, help="사전 테스트 노트북 폴더")
    source.add_argument("--live", action="store_true", help="한국 사이트맵부터 웹 요청 실행")
    parser.add_argument("--interval", type=float, default=5, help="요청 사이 최소 대기 초")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/interim/part_a")
    parser.add_argument("--resume-dir", type=Path, help="이전 부분 RAW와 로그 폴더")
    parser.add_argument("--retry-review", action="store_true", help="재개 시 이전 검토 후보도 다시 파싱")
    args = parser.parse_args()
    if args.resume_dir and not args.live:
        parser.error("--resume-dir은 --live 실행에 사용합니다.")
    previous = load_partial(args.resume_dir) if args.resume_dir else None
    if args.retry_review and not args.resume_dir:
        parser.error("--retry-review는 --resume-dir과 함께 사용합니다.")
    rows, logs = crawl(args.interval, previous, retry_review=args.retry_review) if args.live else collect(args.source_dir)
    scope = "한국 공식 Sitemap 및 상세 HTML" if args.live else "저장된 사전 자료 재처리"
    for path in save(BRAND, rows, logs, args.output_dir, allow_empty=args.live, scope=scope):
        print(path)
    print(f"RAW {len(rows)}종")
    errors = [entry for entry in logs if entry["field_name"] in {"__stop__", "__error__"}]
    for entry in errors:
        print(entry["note"])
    return 1 if args.live and (not rows or errors) else 0


if __name__ == "__main__":
    raise SystemExit(main())
