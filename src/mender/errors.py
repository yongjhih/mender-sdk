"""Exceptions raised by the Mender SDK."""

from __future__ import annotations

import httpx


class MenderError(Exception):
    """Base class for every error raised by this SDK."""


class NotAuthenticatedError(MenderError):
    """Raised when an authenticated endpoint is called without a token."""


class MenderAPIError(MenderError):
    """The Mender server answered with a non-2xx status code.

    Attributes:
        status_code: HTTP status code returned by the server.
        message: The ``error`` field of the Mender error body, or the raw text.
        request_id: The ``request_id`` Mender attaches to errors, when present.
        response: The underlying :class:`httpx.Response`.
    """

    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        request_id: str | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        self.status_code = status_code
        self.message = message
        self.request_id = request_id
        self.response = response
        suffix = f" (request_id={request_id})" if request_id else ""
        super().__init__(f"HTTP {status_code}: {message}{suffix}")

    @classmethod
    def from_response(cls, response: httpx.Response) -> MenderAPIError:
        message = response.text or response.reason_phrase
        request_id: str | None = response.headers.get("X-Men-Requestid")
        try:
            body = response.json()
        except ValueError:
            body = None
        if isinstance(body, dict):
            if body.get("error"):
                message = str(body["error"])
            request_id = body.get("request_id") or request_id
        error_cls = AuthenticationError if response.status_code == 401 else cls
        return error_cls(response.status_code, message, request_id=request_id, response=response)


class AuthenticationError(MenderAPIError):
    """HTTP 401: bad credentials or an expired/invalid token."""
