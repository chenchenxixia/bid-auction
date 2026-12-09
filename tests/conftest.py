import os
import sys
import tempfile
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# 必须在导入 app / db 前设置，保证测试使用独立临时数据库。
os.environ["BID_AUCTION_DATA_DIR"] = tempfile.mkdtemp(prefix="bid-auction-test-")
os.environ["ADMIN_PASSWORD"] = "test-admin-pass"
os.environ["SECRET_KEY"] = "test-secret-key"

import db  # noqa: E402
from app import app as flask_app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(db.DB_PATH + suffix)
        except FileNotFoundError:
            pass
    db.init_db()
    yield


@pytest.fixture()
def client():
    flask_app.config.update(TESTING=True)
    return flask_app.test_client()
