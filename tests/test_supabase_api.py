from unittest.mock import patch

from services.supabase_api import SupabaseAPI, SupabaseError


class Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.ok = status < 400
        self.content = b"" if payload is None else b"json"

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_auth_request_uses_publishable_key_without_server_secret():
    client = SupabaseAPI("https://example.supabase.co", "sb_publishable_test")
    with patch("services.supabase_api.requests.request", return_value=Response({"access_token": "x"})) as request:
        client.sign_in("person@example.com", "not-logged")
    args, kwargs = request.call_args
    assert args == ("POST", "https://example.supabase.co/auth/v1/token?grant_type=password")
    assert kwargs["headers"]["apikey"] == "sb_publishable_test"
    assert "service_role" not in str(kwargs["headers"]).lower()
    assert kwargs["json"]["email"] == "person@example.com"
    assert kwargs["timeout"] == (3.05, 12)


def test_card_queries_always_include_signed_in_user_filter():
    client = SupabaseAPI("https://example.supabase.co", "sb_publishable_test")
    with patch("services.supabase_api.requests.request", return_value=Response([])) as request:
        client.list_cards("user-jwt", "user-123", limit=13, offset=26)
    args, kwargs = request.call_args
    assert args[1].endswith("/rest/v1/memory_cards")
    assert kwargs["headers"]["Authorization"] == "Bearer user-jwt"
    assert kwargs["params"]["user_id"] == "eq.user-123"
    assert kwargs["params"]["offset"] == 26


def test_signed_storage_urls_are_normalized_to_storage_api_path():
    client = SupabaseAPI("https://example.supabase.co", "sb_publishable_test")
    with patch("services.supabase_api.requests.request", return_value=Response([
        {"path": "user/card/portrait.webp", "signedURL": "/object/sign/memory-images/user/card/portrait.webp?token=abc"},
    ])):
        result = client.signed_image_urls("user-jwt", ["user/card/portrait.webp"])
    assert result["user/card/portrait.webp"].startswith("https://example.supabase.co/storage/v1/object/sign/")


def test_storage_removal_uses_batch_remove_api():
    client = SupabaseAPI("https://example.supabase.co", "sb_publishable_test")
    with patch("services.supabase_api.requests.request", return_value=Response({"message": "deleted"})) as request:
        client.delete_image("user-jwt", "user/card/image.webp")
    args, kwargs = request.call_args
    assert args[0] == "DELETE"
    assert args[1] == "https://example.supabase.co/storage/v1/object/memory-images"
    assert kwargs["json"] == {"prefixes": ["user/card/image.webp"]}


def test_api_errors_do_not_return_raw_server_error_payloads():
    client = SupabaseAPI("https://example.supabase.co", "sb_publishable_test")
    with patch("services.supabase_api.requests.request", return_value=Response({"message": "private internal detail"}, status=500)):
        try:
            client.user("user-jwt")
        except SupabaseError as exc:
            assert exc.status == 500
            assert "private internal detail" not in str(exc)
        else:
            raise AssertionError("expected SupabaseError")
