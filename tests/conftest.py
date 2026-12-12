import io
import re
import uuid

import pytest
from PIL import Image

from app import create_app
from services.supabase_api import SupabaseError


USER_ID = "2cb5c3be-993c-4b0e-a3e2-d18403ee7b16"


class FakeSupabase:
    def __init__(self):
        self.users = {
            "valid-access": {"id": USER_ID, "email": "reader@example.com"},
        }
        self.cards = {}
        self.images = {}
        self.signed_out = []
        self.signed_up = []
        self.password_updates = []

    def sign_up(self, email, password):
        self.signed_up.append((email, password))
        return self._tokens(email)

    def sign_in(self, email, password):
        if password != "correct horse battery staple":
            raise SupabaseError("invalid credentials", 400)
        return self._tokens(email)

    def _tokens(self, email):
        user = {"id": USER_ID, "email": email}
        self.users["valid-access"] = user
        return {"user": user, "access_token": "valid-access", "refresh_token": "valid-refresh", "expires_in": 300}

    def user(self, token):
        if token not in self.users:
            raise SupabaseError("invalid token", 401)
        return self.users[token]

    def refresh(self, refresh_token):
        if refresh_token != "valid-refresh":
            raise SupabaseError("expired token", 401)
        return self._tokens("reader@example.com")

    def sign_out(self, access_token):
        self.signed_out.append(access_token)

    def request_password_reset(self, email, redirect_to):
        self.last_reset = (email, redirect_to)

    def verify_recovery_link(self, token_hash):
        if token_hash != "one-time-code":
            raise SupabaseError("expired", 400)
        return {"access_token": "recovery-access"}

    def update_password(self, recovery_token, password):
        self.password_updates.append((recovery_token, password))

    def list_cards(self, access_token, user_id, limit=31, offset=0):
        rows = sorted(self.cards.values(), key=lambda row: row["created_at"], reverse=True)
        rows = [row for row in rows if row["user_id"] == user_id]
        return rows[offset:offset + limit]

    def search_cards(self, access_token, user_id, query, limit=50, offset=0):
        query = query.casefold()
        rows = [row for row in self.cards.values() if row["user_id"] == user_id and query in " ".join(str(row[k]) for k in ("person_name", "relationship", "symbolic_title", "emotion", "memory")).casefold()]
        rows.sort(key=lambda row: row["created_at"], reverse=True)
        return rows[offset:offset + limit]

    def get_card(self, access_token, user_id, card_id):
        card = self.cards.get(card_id)
        return card if card and card["user_id"] == user_id else None

    def create_card(self, access_token, values):
        card = {**values, "created_at": "2026-12-12T09:30:00+00:00", "updated_at": "2026-12-12T09:30:00+00:00"}
        self.cards[card["id"]] = card
        return card

    def update_card(self, access_token, user_id, card_id, values):
        card = self.get_card(access_token, user_id, card_id)
        if not card:
            return None
        card.update(values)
        return card

    def delete_card(self, access_token, user_id, card_id):
        if self.get_card(access_token, user_id, card_id):
            del self.cards[card_id]

    def upload_image(self, access_token, path, payload, content_type):
        self.images[path] = (payload, content_type)

    def delete_image(self, access_token, path):
        self.images.pop(path, None)

    def signed_image_urls(self, access_token, paths, expires_in=300):
        return {path: f"https://project.supabase.co/storage/v1/object/sign/memory-images/{path}?token=private" for path in paths if path in self.images}


@pytest.fixture
def fake_api():
    return FakeSupabase()


@pytest.fixture
def app(fake_api):
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "SESSION_COOKIE_SECURE": False,
            "AUTH_COOKIE_SECURE": False,
            "SUPABASE_URL": "https://project.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
            "PUBLIC_BASE_URL": "https://memory.example.test",
        },
        api=fake_api,
    )
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(response):
    match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
    assert match, "form did not include CSRF token"
    return match.group(1).decode()


def sign_in(client):
    page = client.get("/login")
    return client.post("/login", data={
        "email": "reader@example.com",
        "password": "correct horse battery staple",
        "csrf_token": csrf(page),
    }, follow_redirects=False)


def image_upload(fmt="JPEG", mimetype="image/jpeg"):
    stream = io.BytesIO()
    Image.new("RGB", (32, 24), "#9165e8").save(stream, format=fmt)
    stream.seek(0)
    return (stream, "memory.jpg", mimetype)


@pytest.fixture
def sample_form(client):
    sign_in(client)
    page = client.get("/cards/new")
    return {
        "csrf_token": csrf(page),
        "person_name": "Eleanor Vance",
        "relationship": "Mentor",
        "symbolic_title": "The Quiet Anchor",
        "emotion": "Grounded",
        "memory": "She taught me to find the next small step.",
    }

