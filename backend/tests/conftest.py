import os
import tempfile

import pytest

# Point the app at a throwaway database and upload folder before it is imported.
_tmp = tempfile.mkdtemp(prefix="exambuddies-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:  # "with" runs startup, which creates the tables
        yield c
