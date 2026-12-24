"""SaaS 엔타이틀먼트 게이트 + Stripe 웹훅(§19)."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from gamdap.config import get_settings
from gamdap.db import transaction
from gamdap.tenancy.entitlements import TenantContext, feature_enabled, resolve_context
from gamdap.tenancy.stripe_webhook import (
    handle_event,
    parse_event,
    verify_stripe_signature,
)

router = APIRouter(prefix="/api/v1", tags=["billing"])


def get_tenant_context(x_api_key: str | None = Header(default=None)) -> TenantContext | None:
    """API 키 → 테넌트 컨텍스트. 키 없으면 None(require_api_key=False 시 공개 접근 허용)."""
    settings = get_settings()
    if not x_api_key:
        if settings.require_api_key:
            raise HTTPException(401, "X-Api-Key 필요")
        return None
    with transaction() as conn:
        ctx = resolve_context(conn, x_api_key)
    if ctx is None and settings.require_api_key:
        raise HTTPException(401, "유효하지 않은 API 키")
    return ctx


def require_feature(feature: str):
    """플랜 기능 게이트 의존성 팩토리. 예: Depends(require_feature('advanced_analytics'))."""
    def _dep(ctx: TenantContext | None = Depends(get_tenant_context)) -> TenantContext | None:
        settings = get_settings()
        if ctx is None:
            if settings.require_api_key:
                raise HTTPException(401, "인증 필요")
            return None  # 공개 모드
        if not feature_enabled(ctx.entitlements, feature):
            raise HTTPException(402, f"'{feature}' 은(는) 현재 플랜({ctx.plan_code})에 포함되지 않습니다")
        return ctx
    return _dep


@router.get("/me/entitlements")
def my_entitlements(ctx: TenantContext | None = Depends(get_tenant_context)) -> dict:
    if ctx is None:
        return {"plan": "public", "entitlements": {}}
    return {"plan": ctx.plan_code, "tenant_id": ctx.tenant_id, "entitlements": ctx.entitlements}


@router.post("/billing/stripe/webhook")
async def stripe_webhook(request: Request,
                         stripe_signature: str | None = Header(default=None)) -> dict:
    settings = get_settings()
    # 비밀키가 없으면 누구 요청인지 확인할 길이 없다 → 받지 않는다
    if not settings.stripe_webhook_secret:
        raise HTTPException(503, "결제 연동이 설정되지 않았습니다")
    payload = (await request.body()).decode("utf-8")
    if not stripe_signature or not verify_stripe_signature(
            payload, stripe_signature, settings.stripe_webhook_secret, timestamp=int(time.time())):
        raise HTTPException(400, "서명 검증 실패")

    event = parse_event(payload)
    with transaction() as conn:
        handled = handle_event(conn, event)
    return {"handled": handled}
