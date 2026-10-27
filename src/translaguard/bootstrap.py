"""Application composition root."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from translaguard.application.authentication import (
    AuthenticateAccessToken,
    Authentication,
    LoginUser,
    LogoutSession,
    RegisterUser,
    RotateRefreshToken,
)
from translaguard.application.translate import TranslateText
from translaguard.application.translation_usage import GetTranslationUsage
from translaguard.infrastructure.authentication.argon2_password_hasher import (
    Argon2PasswordHasher,
)
from translaguard.infrastructure.authentication.ed25519_access_tokens import (
    Ed25519AccessTokenService,
)
from translaguard.infrastructure.authentication.redis_jti_denylist import (
    RedisJtiDenylist,
)
from translaguard.infrastructure.authentication.refresh_tokens import (
    SecretsRefreshTokenService,
)
from translaguard.infrastructure.authentication.system_clock import SystemClock
from translaguard.infrastructure.authentication.turnstile_verifier import (
    DisabledBotVerifier,
    TurnstileVerifier,
)
from translaguard.infrastructure.logging_config import configure_structured_logging
from translaguard.infrastructure.persistence.auth_repository import (
    SqlAlchemyAuthRepository,
)
from translaguard.infrastructure.persistence.translation_usage_repository import (
    SqlAlchemyTranslationUsageRepository,
)
from translaguard.infrastructure.readiness_probe import InfrastructureReadinessProbe
from translaguard.infrastructure.settings import Settings
from translaguard.infrastructure.translation_cache import (
    HMACTranslationCacheKeyFactory,
    RedisEncryptedTranslationCache,
)
from translaguard.infrastructure.translation_event_recorder import (
    CompositeTranslationEventRecorder,
    StructlogTranslationEventRecorder,
)
from translaguard.infrastructure.translation_lock import RedisTranslationLock
from translaguard.infrastructure.translation_provider_factory import (
    build_translation_provider,
)
from translaguard.infrastructure.translation_rate_limiter import (
    RedisTranslationRateLimiter,
)
from translaguard.presentation.http.app import create_http_app
from translaguard.presentation.http.auth.routes import AuthCookies


def create_app(settings: Settings | None = None) -> FastAPI:
    """Resolve configuration and assemble the deployable ASGI application."""

    resolved_settings = settings or Settings()
    configure_structured_logging(resolved_settings.log_level)

    engine = create_async_engine(
        resolved_settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_timeout=5,
    )
    redis: Redis = Redis.from_url(
        resolved_settings.redis_url.get_secret_value(),
        socket_connect_timeout=2,
        socket_timeout=2,
        decode_responses=True,
    )
    http_client = httpx.AsyncClient(timeout=httpx.Timeout(5.0))
    readiness_probe = InfrastructureReadinessProbe(engine=engine, redis=redis)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    clock = SystemClock()
    repository = SqlAlchemyAuthRepository(session_factory)
    password_hasher = Argon2PasswordHasher()
    access_tokens = Ed25519AccessTokenService(
        private_key_pem=resolved_settings.jwt_private_key.get_secret_value(),
        public_key_pem=resolved_settings.jwt_public_key.get_secret_value(),
        issuer=resolved_settings.jwt_issuer,
        audience=resolved_settings.jwt_audience,
        ttl_seconds=resolved_settings.access_token_ttl_seconds,
        leeway_seconds=resolved_settings.jwt_leeway_seconds,
    )
    refresh_tokens = SecretsRefreshTokenService()
    denylist = RedisJtiDenylist(redis)

    bot_verifier: DisabledBotVerifier | TurnstileVerifier
    if resolved_settings.turnstile_enabled:
        turnstile_secret = resolved_settings.turnstile_secret_key
        if turnstile_secret is None:
            raise RuntimeError("Turnstile is enabled without a secret key.")
        bot_verifier = TurnstileVerifier(
            secret_key=turnstile_secret.get_secret_value(),
            verify_url=str(resolved_settings.turnstile_verify_url),
            expected_hostname=resolved_settings.turnstile_expected_hostname,
            expected_action=resolved_settings.turnstile_expected_action,
            max_age_seconds=resolved_settings.turnstile_max_age_seconds,
            clock=clock,
            http_client=http_client,
        )
    else:
        bot_verifier = DisabledBotVerifier()

    authentication = Authentication(
        register=RegisterUser(
            repository=repository,
            password_hasher=password_hasher,
            access_tokens=access_tokens,
            refresh_tokens=refresh_tokens,
            bot_verifier=bot_verifier,
            clock=clock,
            refresh_token_ttl_seconds=resolved_settings.refresh_token_ttl_seconds,
        ),
        login=LoginUser(
            repository=repository,
            password_hasher=password_hasher,
            access_tokens=access_tokens,
            refresh_tokens=refresh_tokens,
            clock=clock,
            refresh_token_ttl_seconds=resolved_settings.refresh_token_ttl_seconds,
        ),
        rotate=RotateRefreshToken(
            repository=repository,
            access_tokens=access_tokens,
            refresh_tokens=refresh_tokens,
            clock=clock,
            refresh_token_ttl_seconds=resolved_settings.refresh_token_ttl_seconds,
        ),
        logout=LogoutSession(
            repository=repository,
            denylist=denylist,
            refresh_tokens=refresh_tokens,
            clock=clock,
        ),
        authenticate=AuthenticateAccessToken(
            repository=repository,
            access_tokens=access_tokens,
            denylist=denylist,
        ),
    )
    auth_cookies = AuthCookies(
        name=resolved_settings.refresh_cookie_name,
        secure=resolved_settings.refresh_cookie_secure,
        max_age=resolved_settings.refresh_token_ttl_seconds,
    )
    translation_provider = build_translation_provider(resolved_settings)
    usage_repository = SqlAlchemyTranslationUsageRepository(
        session_factory,
        timeout_seconds=resolved_settings.translation_event_timeout_seconds,
    )
    translation_cache = RedisEncryptedTranslationCache(
        redis,
        resolved_settings.cache_encryption_key_bytes,
    )
    translation_cache_keys = HMACTranslationCacheKeyFactory(
        resolved_settings.cache_hmac_key_bytes
    )
    translation_lock = RedisTranslationLock(
        redis,
        ttl_seconds=resolved_settings.translation_lock_ttl_seconds,
    )
    translation_limiter = RedisTranslationRateLimiter(
        redis,
        user_requests_per_minute=(
            resolved_settings.translation_user_requests_per_minute
        ),
        user_provider_attempts_per_day=(
            resolved_settings.translation_user_provider_attempts_per_day
        ),
        global_provider_attempts_per_minute=(
            resolved_settings.translation_global_provider_attempts_per_minute
        ),
        global_provider_attempts_per_day=(
            resolved_settings.translation_global_provider_attempts_per_day
        ),
    )
    translation = TranslateText(
        provider=translation_provider,
        events=CompositeTranslationEventRecorder(
            StructlogTranslationEventRecorder(),
            usage_repository,
        ),
        cache=translation_cache,
        cache_keys=translation_cache_keys,
        lock=translation_lock,
        limiter=translation_limiter,
        cache_ttl_seconds=resolved_settings.translation_cache_ttl_seconds,
        lock_wait_seconds=resolved_settings.translation_lock_wait_seconds,
        max_attempts=resolved_settings.translation_retry_max_attempts,
        retry_base_seconds=resolved_settings.translation_retry_base_seconds,
        retry_max_seconds=resolved_settings.translation_retry_max_seconds,
    )
    translation_usage = GetTranslationUsage(
        repository=usage_repository,
        clock=clock,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await translation_provider.aclose()
            await http_client.aclose()
            await engine.dispose()
            await redis.aclose()

    return create_http_app(
        app_name=resolved_settings.app_name,
        app_version=version("translaguard"),
        readiness_probe=readiness_probe,
        lifespan=lifespan,
        authentication=authentication,
        auth_cookies=auth_cookies,
        translation=translation,
        usage=translation_usage,
        web_dist_path=resolved_settings.web_dist_path,
    )
