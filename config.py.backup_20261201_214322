from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

class Config:
    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "development-only-change-before-deployment"
    )
    SQLALCHEMY_DATABASE_URI = (
        "sqlite:///" + (DATABASE_DIR / "app.db").as_posix()
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
