import uuid

import pytest

from conftest import USER_ID, csrf, image_upload, sign_in


def test_home_routes_anonymous_user_to_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_vercel_build_uses_public_assets_without_flask_static_handler(fake_api, monkeypatch):
    from app import create_app
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"}, api=fake_api)
    assert app.static_folder is None
    assert "static" not in app.view_functions
    page = app.test_client().get("/login")
    assert page.status_code == 200
    assert b"/static/styles.css" in page.data


def test_hosted_app_requires_secret_key(fake_api, monkeypatch):
    from app import create_app
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="Set SECRET_KEY"):
        create_app(api=fake_api)


def test_protected_pages_require_auth(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_sets_http_only_session_cookies(client):
    response = sign_in(client)
    assert response.status_code == 302
    cookies = response.headers.getlist("Set-Cookie")
    assert any("mp_access=valid-access" in value and "HttpOnly" in value and "SameSite=Lax" in value for value in cookies)
    assert any("mp_refresh=valid-refresh" in value and "HttpOnly" in value for value in cookies)


def test_mutating_forms_reject_missing_csrf(client):
    response = client.post("/register", data={"email": "reader@example.com", "password": "long enough password"})
    assert response.status_code == 400
    assert b"form expired" in response.data.lower()


def test_registration_uses_supabase_auth_and_minimum_password(app, fake_api, client):
    page = client.get("/register")
    response = client.post("/register", data={
        "email": "new@example.com", "password": "a-long-test-password",
        "csrf_token": csrf(page),
    })
    assert response.status_code == 302
    assert fake_api.signed_up == [("new@example.com", "a-long-test-password")]


def test_card_create_uploads_validated_image_to_private_storage(client, fake_api, sample_form):
    sample_form["portrait"] = image_upload()
    response = client.post("/cards/new", data=sample_form, content_type="multipart/form-data")
    assert response.status_code == 302
    assert len(fake_api.cards) == 1
    card = next(iter(fake_api.cards.values()))
    assert card["user_id"] == USER_ID
    assert card["portrait_path"].startswith(f"{USER_ID}/")
    stored, content_type = fake_api.images[card["portrait_path"]]
    assert stored.startswith(b"RIFF") and content_type == "image/webp"


def test_empty_dashboard_and_vault_show_bundled_examples_without_saving_them(client, fake_api):
    sign_in(client)

    dashboard = client.get("/dashboard")
    vault = client.get("/vault")

    for response in (dashboard, vault):
        assert response.status_code == 200
        assert b"The Quiet Anchor" in response.data
        assert b"A Place Among the Stars" in response.data
    assert not fake_api.cards


def test_card_create_reports_service_failure_as_unavailable(client, fake_api, sample_form, monkeypatch):
    from services.supabase_api import SupabaseError

    def fail_create(access_token, values):
        raise SupabaseError("RLS rejected the insert", 403)

    monkeypatch.setattr(fake_api, "create_card", fail_create)
    response = client.post("/cards/new", data=sample_form)

    assert response.status_code == 503
    assert b"could not complete that request" in response.data
    assert not fake_api.cards


def test_card_create_rejects_spoofed_image(client, fake_api, sample_form):
    import io
    sample_form["portrait"] = (io.BytesIO(b"not an image"), "fake.jpg", "image/jpeg")
    response = client.post("/cards/new", data=sample_form, content_type="multipart/form-data")
    assert response.status_code == 400
    assert not fake_api.cards
    assert not fake_api.images


def test_card_create_rejects_invalid_relationship(client, fake_api, sample_form):
    sample_form["relationship"] = "Administrator"
    response = client.post("/cards/new", data=sample_form)
    assert response.status_code == 400
    assert not fake_api.cards


def test_user_cannot_view_another_users_card(client, fake_api):
    sign_in(client)
    other_user_id = str(uuid.uuid4())
    card_id = str(uuid.uuid4())
    fake_api.cards[card_id] = {
        "id": card_id, "user_id": other_user_id, "person_name": "Private",
        "relationship": "Friend", "symbolic_title": "Hidden", "emotion": "Other",
        "memory": "No access", "portrait_path": None, "artwork_path": None,
        "created_at": "2026-01-01T00:00:00Z",
    }
    response = client.get(f"/cards/{card_id}")
    assert response.status_code == 404
    assert b"No access" not in response.data


def test_edit_delete_and_search_card(client, fake_api, sample_form):
    created = client.post("/cards/new", data=sample_form)
    card_id = created.headers["Location"].rsplit("/", 1)[-1]
    assert client.get(f"/cards/{card_id}").status_code == 200

    edit_page = client.get(f"/cards/{card_id}/edit")
    edit = {
        "csrf_token": csrf(edit_page), "person_name": "Eleanor Vance",
        "relationship": "Mentor", "symbolic_title": "The Steady Light",
        "emotion": "Hopeful", "memory": "Updated story.",
    }
    assert client.post(f"/cards/{card_id}/edit", data=edit).status_code == 302
    assert fake_api.cards[card_id]["symbolic_title"] == "The Steady Light"
    assert b"Eleanor Vance" in client.get("/search?q=Eleanor").data

    delete_page = client.get(f"/cards/{card_id}")
    response = client.post(f"/cards/{card_id}/delete", data={"csrf_token": csrf(delete_page)})
    assert response.status_code == 302
    assert card_id not in fake_api.cards


def test_expired_access_token_refreshes_from_http_only_refresh_cookie(client, fake_api):
    client.set_cookie("mp_access", "expired")
    client.set_cookie("mp_refresh", "valid-refresh")
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert any("mp_access=valid-access" in value for value in response.headers.getlist("Set-Cookie"))


def test_password_reset_is_enumeration_safe_and_requires_csrf(client, fake_api):
    page = client.get("/forgot-password")
    response = client.post("/forgot-password", data={
        "email": "reader@example.com", "csrf_token": csrf(page),
    })
    assert response.status_code == 302
    assert fake_api.last_reset[0] == "reader@example.com"
    assert fake_api.last_reset[1].startswith("https://memory.example.test/auth/recovery")


def test_recovery_link_sets_temporary_cookie_then_updates_password(client, fake_api):
    callback = client.get("/auth/recovery?token_hash=one-time-code&type=recovery")
    assert callback.status_code == 302
    assert any("mp_recovery=" in value and "HttpOnly" in value for value in callback.headers.getlist("Set-Cookie"))
    page = client.get("/reset-password")
    response = client.post("/reset-password", data={
        "password": "new-long-password-123", "password_confirmation": "new-long-password-123",
        "csrf_token": csrf(page),
    })
    assert response.status_code == 302
    assert fake_api.password_updates == [("recovery-access", "new-long-password-123")]


def test_healthz_reports_image_version(monkeypatch):
    from app import create_app
    monkeypatch.setenv("APP_VERSION", "abc123")
    app = create_app({"TESTING": True, "SECRET_KEY": "test"}, api=object())
    response = app.test_client().get("/healthz")
    assert response.get_json() == {"status": "ok", "version": "abc123"}
