"""FastAPI 앱 팩토리. REST(v1) + 정적 대시보드 서빙 + CORS."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from gamdap import __version__
from gamdap.api.routers.admin_ai import router as admin_ai_router
from gamdap.api.routers.admin_crawl import router as crawl_router
from gamdap.api.routers.billing import router as billing_router
from gamdap.api.routers.discovery import router as discovery_router
from gamdap.api.routers.growth import router as growth_router
from gamdap.api.routers.members import router as members_router
from gamdap.api.routers.ops import router as ops_router
from gamdap.api.routers.store import router as store_router
from gamdap.api.routers.v1 import router as v1_router
from gamdap.config import Settings, get_settings
from gamdap.logging import get_logger

_FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


log = get_logger("api.app")


def check_production(settings: Settings) -> None:
    """운영 환경에서 공개된 기본 비밀키로 뜨는 것을 막는다(회원 비밀정보가 그대로 풀린다)."""
    if settings.env != "production":
        return
    default = Settings.model_fields["app_secret"].default
    if settings.app_secret == default or len(settings.app_secret) < 24:
        raise RuntimeError("GAMDAP_APP_SECRET 을 24자 이상의 고유한 값으로 설정해야 합니다")


def create_app() -> FastAPI:
    check_production(get_settings())
    app = FastAPI(
        title="TBURN.CLICK API",
        version=__version__,
        description="글로벌 제휴마케팅 데이터 통합 플랫폼 — 오퍼·랭킹·비교·분석",
    )
    # 회원이 내보낸 사이트는 다른 도메인에서 동작하므로 클릭 추적(POST)이
    # 교차출처로 온다. GET 만 허용하면 추적이 전부 실패한다.
    # 인증이 필요한 관리 경로는 API 키 헤더로 보호되므로 CORS 완화의 위험은 없다
    # (자격증명 쿠키를 쓰지 않으며 allow_credentials 도 켜지 않는다).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # noqa: ANN001, ANN202
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return resp

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/health/ready")
    def ready() -> JSONResponse:
        """DB 연결과 매일 작업이 살아 있는지. 하루 반 넘게 성공이 없으면 degraded."""
        from gamdap.db import transaction
        try:
            with transaction() as conn:
                last = conn.execute(
                    "SELECT max(finished_at) AS at, "
                    "max(finished_at) > now()-interval '36 hours' AS fresh FROM core.job_runs "
                    "WHERE job='daily' AND status IN ('success','partial')").fetchone()
        except Exception as exc:  # noqa: BLE001
            log.error("health.db_failed", error=str(exc)[:200])
            return JSONResponse({"status": "down", "db": False}, status_code=503)
        return JSONResponse({"status": "ok" if last["fresh"] else "degraded", "db": True,
                             "daily_job_at": last["at"].isoformat() if last["at"] else None})

    # 데모 모드: DB 없이 실제 엔진 계산 데이터로 대시보드 시연(GAMDAP_DEMO=true)
    import os
    if os.environ.get("GAMDAP_DEMO", "").lower() in ("1", "true", "yes"):
        from gamdap.api.demo import DemoRepo
        from gamdap.api.deps import get_repo
        app.dependency_overrides[get_repo] = lambda: DemoRepo()

    app.include_router(v1_router)
    app.include_router(admin_ai_router)
    app.include_router(crawl_router)
    app.include_router(discovery_router)
    app.include_router(billing_router)
    app.include_router(members_router)
    app.include_router(growth_router)
    app.include_router(ops_router)
    app.include_router(store_router)

    # 빌드된 프런트가 있으면 정적 서빙 + SPA 폴백(/site/*, /explore 등 클라이언트 라우트)
    if _FRONTEND_DIST.is_dir():
        assets = _FRONTEND_DIST / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")
        index_file = _FRONTEND_DIST / "index.html"

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str) -> FileResponse:
            # API 경로는 위 라우터가 처리; 여기 도달 = 매칭 실패 → 404
            if full_path.startswith(("api/", "openapi", "docs", "redoc", "health")):
                raise HTTPException(404, "not found")
            # 루트 정적파일(symbol.svg, robots.txt, sitemap.xml 등)은 실제 파일로 응답.
            # 없으면 SPA 폴백 — 파비콘이 index.html 로 반환되던 문제 방지.
            if full_path and "/" not in full_path and ".." not in full_path:
                candidate = (_FRONTEND_DIST / full_path).resolve()
                # dist 밖으로 벗어나는 경로는 거부(경로 탐색 차단)
                if candidate.is_file() and candidate.is_relative_to(_FRONTEND_DIST.resolve()):
                    return FileResponse(str(candidate))
            return FileResponse(str(index_file))

    return app


app = create_app()
