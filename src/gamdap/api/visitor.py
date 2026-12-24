"""방문자 식별 보조 — 진짜 발신 IP, 로봇 판별, 익명 방문자 번호.

발신 IP 헤더는 누구나 써넣을 수 있다. 우리 프록시(같은 서버의 Caddy)가 붙인 값만 믿고,
그 값이 Cloudflare 대역일 때만 Cloudflare 가 알려준 원 발신지를 믿는다.
"""

from __future__ import annotations

import ipaddress
import re
import secrets

from fastapi import Request, Response

VISITOR_COOKIE = "tb_vid"
_VID_RE = re.compile(r"^[0-9a-f]{32}$")
_BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|preview|facebookexternalhit|kakaotalk-scrap|yeti|headless|python-|curl/|"
    r"wget|httpx|go-http|java/|okhttp|axios|scrapy|lighthouse|monitor|uptime", re.I)

# https://www.cloudflare.com/ips/
_CLOUDFLARE = [ipaddress.ip_network(n) for n in (
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32",
    "2a06:98c0::/29", "2c0f:f248::/32")]


def _ip(value: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address((value or "").strip())
    except ValueError:
        return None


def client_ip(request: Request) -> str | None:
    """신뢰할 수 있는 경로로만 거슬러 올라간 발신 IP."""
    peer = _ip(request.client.host if request.client else None)
    if peer is not None and (peer.is_loopback or peer.is_private):
        # 우리 프록시가 마지막에 덧붙인 주소(맨 오른쪽)만 믿는다
        fwd = [p for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        peer = (_ip(fwd[-1]) if fwd else None) or peer
    if peer is not None and any(peer in net for net in _CLOUDFLARE if net.version == peer.version):
        peer = _ip(request.headers.get("cf-connecting-ip")) or peer
    return str(peer) if peer is not None else None


def is_bot(user_agent: str | None) -> bool:
    return not user_agent or bool(_BOT_RE.search(user_agent))


def visitor_id(request: Request) -> tuple[str, bool]:
    """(방문자 번호, 새로 만들었는가). 이름·계정과 연결되지 않는 무작위 값이다."""
    v = request.cookies.get(VISITOR_COOKIE, "")
    return (v, False) if _VID_RE.match(v) else (secrets.token_hex(16), True)


def remember_visitor(response: Response, vid: str, *, secure: bool) -> None:
    response.set_cookie(VISITOR_COOKIE, vid, max_age=30 * 86400, httponly=True, samesite="lax",
                        secure=secure, path="/go")
