"""검토한 상품 URL의 공개 HTML을 로컬 캐시에 저장."""

from contextlib import contextmanager
from time import sleep
from urllib.parse import unquote
from urllib.robotparser import RobotFileParser

import requests

from part_a_common import DOMAINS, validate_url
from site_test import is_allowed, parse_robots_rules

USER_AGENT = "PetSafePick"
MIN_DELAY = 5


class AccessStopped(RuntimeError):
    """정책 또는 HTTP 접근 제한으로 같은 사이트 요청을 중단."""


def response_text(response):
    if response.status_code in {401, 403, 429} or response.is_redirect:
        raise AccessStopped(f"HTTP {response.status_code}. 해당 사이트 요청 중단.")
    response.raise_for_status()
    return response.text


@contextmanager
def fetcher(brand, *, chromium=False, nowfresh_locale="en-us"):
    if brand == "royalcanin":
        raise AccessStopped("Mars 이용약관의 자동 접근 제한. 승인된 로컬 HTML을 사용하세요.")
    host = DOMAINS[brand]
    with requests.Session() as session:
        session.headers["User-Agent"] = USER_AGENT
        robots = RobotFileParser()
        response = session.get(f"https://{host}/robots.txt", timeout=20, allow_redirects=False)
        body = response_text(response)
        if not any(line.lower().startswith("user-agent:") for line in body.splitlines()):
            raise AccessStopped("robots.txt 규칙을 확인할 수 없습니다.")
        robots.parse(body.splitlines())
        rules, wildcard_delay = parse_robots_rules(body)
        delay = max(MIN_DELAY, robots.crawl_delay(USER_AGENT) or 0, wildcard_delay or 0)
        rate = robots.request_rate(USER_AGENT)
        if rate and rate.requests:
            delay = max(delay, rate.seconds / rate.requests)

        def check(url):
            validate_url(brand, url, nowfresh_locale=nowfresh_locale)
            if not robots.can_fetch(USER_AGENT, url) or not is_allowed(url, rules):
                raise AccessStopped(f"robots.txt 제한: {url}")
            sleep(delay)

        def get(url):
            check(url)
            response = session.get(url, timeout=30, allow_redirects=False)
            if response.encoding in (None, "ISO-8859-1"):
                response.encoding = "utf-8"
            return response_text(response)

        if not chromium:
            yield get
            return

        from playwright.sync_api import Error, sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(user_agent=USER_AGENT, service_workers="block")

                def get_chromium(url):
                    check(url)
                    redirected = False

                    def document_only(route):
                        nonlocal redirected
                        request = route.request
                        if request.resource_type == "document" and not request.redirected_from and (
                            unquote(request.url) == unquote(url)
                        ):
                            route.continue_()
                        else:
                            redirected = redirected or request.resource_type == "document"
                            route.abort()

                    page.route("**/*", document_only)
                    try:
                        response = page.goto(url, timeout=30_000, wait_until="domcontentloaded")
                    except Error as error:
                        if redirected:
                            raise AccessStopped("상세 URL이 변경되었습니다. 해당 사이트 요청 중단.") from error
                        raise RuntimeError(str(error)) from error
                    finally:
                        page.unroute("**/*", document_only)
                    if response is None or unquote(response.url) != unquote(url):
                        raise AccessStopped("상세 URL이 변경되었습니다. 해당 사이트 요청 중단.")
                    if response.status in {401, 403, 429} or 300 <= response.status < 400:
                        raise AccessStopped(f"HTTP {response.status}. 해당 사이트 요청 중단.")
                    if not response.ok:
                        raise RuntimeError(f"HTTP {response.status}: {url}")
                    return response.text()

                yield get_chromium
            finally:
                browser.close()
