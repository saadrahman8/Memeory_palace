"""Small, stateless Supabase Auth, PostgREST, and Storage client.

Every data request carries the signed-in user's JWT so Supabase RLS remains the
authorization boundary. This module deliberately does not support service-role
keys in request handling.
"""

from urllib.parse import quote, urljoin

import requests


class SupabaseError(Exception):
    def __init__(self, message="Supabase request failed", status=None):
        super().__init__(message)
        self.status = status


class SupabaseAPI:
    def __init__(self, url, publishable_key, timeout=(3.05, 12)):
        self.url = (url or "").rstrip("/")
        self.key = publishable_key or ""
        self.timeout = timeout

    @property
    def configured(self):
        return bool(self.url and self.key)

    def _request(self, method, path, *, token=None, json=None, data=None,
                 content_type=None, params=None, prefer=None):
        if not self.configured:
            raise SupabaseError("The app is not connected to Supabase.")
        headers = {"apikey": self.key, "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if json is not None:
            headers["Content-Type"] = "application/json"
        if data is not None and content_type:
            headers["Content-Type"] = content_type
        if prefer:
            headers["Prefer"] = prefer
        try:
            response = requests.request(
                method,
                f"{self.url}{path}",
                headers=headers,
                json=json,
                data=data,
                params=params,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise SupabaseError("Could not reach the data service. Please try again.") from exc
        if not response.ok:
            message = "The data service rejected the request. Please try again."
            try:
                payload = response.json()
                raw = payload.get("msg") or payload.get("message") or payload.get("error_description")
                if raw and response.status_code < 500:
                    message = str(raw)[:220]
            except (ValueError, AttributeError):
                pass
            raise SupabaseError(message, response.status_code)
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise SupabaseError("The data service returned an unexpected response.") from exc

    def sign_up(self, email, password):
        return self._request("POST", "/auth/v1/signup", json={"email": email, "password": password})

    def sign_in(self, email, password):
        return self._request(
            "POST", "/auth/v1/token?grant_type=password",
            json={"email": email, "password": password},
        )

    def refresh(self, refresh_token):
        return self._request(
            "POST", "/auth/v1/token?grant_type=refresh_token",
            json={"refresh_token": refresh_token},
        )

    def user(self, access_token):
        return self._request("GET", "/auth/v1/user", token=access_token)

    def sign_out(self, access_token):
        return self._request("POST", "/auth/v1/logout", token=access_token)

    def request_password_reset(self, email, redirect_to):
        return self._request(
            "POST", "/auth/v1/recover", json={"email": email},
            params={"redirect_to": redirect_to},
        )

    def verify_recovery_link(self, token_hash):
        return self._request(
            "POST", "/auth/v1/verify", json={"token_hash": token_hash, "type": "recovery"},
        )

    def update_password(self, recovery_token, password):
        return self._request(
            "PUT", "/auth/v1/user", token=recovery_token, json={"password": password},
        )

    def list_cards(self, access_token, user_id, limit=31, offset=0):
        return self._request(
            "GET", "/rest/v1/memory_cards", token=access_token,
            params={
                "select": "id,user_id,person_name,relationship,symbolic_title,emotion,memory,portrait_path,artwork_path,created_at,updated_at",
                "user_id": f"eq.{user_id}",
                "order": "created_at.desc,id.desc",
                "limit": limit,
                "offset": offset,
            },
        )

    def search_cards(self, access_token, user_id, query, limit=50, offset=0):
        fields = ("person_name", "relationship", "symbolic_title", "emotion", "memory")
        found = {}
        for field in fields:
            rows = self._request(
                "GET", "/rest/v1/memory_cards", token=access_token,
                params={
                    "select": "id,user_id,person_name,relationship,symbolic_title,emotion,memory,portrait_path,artwork_path,created_at,updated_at",
                    "user_id": f"eq.{user_id}",
                    field: f"ilike.*{query}*",
                    "order": "created_at.desc,id.desc",
                    "limit": limit,
                    "offset": offset,
                },
            ) or []
            for row in rows:
                found[row["id"]] = row
        return sorted(found.values(), key=lambda row: (row.get("created_at", ""), row["id"]), reverse=True)[:limit]

    def get_card(self, access_token, user_id, card_id):
        rows = self._request(
            "GET", "/rest/v1/memory_cards", token=access_token,
            params={"select": "*", "id": f"eq.{card_id}", "user_id": f"eq.{user_id}", "limit": 1},
        ) or []
        return rows[0] if rows else None

    def create_card(self, access_token, values):
        rows = self._request(
            "POST", "/rest/v1/memory_cards", token=access_token,
            json=values, prefer="return=representation",
        ) or []
        if not rows:
            raise SupabaseError("The memory card could not be saved.")
        return rows[0]

    def update_card(self, access_token, user_id, card_id, values):
        rows = self._request(
            "PATCH", "/rest/v1/memory_cards", token=access_token,
            params={"id": f"eq.{card_id}", "user_id": f"eq.{user_id}"},
            json=values, prefer="return=representation",
        ) or []
        return rows[0] if rows else None

    def delete_card(self, access_token, user_id, card_id):
        self._request(
            "DELETE", "/rest/v1/memory_cards", token=access_token,
            params={"id": f"eq.{card_id}", "user_id": f"eq.{user_id}"},
        )

    def upload_image(self, access_token, path, payload, content_type):
        encoded_path = quote(path, safe="/")
        return self._request(
            "POST", f"/storage/v1/object/memory-images/{encoded_path}",
            token=access_token, data=payload, content_type=content_type,
        )

    def delete_image(self, access_token, path):
        return self._request(
            "DELETE", "/storage/v1/object/memory-images", token=access_token,
            json={"prefixes": [path]},
        )

    def signed_image_url(self, access_token, path, expires_in=300):
        encoded_path = quote(path, safe="/")
        data = self._request(
            "POST", f"/storage/v1/object/sign/memory-images/{encoded_path}",
            token=access_token, json={"expiresIn": expires_in},
        ) or {}
        signed = data.get("signedURL") or data.get("signedUrl")
        if not signed:
            return None
        return self._signed_url(signed)

    def signed_image_urls(self, access_token, paths, expires_in=300):
        if not paths:
            return {}
        data = self._request(
            "POST", "/storage/v1/object/sign/memory-images",
            token=access_token, json={"paths": paths, "expiresIn": expires_in},
        ) or []
        signed = {}
        for entry in data if isinstance(data, list) else []:
            path = entry.get("path")
            url = entry.get("signedURL") or entry.get("signedUrl")
            if path and url:
                signed[path] = self._signed_url(url)
        return signed

    def _signed_url(self, value):
        if value.startswith("http://") or value.startswith("https://"):
            return value
        if value.startswith("/storage/v1/"):
            return self.url + value
        if value.startswith("/object/"):
            return self.url + "/storage/v1" + value
        return urljoin(self.url + "/storage/v1/", value.lstrip("/"))
