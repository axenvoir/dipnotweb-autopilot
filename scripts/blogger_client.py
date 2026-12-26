#!/usr/bin/env python3
"""Pure-Python Google Blogger API v3 client using OAuth 2.0 refresh tokens."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
BLOGGER_API_BASE = "https://www.googleapis.com/blogger/v3"


class BloggerAPIError(RuntimeError):
    """Raised when a Blogger API or OAuth request fails."""


class BloggerClient:
    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        access_token: str | None = None,
    ) -> None:
        self.client_id = client_id or os.environ.get("BLOGGER_CLIENT_ID", "").strip()
        self.client_secret = client_secret or os.environ.get("BLOGGER_CLIENT_SECRET", "").strip()
        self.refresh_token = refresh_token or os.environ.get("BLOGGER_REFRESH_TOKEN", "").strip()
        self._access_token = access_token or os.environ.get("BLOGGER_ACCESS_TOKEN", "").strip()

    def has_credentials(self) -> bool:
        return bool(
            self._access_token
            or (self.client_id and self.client_secret and self.refresh_token)
        )

    def refresh_access_token(self) -> str:
        """Exchange refresh token for a fresh short-lived OAuth 2.0 access token."""
        if not (self.client_id and self.client_secret and self.refresh_token):
            raise BloggerAPIError(
                "Missing OAuth credentials. Set BLOGGER_CLIENT_ID, BLOGGER_CLIENT_SECRET, "
                "and BLOGGER_REFRESH_TOKEN environment variables."
            )

        payload = urllib.parse.urlencode({
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": self.refresh_token,
            "grant_type": "refresh_token",
        }).encode("utf-8")

        req = urllib.request.Request(
            OAUTH_TOKEN_URL,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            raise BloggerAPIError(
                f"OAuth token refresh failed (HTTP {exc.code}): {err_body[:300]}"
            ) from exc
        except Exception as exc:
            raise BloggerAPIError(f"OAuth token refresh error: {exc}") from exc

        token = data.get("access_token", "")
        if not token:
            raise BloggerAPIError("OAuth token endpoint returned no access_token.")
        self._access_token = token
        return token

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        retry_on_401: bool = True,
    ) -> dict[str, Any]:
        if not self._access_token:
            self.refresh_access_token()

        url = f"{BLOGGER_API_BASE}{path}"
        if params:
            qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
            if qs:
                url = f"{url}?{qs}"

        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Accept": "application/json",
        }
        data_bytes: bytes | None = None
        if body is not None:
            data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        req = urllib.request.Request(url, data=data_bytes, method=method, headers=headers)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    raw = resp.read().decode("utf-8")
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and retry_on_401 and self.refresh_token:
                    self.refresh_access_token()
                    return self._request(method, path, params=params, body=body, retry_on_401=False)
                if exc.code in (429, 503) and attempt < 3:
                    import time
                    time.sleep(15 * (attempt + 1))
                    continue
                err_body = exc.read().decode("utf-8", errors="replace")
                raise BloggerAPIError(
                    f"Blogger API {method} {path} failed (HTTP {exc.code}): {err_body[:400]}"
                ) from exc
            except Exception as exc:
                raise BloggerAPIError(f"Blogger API request error: {exc}") from exc
        raise BloggerAPIError(f"Blogger API {method} {path} failed after retries.")

    def get_blog(self, blog_id: str) -> dict[str, Any]:
        return self._request("GET", f"/blogs/{blog_id}")

    def get_blog_by_url(self, blog_url: str) -> dict[str, Any]:
        return self._request("GET", "/blogs/byurl", params={"url": blog_url})

    def list_posts(
        self,
        blog_id: str,
        max_results: int = 50,
        status: str | None = "live",
        fetch_bodies: bool = False,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "maxResults": min(max_results, 500),
            "fetchBodies": "true" if fetch_bodies else "false",
        }
        if status:
            params["status"] = status
        res = self._request("GET", f"/blogs/{blog_id}/posts", params=params)
        return res.get("items", [])

    def create_post(
        self,
        blog_id: str,
        title: str,
        content_html: str,
        labels: list[str] | None = None,
        is_draft: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "kind": "blogger#post",
            "blog": {"id": str(blog_id)},
            "title": title,
            "content": content_html,
        }
        if labels:
            payload["labels"] = [lbl.strip() for lbl in labels if lbl.strip()]
        params = {"isDraft": "true"} if is_draft else {"isDraft": "false"}
        return self._request("POST", f"/blogs/{blog_id}/posts", params=params, body=payload)

    def publish_draft_post(self, blog_id: str, post_id: str) -> dict[str, Any]:
        return self._request("POST", f"/blogs/{blog_id}/posts/{post_id}/publish")

    def get_post(self, blog_id: str, post_id: str) -> dict[str, Any]:
        return self._request("GET", f"/blogs/{blog_id}/posts/{post_id}")

    def patch_post(self, blog_id: str, post_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._request("PATCH", f"/blogs/{blog_id}/posts/{post_id}", body=body)

    def list_pages(self, blog_id: str, status: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"fetchBodies": "false"}
        if status:
            params["status"] = status
        res = self._request("GET", f"/blogs/{blog_id}/pages", params=params)
        return res.get("items", [])

    def create_page(
        self,
        blog_id: str,
        title: str,
        content_html: str,
        is_draft: bool = False,
    ) -> dict[str, Any]:
        payload = {
            "kind": "blogger#page",
            "blog": {"id": str(blog_id)},
            "title": title,
            "content": content_html,
        }
        params = {"isDraft": "true"} if is_draft else {"isDraft": "false"}
        return self._request("POST", f"/blogs/{blog_id}/pages", params=params, body=payload)

    def update_page(
        self,
        blog_id: str,
        page_id: str,
        title: str,
        content_html: str,
    ) -> dict[str, Any]:
        payload = {
            "kind": "blogger#page",
            "id": str(page_id),
            "blog": {"id": str(blog_id)},
            "title": title,
            "content": content_html,
        }
        return self._request("PUT", f"/blogs/{blog_id}/pages/{page_id}", body=payload)

    def delete_post(self, blog_id: str, post_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/blogs/{blog_id}/posts/{post_id}")

    def delete_page(self, blog_id: str, page_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/blogs/{blog_id}/pages/{page_id}")
