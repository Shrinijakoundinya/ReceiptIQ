from app.core.config import Settings


def test_settings_default_values():
    settings = Settings()
    assert settings.PROJECT_NAME == "ReceiptIQ"
    assert settings.VERSION == "0.1.0"
    assert "postgresql+asyncpg://" in settings.SQLALCHEMY_DATABASE_URI
    assert "postgresql+psycopg2://" in settings.SYNC_DATABASE_URI
