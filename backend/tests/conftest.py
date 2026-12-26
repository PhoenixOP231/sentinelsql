from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.db.seed_demo import ensure_databases_seeded
from app.main import create_app


@pytest.fixture(scope="session")
def test_db_paths(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    base = tmp_path_factory.mktemp("sentinelsql_db")
    state_path = base / "state.db"
    demo_path = base / "demo.db"
    ensure_databases_seeded(state_path, demo_path)
    return state_path, demo_path


@pytest.fixture
def test_settings(test_db_paths: tuple[Path, Path]) -> Settings:
    state_path, demo_path = test_db_paths
    return Settings(
        app_env="test",
        enable_demo_auth=True,
        jwt_secret_key="test-secret-key-with-sufficient-entropy-for-pytest-2026",
        credentials_encryption_key=Fernet.generate_key().decode("utf-8"),
        state_db_path=str(state_path),
        demo_db_path=str(demo_path),
        cors_allowed_origins="http://localhost:3000,http://127.0.0.1:3000",
        cache_ttl_seconds=120,
        rate_limit_per_minute=200,
        query_rate_limit_per_minute=200,
    )


@pytest.fixture
async def api_client(test_settings: Settings):
    app = create_app(test_settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
