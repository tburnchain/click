"""DB 가 필요한 테스트용 공통 도구.

실수로 운영·개발 DB 를 건드리지 않도록, CI 이거나 DB 이름이 _test 로 끝날 때만 돈다.
`conn` 으로 한 일은 테스트가 끝나면 모두 되돌린다.
"""

from __future__ import annotations

import os
import secrets

import pytest


def _db_allowed() -> bool:
    return os.environ.get("CI") == "true" or os.environ.get("GAMDAP_DB_NAME", "").endswith("_test")


@pytest.fixture(scope="session")
def _dsn():
    if not _db_allowed():
        pytest.skip("시험용 DB 가 아닙니다(GAMDAP_DB_NAME 이 _test 로 끝나야 함)")
    from gamdap.config import get_settings
    return get_settings().db_dsn


@pytest.fixture()
def conn(_dsn):
    import psycopg
    from psycopg.rows import dict_row
    c = psycopg.connect(_dsn, row_factory=dict_row)
    try:
        yield c
    finally:
        c.rollback()
        c.close()


@pytest.fixture()
def member(conn):
    """가입한 회원을 만드는 함수."""
    from gamdap.members import service

    def make(ref: str | None = None) -> dict:
        return service.signup(conn, f"t{secrets.token_hex(6)}@example.com", "password-1", "시험회원", ref)
    return make


@pytest.fixture()
def offer(conn):
    """상품 한 건을 만드는 함수. 번호를 돌려준다."""
    def make(network: str, ext: str | None = None, url: str | None = "https://example.com/p", *,
             title: str = "시험 상품", price: float | None = 1000, metric: str = "{}",
             offer_type: str = "digital_product", seen: str = "now()") -> int:
        net = conn.execute("SELECT id FROM core.networks WHERE code=%s", (network,)).fetchone()
        if net is None:
            net = conn.execute("INSERT INTO core.networks (code, display_name, tracking_param, adapter) "
                               "VALUES (%s,%s,%s,%s) RETURNING id",
                               (network, network, "marker", network)).fetchone()
        return conn.execute(
            "INSERT INTO core.offers (network_id, external_product_id, title, landing_url, price_amount, "
            "price_currency, price_krw, native_metric_json, offer_type, fetched_at, last_seen_at) "
            f"VALUES (%s,%s,%s,%s,%s,'KRW',%s,%s,%s,{seen},{seen}) RETURNING id",
            (net["id"], ext or secrets.token_hex(5), title, url, price, price, metric,
             offer_type)).fetchone()["id"]
    return make
