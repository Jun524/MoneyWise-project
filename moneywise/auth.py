"""Integration with App Service Authentication (Easy Auth).

Security boundary: in production App Service Authentication MUST require login
for all requests and only the allowed Entra principal may access the app.
"""
import os


def current_user(headers) -> str:
    if os.getenv("APP_ENV", "local").lower() != "production":
        return "demo-user"
    if os.getenv("APP_REQUIRE_AUTH") != "true":
        raise RuntimeError("운영 환경은 APP_REQUIRE_AUTH=true 및 App Service 인증 구성이 필요합니다.")
    normalized = {str(k).lower(): str(v) for k, v in dict(headers).items()}
    principal = normalized.get("x-ms-client-principal-id", "")
    allowed = os.getenv("ALLOWED_USER_ID", "")
    if not principal:
        raise PermissionError("로그인된 사용자 식별자가 없습니다. App Service 인증 구성을 확인하세요.")
    if not allowed or principal != allowed:
        raise PermissionError("접근이 허용되지 않은 계정입니다.")
    return principal
