"""독창적 SEO 자동 생성 — 중복 콘텐츠 회피 엔진.

같은 유형(shopping/deal/…)의 빌더를 다수의 사용자가 만들어도 구글이 '동일 콘텐츠'로
인식해 색인에서 배제하지 않도록, **사이트 생성 시점**에 각 사이트의 고유 식별자(slug,
6자리 랜덤 해시 포함)를 시드로 결정적(deterministic)이되 사이트마다 완전히 다른
SEO 카피(타이틀·메타설명·히어로·소개·FAQ·키워드·USP)를 자동 생성한다.

- 결정적: 같은 slug → 항상 같은 카피(안정적 canonical/색인).
- 유일적: slug가 6-hex 랜덤을 포함 → 사이트마다 시드가 달라 카피가 서로 다름.
- 조합수: 각 슬롯 15~25개 × 다수 슬롯 → 사실상 무한(수십억) 조합.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from typing import Any

# ── 어휘 풀 ──
# 모르는 사실은 쓰지 않는다: 최저가·무료배송·할인·실사용 후기·판매량·검증 같은 말은
# 데이터로 뒷받침할 수 없고, 거짓이면 표시광고법 위반이 된다.
_ADJ = ["골라 담은", "차분히 정리한", "한눈에 보는", "취향으로 고른", "꾸준히 다듬는",
        "보기 쉽게 모은", "부담 없이 둘러보는", "하나씩 고른", "군더더기 없는", "알차게 담은",
        "종류별로 나눈", "가볍게 훑어보는", "주제별로 묶은", "새로 정리한", "편하게 고르는",
        "찾기 쉬운", "간결한", "깔끔한", "실용적인", "담백한"]
_BENEFIT = ["상품 모음", "가격 정보", "추천 상품", "새로 들어온 상품", "분류별 상품", "브랜드별 상품",
            "상품 비교", "구매처 안내", "상품 소개", "고른 상품"]
_ANGLE = ["취향대로 고르는", "비교하며 고르는", "시간을 아껴 주는", "천천히 둘러보는",
          "고르는 재미가 있는", "자주 들르고 싶은", "가격을 먼저 보여 주는", "필요한 것만 담은",
          "분류가 잘 된", "처음 와도 쉬운", "한곳에서 살펴보는", "이것저것 견줘 보는"]
_AUDIENCE = ["선물을 고르는 분", "처음 사는 분", "가격을 견주는 분", "바쁜 분", "취향이 뚜렷한 분",
             "새 상품이 궁금한 분", "꼼꼼히 고르는 분", "가볍게 둘러보는 분"]
_KIND_WORD = {
    "shopping": "쇼핑몰", "deal": "특가 매장", "ranking": "추천 순위", "boutique": "셀렉트샵",
    "search": "상품 검색", "directory": "가격비교", "coupon": "혜택 모음", "blog": "상품 블로그",
    "article": "매거진", "enterprise": "브랜드몰", "general": "링크 모음", "mixed": "종합 허브",
    "google_ads": "상품 안내",
}
_KIND_VERB = {
    "shopping": "둘러보세요", "deal": "가격을 확인하세요", "ranking": "순위로 살펴보세요",
    "boutique": "만나보세요", "search": "찾아보세요", "directory": "비교해 보세요",
    "coupon": "확인해 보세요", "blog": "읽어보세요", "article": "읽어보세요",
    "enterprise": "만나보세요", "general": "둘러보세요", "mixed": "둘러보세요",
    "google_ads": "확인해 보세요",
}

_TITLE_PAT = [
    "{title} · {adj} {kw}", "{kw} — {title}", "{title} | {adj} {kindw}",
    "{title} · {angle} {kindw}", "{adj} {kw}, {title}", "{title} — {year} {kindw}",
    "{title}: {adj} {kw}",
]
_DESC_PAT = [
    "{angle} {kindw} {title}. {adj} {kw}, {kw2}까지 한곳에서 {verb}.",
    "{title}에 {adj} {kw}, {kw2}이(가) 있습니다. {audience}께 맞춰 정리했으니 {verb}.",
    "{adj} {kw}부터 {kw2}까지 {title}에서 {verb}. {angle} {kindw}입니다.",
    "{audience}을 위한 {title}. {kw}, {kw2}을(를) {angle} 방식으로 담았습니다.",
    "{title} — {angle} {kindw}. {adj} {kw}, {kw2} 순서로 {verb}.",
]
_HERO_TITLE_PAT = [
    "{adj} {kw}", "{angle} {kindw}", "{title}의 {kw}", "{adj} {kindw}, {title}",
    "{title}에서 고른 것들", "{audience}을 위한 {kindw}",
]
_HERO_SUB_PAT = [
    "{adj} {kw}, {kw2}까지 한곳에 모았습니다.", "{audience}을 위해 정리했습니다. 천천히 {verb}.",
    "{angle} {kindw}입니다.", "마음에 드는 상품을 누르면 판매처로 이어집니다.",
    "{kw}, {kw2} 순서로 {verb}.",
]
_ABOUT_PAT = [
    "{title}은(는) {angle} {kindw}입니다. {adj} {kw}, {kw2}을(를) 담았고, 가격은 판매처 정보를 정기적으로 확인해 표시합니다.",
    "{title}은(는) {audience}을 위해 {kw}을(를) 정리한 {kindw}입니다. 상품을 누르면 판매처로 이동하며 결제는 판매처에서 이뤄집니다.",
    "{adj} {kw}, {kw2}을(를) 한곳에서 볼 수 있는 {kindw}입니다. {title}은(는) 판매를 직접 하지 않고 상품과 판매처를 소개합니다.",
]
_USP_POOL = [
    "{angle} 구성", "{kw} 정리", "판매처로 바로 이동", "분류별 보기", "정기적으로 갱신하는 가격 정보",
    "휴대폰에서도 편한 화면",
]
_FAQ_POOL = [
    ("{title}은(는) 어떤 곳인가요?", "{title}은(는) {angle} {kindw}입니다. {adj} {kw}, {kw2}을(를) 소개합니다."),
    ("가격 정보는 언제 것인가요?",
     "판매처 데이터를 정기적으로 수집해 표시합니다. 실제 가격은 판매처에서 다를 수 있으니 결제 전에 확인해 주세요."),
    ("상품은 어떻게 고르나요?", "{title} 운영자가 정한 분류와 조건에 맞는 상품을 진열합니다."),
    ("구매는 어디서 하나요?",
     "상품을 누르면 판매처로 이동하고, 주문과 결제는 판매처에서 합니다. 링크는 제휴 링크이며 구매하면 운영자가 수수료를 받을 수 있습니다."),
    ("배송이나 환불은 어디에 문의하나요?", "주문을 받은 판매처에 문의해 주세요. {title}은(는) 직접 판매하지 않습니다."),
    ("휴대폰에서도 볼 수 있나요?", "네, 휴대폰과 PC 화면에 맞춰 보입니다."),
]


_JOSA = {"은(는)": ("은", "는"), "이(가)": ("이", "가"), "을(를)": ("을", "를")}


def _josa(text: str) -> str:
    """'정보을(를)' → '정보를' — 앞 글자 받침에 맞춘다. 한글이 아니면 받침 없는 쪽."""
    def pick(m: re.Match[str]) -> str:
        code = ord(m[1]) - 0xAC00
        has_final = 0 <= code < 11172 and code % 28 != 0
        return m[1] + _JOSA[m[2]][0 if has_final else 1]
    return re.sub(r"(.)(은\(는\)|이\(가\)|을\(를\))", pick, text)


def _rng(seed: str) -> random.Random:
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return random.Random(int(h[:16], 16))


def generate_profile(seed: str, title: str, kind: str, *, year: int = 2026) -> dict[str, Any]:
    """slug 등 고유 시드로 사이트별 독창적 SEO 카피 생성(결정적)."""
    r = _rng(seed)
    adj, adj2 = r.sample(_ADJ, 2)
    kw, kw2 = r.sample(_BENEFIT, 2)
    angle = r.choice(_ANGLE)
    audience = r.choice(_AUDIENCE)
    kindw = _KIND_WORD.get(kind, "링크 포탈")
    verb = _KIND_VERB.get(kind, "둘러보세요")
    ctx = {"title": title, "adj": adj, "adj2": adj2, "kw": kw, "kw2": kw2,
           "angle": angle, "audience": audience, "kindw": kindw, "verb": verb, "year": year}

    def fmt(pat: str) -> str:
        return _josa(pat.format(**ctx))

    seo_title = fmt(r.choice(_TITLE_PAT))[:60]
    seo_desc = fmt(r.choice(_DESC_PAT))[:158]
    hero_title = fmt(r.choice(_HERO_TITLE_PAT))
    hero_sub = fmt(r.choice(_HERO_SUB_PAT))
    about = fmt(r.choice(_ABOUT_PAT))
    usps = [fmt(p) for p in r.sample(_USP_POOL, 3)]
    faq = [(fmt(q), fmt(a)) for q, a in r.sample(_FAQ_POOL, 3)]
    # 키워드
    kws = [title, kw, kw2, kindw, angle.replace(" ", ""), audience, adj]
    r.shuffle(kws)

    return {
        "seo_auto": "1", "seo_seed": seed,
        "seo_title": seo_title, "seo_description": seo_desc,
        "hero_title": hero_title, "hero_subtitle": hero_sub,
        "about": about, "keywords": ", ".join(dict.fromkeys(kws)),
        "usp_json": json.dumps(usps, ensure_ascii=False),
        "faq_json": json.dumps(faq, ensure_ascii=False),
    }


def merge_into_config(existing: dict | None, generated: dict) -> dict:
    """기존 config를 보존하며 자동 SEO를 병합(사용자 수정값 우선)."""
    cfg = dict(existing or {})
    for k, v in generated.items():
        if not str(cfg.get(k, "")).strip():   # 사용자가 이미 채운 값은 덮지 않음
            cfg[k] = v
    return cfg
