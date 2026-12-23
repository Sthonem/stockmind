import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.parametrize("body", [b'{"name": "x"}', b"name=\xff"])
def test_a_body_that_is_not_sent_as_json_is_a_validation_error(body):
    response = TestClient(app).post("/api/v1/portfolio/", content=body)

    assert response.status_code == 422
    assert response.json()["path"] == "/api/v1/portfolio/"
