"""Build the FastAPI application and attach all inbound routes and middleware."""
import hmac
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import access_sign
from models import APIErrorResponse

from .history import router as history_router
from .interview import router as interview_router
from .session import router as session_router

MAX_JSON_BODY_BYTES = 32 * 1024 * 1024
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def create_app(static_dir: str | Path | None = None) -> FastAPI:
    """Create the app, keeping route modules independent from deployment setup."""
    static_root = Path(static_dir or PROJECT_ROOT / "static").expanduser().resolve()
    app = FastAPI(
        title="Voice Interview Agent",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def enforce_body_limit(request: Request, call_next):
        if request.method == "POST":
            raw_length = request.headers.get("content-length")
            if raw_length:
                try:
                    too_large = int(raw_length) > MAX_JSON_BODY_BYTES
                except ValueError:
                    return JSONResponse(
                        status_code=400,
                        content=APIErrorResponse(error="无效的请求长度").model_dump(mode="json"),
                    )
                if too_large:
                    return JSONResponse(
                        status_code=400,
                        content=APIErrorResponse(error="请求内容过大，请缩小岗位截图后重试").model_dump(mode="json"),
                    )
        return await call_next(request)

    @app.middleware("http")
    async def enforce_access_sign(request: Request, call_next):
        required = access_sign()
        if not required:
            return await call_next(request)

        path = request.url.path
        if request.method == "GET" and path in ("/", "/voice-interview"):
            return await call_next(request)

        cookie_sign = request.cookies.get("_sign", "").strip()
        if cookie_sign and hmac.compare_digest(cookie_sign, required):
            return await call_next(request)

        sign_values = request.query_params.getlist("sign")
        if request.method == "GET" and sign_values and hmac.compare_digest(sign_values[0].strip(), required):
            clean_query = urlencode([
                (key, value)
                for key, value in request.query_params.multi_items()
                if key != "sign"
            ])
            clean_url = path + (f"?{clean_query}" if clean_query else "")
            response = RedirectResponse(clean_url, status_code=302)
            response.set_cookie(
                "_sign",
                required,
                httponly=True,
                path="/",
                samesite="strict",
            )
            return response

        normalized_path = path[len("/voice-interview"):] if path.startswith("/voice-interview/") else path
        if request.method != "GET" or normalized_path.startswith("/api/"):
            return JSONResponse(
                status_code=403,
                content=APIErrorResponse(error="Invalid or missing sign.").model_dump(mode="json"),
            )

        return HTMLResponse(
            "<html><body style='font:16px system-ui;padding:60px;text-align:center'>"
            "<h2>403 Forbidden</h2><p>Invalid or missing sign.</p></body></html>",
            status_code=403,
        )

    @app.middleware("http")
    async def disable_frontend_cache(request: Request, call_next):
        response = await call_next(request)
        if request.method == "GET":
            path = request.url.path
            if path in ("/", "/voice-interview", "/voice-interview/") or path.endswith((".html", ".js", ".css")):
                response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(RequestValidationError)
    async def request_validation_error(_request: Request, exc: RequestValidationError):
        message = "; ".join(item.get("msg", "请求参数无效") for item in exc.errors())
        return JSONResponse(
            status_code=400,
            content=APIErrorResponse(error=message or "请求参数无效").model_dump(mode="json"),
        )

    @app.exception_handler(ValueError)
    async def value_error(_request: Request, exc: ValueError):
        return JSONResponse(
            status_code=400,
            content=APIErrorResponse(error=str(exc)).model_dump(mode="json"),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=APIErrorResponse(error=str(exc.detail)).model_dump(mode="json"),
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content=APIErrorResponse(error=str(exc) or "服务器内部错误").model_dump(mode="json"),
        )

    inbound_routers = APIRouter()
    inbound_routers.include_router(interview_router)
    inbound_routers.include_router(session_router)
    inbound_routers.include_router(history_router)
    app.include_router(inbound_routers, prefix="/api")
    app.include_router(inbound_routers, prefix="/voice-interview/api")

    @app.get("/", include_in_schema=False)
    def root_redirect(request: Request):
        target = "/voice-interview/"
        if request.url.query:
            target += f"?{request.url.query}"
        return RedirectResponse(target, status_code=301)

    @app.get("/voice-interview", include_in_schema=False)
    def app_prefix_redirect(request: Request):
        target = "/voice-interview/"
        if request.url.query:
            target += f"?{request.url.query}"
        return RedirectResponse(target, status_code=301)

    app.mount(
        "/voice-interview",
        StaticFiles(directory=str(static_root), html=True),
        name="voice-interview-static",
    )
    app.mount("/", StaticFiles(directory=str(static_root), html=True), name="static-root")
    return app


app = create_app()
