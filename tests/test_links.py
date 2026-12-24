"""나가는 링크 — 수익 귀속 코드가 네트워크 규격대로 들어가는가."""

import pytest

from gamdap.members.links import build_outbound, member_code, validate_tracking

TOKEN = "tb" + "a" * 32


def test_member_code_goes_to_identity_slot_not_subid():
    out = build_outbound("https://link.coupang.com/re/AFFSDP?lptag=AF0000001&pageKey=9",
                         "coupang_partners", tracking={"lptag": "AF7654321"}, click_token=TOKEN)
    assert "lptag=AF7654321" in out.url and "AF0000001" not in out.url
    assert f"subId={TOKEN}" in out.url and out.mode == "direct" and out.tracked


def test_platform_link_without_member_code_is_consigned():
    out = build_outbound("https://link.coupang.com/re/AFFSDP?lptag=AF0000001&pageKey=9",
                         "coupang_partners", click_token=TOKEN)
    assert out.mode == "consigned" and "lptag=AF0000001" in out.url


def test_plain_shop_link_earns_nobody_and_says_so():
    out = build_outbound("https://www.coupang.com/vp/products/1", "coupang_partners",
                         tracking={"lptag": "AF7654321"}, click_token=TOKEN)
    assert out.mode == "none" and out.url == "https://www.coupang.com/vp/products/1"


def test_travelpayouts_marker_and_click_share_one_slot():
    out = build_outbound("https://www.aviasales.com/search/SEL0101TYO1", "travelpayouts",
                         tracking={"marker": "12345"}, click_token=TOKEN)
    assert f"marker=12345.{TOKEN}" in out.url and out.mode == "direct"


def test_cj_replaces_publisher_id_in_path():
    out = build_outbound("https://www.anrdoezrs.net/click-111-222?url=https%3A%2F%2Fs.com",
                         "cj_affiliate", tracking={"pid": "999"}, click_token=TOKEN)
    assert "/click-999-222" in out.url and f"sid={TOKEN}" in out.url


def test_apple_never_carries_click_id():
    out = build_outbound("https://music.apple.com/kr/album/1", "apple_media",
                         tracking={"at": "1000lAAA"}, click_token=TOKEN, site_id=7)
    assert "at=1000lAAA" in out.url and "ct=site7" in out.url and TOKEN not in out.url
    assert not out.tracked


def test_other_network_code_is_never_borrowed():
    assert member_code("amazon_assoc", {"lptag": "AF7654321"}) is None


def test_lookalike_domain_is_not_trusted():
    out = build_outbound("https://evilaviasales.com/x", "travelpayouts", tracking={"marker": "12345"})
    assert out.mode == "none"


@pytest.mark.parametrize("net,tracking", [
    ("coupang_partners", {"lptag": ""}), ("amazon_assoc", {"tag": "a b&c=d"}),
    ("impact", {"subId1": "x"}), ("nowhere", {"x": "y"})])
def test_bad_codes_are_rejected(net, tracking):
    with pytest.raises(ValueError):
        validate_tracking(net, tracking)
