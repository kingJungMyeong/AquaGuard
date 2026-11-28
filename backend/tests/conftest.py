import pytest

from app.marine.service import get_service
from app.settings import KEY_NAMES


@pytest.fixture(scope="session", autouse=True)
def isolate_tests_from_local_credentials():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("DB_ENABLED", "false")
        from app.database.connection import configuration
        configuration.cache_clear()
        env.setenv("DATA_MODE", "demo")
        env.setenv("AI_AGENT_ENABLED", "false")
        for key in KEY_NAMES:
            env.setenv(key, "")
        get_service.cache_clear()
        env.setattr("app.marine.integration.archived_history", lambda *args, **kwargs: [])
        env.setattr("app.marine.prediction.archived_history", lambda *args, **kwargs: [])
        yield
        configuration.cache_clear()
        get_service.cache_clear()
