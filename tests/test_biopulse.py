from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base

SQLALCHEMY_TEST_URL = "sqlite://"

engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def register_and_get_headers(
    handle: str = "palak",
    password: str = "secret123",
    bio: str = "Software & AI Builder",
):
    res = client.post(
        "/auth/register",
        json={"handle": handle, "password": password, "bio": bio},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_register_login_and_duplicate_handle():
    headers = register_and_get_headers("palak", "secret123")
    assert "Authorization" in headers

    duplicate = client.post(
        "/auth/register",
        json={"handle": "palak", "password": "anotherpassword"},
    )
    assert duplicate.status_code == 409

    login_ok = client.post(
        "/auth/login",
        json={"handle": "palak", "password": "secret123"},
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["handle"] == "palak"

    login_fail = client.post(
        "/auth/login",
        json={"handle": "palak", "password": "wrongpassword"},
    )
    assert login_fail.status_code == 401


def test_ownership_blocks_other_users():
    palak_headers = register_and_get_headers("palak", "secret123")
    other_headers = register_and_get_headers("alex", "secret123")

    created = client.post(
        "/users/palak/links",
        json={"title": "GitHub", "target_url": "https://github.com/palak0013"},
        headers=palak_headers,
    )
    assert created.status_code == 201
    link_id = created.json()["id"]

    patch_res = client.patch(
        f"/links/{link_id}",
        json={"title": "Changed"},
        headers=other_headers,
    )
    assert patch_res.status_code == 403

    delete_res = client.delete(f"/links/{link_id}", headers=other_headers)
    assert delete_res.status_code == 403


def test_public_bio_filters_scheduled_and_expired_links():
    headers = register_and_get_headers("palak", "secret123")
    now = datetime.now(timezone.utc)

    client.post(
        "/users/palak/links",
        json={"title": "Live Link", "target_url": "https://example.com/live"},
        headers=headers,
    )
    client.post(
        "/users/palak/links",
        json={
            "title": "Future Link",
            "target_url": "https://example.com/future",
            "starts_at": (now + timedelta(hours=3)).isoformat(),
        },
        headers=headers,
    )
    client.post(
        "/users/palak/links",
        json={
            "title": "Expired Link",
            "target_url": "https://example.com/expired",
            "expires_at": (now - timedelta(hours=1)).isoformat(),
        },
        headers=headers,
    )

    res = client.get("/public/palak")
    assert res.status_code == 200
    live_titles = [item["title"] for item in res.json()["links"]]
    assert live_titles == ["Live Link"]


def test_redirect_302_and_click_deduplication():
    headers = register_and_get_headers("palak", "secret123")
    created = client.post(
        "/users/palak/links",
        json={
            "title": "Portfolio",
            "target_url": "https://example.com/portfolio",
            "source_tag": "linkedin",
        },
        headers=headers,
    ).json()
    slug = created["slug"]

    first_click = client.get(f"/r/{slug}?src=linkedin", follow_redirects=False)
    assert first_click.status_code == 302
    assert first_click.headers["location"] == "https://example.com/portfolio"

    repeat_click = client.get(f"/r/{slug}?src=linkedin", follow_redirects=False)
    assert repeat_click.status_code == 302

    analytics = client.get("/users/palak/analytics", headers=headers).json()
    assert analytics["total_clicks"] == 1
    assert analytics["sources_breakdown"] == [{"source_tag": "linkedin", "clicks": 1}]


def test_slug_regeneration_keeps_analytics():
    headers = register_and_get_headers("palak", "secret123")
    created = client.post(
        "/users/palak/links",
        json={"title": "Resume", "target_url": "https://example.com/resume.pdf"},
        headers=headers,
    ).json()
    link_id = created["id"]
    old_slug = created["slug"]

    client.get(f"/r/{old_slug}", follow_redirects=False)

    rotated = client.post(f"/links/{link_id}/regenerate", headers=headers).json()
    new_slug = rotated["slug"]
    assert new_slug != old_slug

    assert client.get(f"/r/{old_slug}", follow_redirects=False).status_code == 404
    assert client.get(f"/r/{new_slug}", follow_redirects=False).status_code == 302

    analytics = client.get("/users/palak/analytics", headers=headers).json()
    assert analytics["total_clicks"] == 1
