"""나가는 제휴 링크 — '누구 수익인가'와 '어느 클릭인가'를 네트워크 규격대로 심는다.

네트워크마다 수익 귀속에 쓰는 자리가 다르다. 이름이 비슷한 subId 류는 '메모'일 뿐이라
거기에 회원 코드를 넣어도 수수료는 회원에게 가지 않는다. 그래서 규격을 표로 못박는다.

  identity : 수수료를 받을 계정이 들어가는 자리
  click    : 클릭 번호를 돌려받는 자리(없으면 전환을 클릭과 연결할 수 없다)

payout_mode
  direct    : 회원 코드로 나감 → 네트워크가 회원에게 직접 지급. 우리는 정산하지 않는다.
  consigned : 플랫폼 코드로 나감 → 우리가 받아 계약대로 나눈다.
  none      : 귀속 코드가 없음 → 아무도 수수료를 받지 못한다(화면에서 알려준다).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from gamdap.config import get_settings

_CODE_RE = re.compile(r"^[A-Za-z0-9_.\-]{2,64}$")


@dataclass(frozen=True)
class LinkSpec:
    identity: str | None             # 회원이 입력하는 값의 이름
    label: str
    example: str
    how: str                         # 회원에게 보여줄 안내
    aliases: tuple[str, ...] = ()
    click: str | None = None


SPECS: dict[str, LinkSpec] = {
    "coupang_partners": LinkSpec(
        "lptag", "파트너스 ID", "AF1234567", "쿠팡 파트너스 화면 오른쪽 위에 보이는 AF로 시작하는 번호",
        click="subId"),
    "amazon_assoc": LinkSpec(
        "tag", "스토어 ID", "mystore-20", "아마존 어소시에이트의 스토어 ID(끝이 -20, -22 등)",
        aliases=("partner_tag", "associate_tag")),
    "cj_affiliate": LinkSpec(
        "pid", "웹사이트 ID(PID)", "1234567", "CJ 계정의 Website ID 숫자",
        aliases=("website_id",), click="sid"),
    "clickbank": LinkSpec(
        "affiliate", "닉네임", "mynick", "클릭뱅크 계정 닉네임", aliases=("nickname", "hopid"),
        click="tid"),
    "apple_media": LinkSpec(
        "at", "제휴 토큰", "1000lABC", "Apple 퍼포먼스 파트너 토큰(승인된 파트너만 발급)"),
    "travelpayouts": LinkSpec(
        "marker", "파트너 ID(마커)", "123456", "Travelpayouts 프로필의 파트너 ID 숫자"),
    # Impact 는 광고주별로 회원 전용 링크가 따로 발급된다 → 코드만 바꿔 끼울 수 없다.
    "impact": LinkSpec(None, "", "", "Impact는 광고주마다 전용 링크가 따로 발급되어 코드만으로 연결할 수 없습니다",
                       click="subId1"),
}


@dataclass(frozen=True)
class Outbound:
    url: str
    mode: str                        # direct | consigned | none
    tracked: bool                    # 클릭 번호가 실렸는가


def _set_query(url: str, **kv: str) -> str:
    parts = urlparse(url)
    q = dict(parse_qsl(parts.query, keep_blank_values=True))
    q.update(kv)
    return urlunparse(parts._replace(query=urlencode(q)))


def _query(url: str) -> dict[str, str]:
    return dict(parse_qsl(urlparse(url).query))


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _host_in(url: str, domain: str) -> bool:
    h = _host(url)
    return h == domain or h.endswith("." + domain)


def member_code(network_code: str, tracking: dict | None) -> str | None:
    """회원이 저장한 값에서 수익 귀속 코드만 꺼낸다. 형식이 틀리면 없는 것으로 본다."""
    spec = SPECS.get(network_code)
    if not spec or not spec.identity or not tracking:
        return None
    for key in (spec.identity, *spec.aliases):
        v = str(tracking.get(key) or "").strip()
        if v:
            return v if _CODE_RE.match(v) else None
    return None


def validate_tracking(network_code: str, tracking: dict) -> dict:
    """저장 전 검사. 통과하면 규격 이름으로 정리된 dict."""
    spec = SPECS.get(network_code)
    if spec is None:
        raise ValueError("아직 연결을 지원하지 않는 네트워크입니다")
    if spec.identity is None:
        raise ValueError(spec.how)
    code = member_code(network_code, tracking)
    if not code:
        raise ValueError(f"{spec.label}을(를) 확인해 주세요. 예: {spec.example}")
    return {spec.identity: code}


def _platform_code(network_code: str) -> str | None:
    s = get_settings()
    return {
        "travelpayouts": s.travelpayouts_marker,
        "amazon_assoc": s.amazon_partner_tag,
        "apple_media": s.apple_affiliate_token,
    }.get(network_code, "") or None


_CJ_CLICK = re.compile(r"/click-\d+-")
_CJ_DEEP = re.compile(r"/links/\d+/")


def _with_identity(url: str, network_code: str, code: str) -> str | None:
    """수익 귀속 코드를 심은 URL. 이 주소 모양에 심을 수 없으면 None."""
    if network_code == "coupang_partners":
        # 파트너스 추적 주소(link.coupang.com)에서만 lptag 가 효력을 갖는다
        return _set_query(url, lptag=code) if _host_in(url, "link.coupang.com") else None
    if network_code == "amazon_assoc":
        return _set_query(url, tag=code) if ".amazon." in f".{_host(url)}" else None
    if network_code == "cj_affiliate":
        if _CJ_CLICK.search(url):
            return _CJ_CLICK.sub(f"/click-{code}-", url, count=1)
        if _CJ_DEEP.search(url):
            return _CJ_DEEP.sub(f"/links/{code}/", url, count=1)
        return None
    if network_code == "clickbank":
        return _set_query(url, affiliate=code) if _host_in(url, "hop.clickbank.net") else None
    if network_code == "apple_media":
        return _set_query(url, at=code) if _host_in(url, "apple.com") else None
    if network_code == "travelpayouts":
        return _set_query(url, marker=code) if _host_in(url, "aviasales.com") else None
    return None


def _embedded_identity(url: str, network_code: str) -> bool:
    """플랫폼 API 키로 받은 주소에는 플랫폼 계정이 이미 들어 있다."""
    q = _query(url)
    if network_code == "coupang_partners":
        return bool(q.get("lptag")) and _host_in(url, "link.coupang.com")
    if network_code == "cj_affiliate":
        return bool(_CJ_CLICK.search(url) or _CJ_DEEP.search(url))
    if network_code == "impact":
        return not _host_in(url, "impact.com")
    key = {"amazon_assoc": "tag", "clickbank": "affiliate", "apple_media": "at",
           "travelpayouts": "marker"}.get(network_code)
    return bool(key and q.get(key))


def build_outbound(landing_url: str, network_code: str, *, tracking: dict | None = None,
                   click_token: str | None = None, click_param: str | None = None,
                   site_id: int | None = None) -> Outbound:
    """방문자를 보낼 최종 주소를 만든다. 순수 함수(설정만 읽는다)."""
    url, mode = landing_url, "none"
    code = member_code(network_code, tracking)
    if code:
        applied = _with_identity(url, network_code, code)
        if applied:
            url, mode = applied, "direct"
    if mode == "none":
        own = _platform_code(network_code)
        applied = _with_identity(url, network_code, own) if own else None
        if applied:
            url, mode = applied, "consigned"
        elif _embedded_identity(url, network_code):
            mode = "consigned"

    tracked = False
    if mode != "none" and click_token:
        spec = SPECS.get(network_code)
        if network_code == "travelpayouts":
            # 규격: marker=파트너ID.SubID (한 칸에 함께 들어간다)
            marker = _query(url).get("marker", "").split(".")[0]
            url, tracked = _set_query(url, marker=f"{marker}.{click_token}"), True
        elif network_code == "apple_media":
            # Apple 은 클릭 단위 식별자를 금지한다 → 가게 단위 캠페인 이름까지만
            if site_id:
                url = _set_query(url, ct=f"site{site_id}")
        else:
            param = click_param or (spec.click if spec else None)
            if param:
                url, tracked = _set_query(url, **{param: click_token}), True
    return Outbound(url=url, mode=mode, tracked=tracked)


def connectable() -> list[dict]:
    """회원 화면의 연결 양식 정의."""
    return [{"network_code": code, "key": s.identity, "label": s.label, "example": s.example,
             "how": s.how, "supported": s.identity is not None} for code, s in SPECS.items()]
