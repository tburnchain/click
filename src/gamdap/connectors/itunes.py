"""Apple iTunes Search 커넥터(키리스) — 실제 라이브 상품 데이터 추출.

소스: https://itunes.apple.com/search (Apple 공개 검색 API, 인증 불필요).
전 세계 실제 앱·음악·영화·전자책을 실가격·평점·아트워크·스토어링크와 함께 반환한다.
→ 앱(app_install)·디지털(digital_product) 오퍼 유형의 '진짜' 데이터 원천.

수수료: Apple 제휴(Performance Partners)는 음악·영화·도서 같은 콘텐츠만 대상이다.
앱은 2018년에 제외되었으므로 앱에는 수수료율을 붙이지 않는다(붙이면 수익이 부풀려진다).
운영에서 회원이 자신의 Apple 제휴 토큰을 연결하면 landing_url 에 제휴 파라미터가 주입된다.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from gamdap.connectors.base import BaseConnector, FetchResult, RateLimit, TermsPolicy
from gamdap.domain.enums import BillingType, CommissionKind, DataSource, OfferType, StockStatus
from gamdap.domain.schemas import RawOffer
from gamdap.logging import get_logger
from gamdap.members.labels import is_adult

log = get_logger("connector.itunes")

_BASE = "https://itunes.apple.com"
_COUNTRY = "KR"
_AFFILIATE_RATE = Decimal("0.07")  # 유료 콘텐츠 대표 수수료율(앱 제외)
_INTERVAL_SEC = 3.1                # Apple 권고 한도 분당 20회
_LOOKUP_BATCH = 150
_MAX_CONSECUTIVE_FAILURES = 3

# (검색어, media, offer_type) — 키워드 미지정 시 광범위 실카탈로그 수집.
# media 유형을 교차 배치해 앱·음악·영화·전자책이 고르게 수집되도록 한다.
_DEFAULT_QUERIES: list[tuple[str, str, str]] = [
    # ── software / 앱 (app_install) ──
    ("productivity", "software", "app_install"), ("finance", "software", "app_install"),
    ("health fitness", "software", "app_install"), ("photo video", "software", "app_install"),
    ("games", "software", "app_install"), ("shopping", "software", "app_install"),
    ("education", "software", "app_install"), ("travel", "software", "app_install"),
    ("music", "software", "app_install"), ("social networking", "software", "app_install"),
    ("business", "software", "app_install"), ("food drink", "software", "app_install"),
    ("weather", "software", "app_install"), ("news", "software", "app_install"),
    ("utilities", "software", "app_install"), ("lifestyle", "software", "app_install"),
    ("navigation", "software", "app_install"), ("medical", "software", "app_install"),
    ("sports", "software", "app_install"), ("entertainment", "software", "app_install"),
    ("developer tools", "software", "app_install"), ("book reader", "software", "app_install"),
    # ── music (digital_product) ──
    ("k-pop", "music", "digital_product"), ("pop", "music", "digital_product"),
    ("hip hop", "music", "digital_product"), ("classical", "music", "digital_product"),
    ("jazz", "music", "digital_product"), ("rock", "music", "digital_product"),
    ("r&b soul", "music", "digital_product"), ("electronic", "music", "digital_product"),
    ("country", "music", "digital_product"), ("indie", "music", "digital_product"),
    ("k-drama ost", "music", "digital_product"), ("dance", "music", "digital_product"),
    # ── movie (digital_product) ──
    ("action", "movie", "digital_product"), ("animation", "movie", "digital_product"),
    ("drama", "movie", "digital_product"), ("comedy", "movie", "digital_product"),
    ("thriller", "movie", "digital_product"), ("sci-fi", "movie", "digital_product"),
    ("documentary", "movie", "digital_product"), ("romance", "movie", "digital_product"),
    # ── ebook (digital_product) ──
    ("business", "ebook", "digital_product"), ("self improvement", "ebook", "digital_product"),
    ("productivity", "ebook", "digital_product"), ("fantasy", "ebook", "digital_product"),
    ("mystery", "ebook", "digital_product"), ("cooking", "ebook", "digital_product"),
    ("history", "ebook", "digital_product"), ("science", "ebook", "digital_product"),
    # ── podcast / audiobook (digital_product) ──
    ("technology", "podcast", "digital_product"), ("investing", "podcast", "digital_product"),
    ("english learning", "podcast", "digital_product"), ("bestseller", "audiobook", "digital_product"),
    ("motivation", "audiobook", "digital_product"),
]
_PER_QUERY = 60  # 쿼리당 상한(iTunes 최대 200) — 실카탈로그 폭 확대


def _dec(v: object) -> Decimal | None:
    if v is None:
        return None
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None
    return d if d >= 0 else None  # iTunes 는 -1.0 을 '가격없음'으로 사용


class ITunesConnector(BaseConnector):
    code = "apple_media"
    adapter = "itunes"

    def __init__(self, country: str | None = None, client: httpx.Client | None = None,
                 interval: float = _INTERVAL_SEC, lookup_ids: list[str] | None = None) -> None:
        self.country = (country or _COUNTRY).upper()
        self._client = client or httpx.Client(timeout=20.0)
        self._interval = interval
        self._last_call = 0.0
        self.lookup_ids = lookup_ids   # 지정하면 검색 대신 이 번호들이 아직 팔리는지 확인한다

    @property
    def suffix(self) -> str:
        """한국 스토어가 원본이고 나머지 나라는 번호 뒤에 나라를 붙여 구분한다."""
        return "" if self.country == _COUNTRY else f"-{self.country}"

    def rate_limit(self) -> RateLimit:
        return RateLimit(requests_per_minute=20, burst=5)

    def terms_policy(self) -> TermsPolicy:
        return TermsPolicy(scraping_allowed=False, official_api_only=True,
                           deeplink_required=True, notes="Apple 공개 검색 API(인증 불필요, 링크 기반).")

    @staticmethod
    def parse_results(payload: dict, offer_type: str | None, fetched_at: datetime,
                      suffix: str = "", ranked: bool = True) -> list[RawOffer]:
        results = (payload or {}).get("results") or []
        offers: list[RawOffer] = []
        for i, p in enumerate(results):
            ext = p.get("trackId") or p.get("collectionId")
            url = p.get("trackViewUrl") or p.get("collectionViewUrl")
            title = p.get("trackName") or p.get("collectionName")
            if not ext or not url or not title or is_adult(p.get("primaryGenreName")):
                continue
            art = (p.get("artworkUrl100") or p.get("artworkUrl60") or "")
            art = art.replace("100x100bb", "512x512bb").replace("60x60bb", "512x512bb") or None
            price = _dec(p.get("price"))
            if price is None:
                price = _dec(p.get("trackPrice")) or _dec(p.get("collectionPrice"))
            is_app = "software" in f"{p.get('kind') or ''}{p.get('wrapperType') or ''}"
            otype = offer_type or ("app_install" if is_app else "digital_product")
            rate = _AFFILIATE_RATE if price and price > 0 and otype != "app_install" else None
            offers.append(RawOffer(
                network_code="apple_media",
                external_product_id=f"{ext}{suffix}",
                title=str(title),
                landing_url=url,
                thumbnail_url=art,
                offer_type=OfferType(otype),
                price_amount=price,
                price_currency=p.get("currency"),
                billing_type=BillingType.CPS,
                commission_kind=CommissionKind.PERCENT if rate is not None else None,
                commission_rate=rate,
                commission_currency=p.get("currency") if rate is not None else None,
                stock_status=StockStatus.DIGITAL_UNLIMITED,
                native_rank=i + 1 if ranked else None,
                native_metric={"rating": p.get("averageUserRating"),
                               "rating_count": p.get("userRatingCount"),
                               "seller": p.get("sellerName") or p.get("artistName"),
                               "genre": p.get("primaryGenreName"), "source": "itunes"},
                raw_category=p.get("primaryGenreName"),
                data_source=DataSource.FEED,
                fetched_at=fetched_at,
            ))
        return offers

    @retry(retry=retry_if_exception_type(httpx.HTTPError),
           wait=wait_exponential(multiplier=8, min=8, max=60),
           stop=stop_after_attempt(3), reraise=True)
    def _get(self, path: str, params: dict) -> httpx.Response:
        wait = self._last_call + self._interval - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        resp = self._client.get(_BASE + path, params={**params, "country": self.country})
        if resp.status_code in (403, 429) or resp.status_code >= 500:
            resp.raise_for_status()
        return resp

    def _search(self, term: str, media: str, limit: int) -> httpx.Response:
        return self._get("/search", {"term": term, "media": media, "limit": min(limit, 200)})

    @staticmethod
    def _json(resp: httpx.Response) -> dict:
        ctype = resp.headers.get("content-type", "")
        return resp.json() if ctype.startswith(("text/", "application")) else {}

    def _verify(self, ids: list[str]) -> Iterator[FetchResult]:
        """이미 가진 상품이 아직 팔리는지 번호로 확인한다. 응답에 없으면 '못 본 것'으로 남는다."""
        for i in range(0, len(ids), _LOOKUP_BATCH):
            batch = ids[i:i + _LOOKUP_BATCH]
            req = {"lookup": len(batch), "country": self.country}
            try:
                resp = self._get("/lookup", {"id": ",".join(batch)})
                body = self._json(resp)
            except (httpx.HTTPError, ValueError) as exc:
                yield FetchResult(raw_request=req, error=f"lookup {i}: {type(exc).__name__}")
                continue
            yield FetchResult(
                offers=self.parse_results(body, None, datetime.now(UTC), self.suffix, ranked=False),
                raw_request=req, raw_response=None, http_status=resp.status_code)

    def fetch_offers(self, *, keyword=None, category=None, limit=200, since=None
                     ) -> Iterator[FetchResult]:
        if self.lookup_ids is not None:
            yield from self._verify(self.lookup_ids)
            return
        if keyword:
            resp = self._search(keyword, category or "software", min(limit, 200))
            body = self._json(resp)
            otype = "app_install" if (category or "software") == "software" else "digital_product"
            yield FetchResult(
                offers=self.parse_results(body, otype, datetime.now(UTC), self.suffix),
                raw_request={"term": keyword, "media": category or "software"},
                raw_response=body, http_status=resp.status_code, cost_usd=0.0,
            )
            return

        remaining = max(1, limit)
        failures = 0
        for term, media, otype in _DEFAULT_QUERIES:
            if remaining <= 0:
                break
            page = min(remaining, _PER_QUERY)
            # 검색어 하나가 막혀도 나머지는 계속한다. 연달아 막히면 차단된 것이므로 물러난다.
            try:
                resp = self._search(term, media, page)
                body = self._json(resp)
            except (httpx.HTTPError, ValueError) as exc:
                failures += 1
                yield FetchResult(raw_request={"term": term, "media": media},
                                  error=f"{media}/{term}: {type(exc).__name__}")
                if failures >= _MAX_CONSECUTIVE_FAILURES:
                    return
                continue
            failures = 0
            offers = self.parse_results(body, otype, datetime.now(UTC), self.suffix)
            yield FetchResult(
                offers=offers, raw_request={"term": term, "media": media},
                raw_response=body, http_status=resp.status_code, cost_usd=0.0,
            )
            remaining -= len(offers)

    def health(self) -> bool:
        try:
            return next(self.fetch_offers(keyword="music", category="software", limit=1)).http_status == 200
        except Exception as exc:  # noqa: BLE001
            log.warning("itunes.health_failed", error=str(exc))
            return False
