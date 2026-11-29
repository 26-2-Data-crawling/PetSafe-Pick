"""네츄럴코어 상세 라벨의 지정 영역만 PaddleOCR로 처리."""

from hashlib import sha256
from io import BytesIO
from time import sleep
from urllib.parse import urlsplit

from PIL import Image


def download_image(url, directory, *, policies=None):
    import requests

    from part_a_fetch import AccessStopped, USER_AGENT, response_text
    from site_test import is_allowed, parse_robots_rules

    address = urlsplit(url)
    if address.scheme != "https" or address.netloc not in {
        "naturalcore.co.kr", "shop-phinf.pstatic.net"
    }:
        raise ValueError("검토한 네츄럴코어 상세 이미지 호스트가 아닙니다.")
    path = directory / (sha256(url.encode()).hexdigest() + ".img")
    if path.is_file():
        return path
    policies = {} if policies is None else policies
    with requests.Session() as session:
        session.headers["User-Agent"] = USER_AGENT
        if address.netloc not in policies:
            policy = session.get(f"https://{address.netloc}/robots.txt", timeout=20, allow_redirects=False)
            if policy.status_code == 404:
                # RFC 9309 §2.3.1.3: 파일이 없는 경우 적용할 robots 규칙이 없다.
                policies[address.netloc] = [], None
            else:
                body = response_text(policy)
                if not any(line.lstrip().lower().startswith("user-agent:") for line in body.splitlines()):
                    raise AccessStopped("이미지 호스트 robots.txt 규칙을 확인할 수 없습니다.")
                policies[address.netloc] = parse_robots_rules(body)
        rules, delay = policies[address.netloc]
        if not is_allowed(url, rules):
            raise AccessStopped(f"이미지 robots.txt 제한: {url}")
        sleep(max(5, delay or 0))
        with session.get(url, timeout=30, stream=True, allow_redirects=False) as response:
            if response.status_code in {401, 403, 429} or response.is_redirect:
                raise AccessStopped(f"이미지 HTTP {response.status_code}. 요청 중단.")
            response.raise_for_status()
            if not response.headers.get("Content-Type", "").lower().startswith("image/"):
                raise ValueError("이미지 응답 형식이 아닙니다.")
            data = bytearray()
            for chunk in response.iter_content(64 * 1024):
                data.extend(chunk)
                if len(data) > 30 * 1024 * 1024:
                    raise ValueError("상세 이미지가 30 MiB를 초과합니다.")
    with Image.open(BytesIO(data)) as image:
        image.verify()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)
    return path


class LabelOCR:
    def __init__(self):
        self.models = {}

    def read(self, image_path, crop, language):
        import numpy as np

        if language not in {"korean", "en"}:
            raise ValueError(f"지원하지 않는 OCR 언어: {language}")
        try:
            left, top, right, bottom = (float(value) for value in crop.split(","))
        except ValueError as error:
            raise ValueError("크롭 좌표는 left,top,right,bottom의 상대 비율 4개가 필요합니다.") from error
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ValueError("크롭 좌표 범위가 잘못됐습니다.")
        with Image.open(image_path) as image:
            image.verify()
        with Image.open(image_path) as image:
            box = (round(left * image.width), round(top * image.height),
                   round(right * image.width), round(bottom * image.height))
            if box[0] == box[2] or box[1] == box[3]:
                raise ValueError("크롭 영역이 1픽셀보다 작습니다.")
            pixels = np.ascontiguousarray(np.asarray(image.crop(box).convert("RGB"))[:, :, ::-1])
        if language not in self.models:
            from paddleocr import PaddleOCR

            self.models[language] = PaddleOCR(
                lang=language, ocr_version="PP-OCRv5", device="cpu", enable_mkldnn=False,
                use_doc_orientation_classify=False, use_doc_unwarping=False,
                use_textline_orientation=False,
            )
        return "\n".join(text for result in self.models[language].predict(pixels)
                         for text in result["rec_texts"])
