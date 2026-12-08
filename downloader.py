"""HTTP adapter for the OpenRouter model-activity endpoint.

The legacy script configured ``requests.Session`` directly
(``trust_env = False``, empty proxies, 30 s timeout, no retries and the default
certificate verification).  degree36's built-in ``RequestsDownloader`` hard-codes
``verify=False`` and retries request exceptions, so using it would silently
change the original behaviour.  This project-level adapter keeps the legacy
semantics explicit instead.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import requests

from settings import API_URL, DEFAULT_VARIANT, REQUEST_TIMEOUT, USER_AGENT


class OpenRouterActivityDownloader:
    """Single GET request against the OpenRouter activity endpoint."""

    def __init__(
        self,
        session: Optional[requests.Session] = None,
        *,
        timeout: float = REQUEST_TIMEOUT,
        user_agent: str = USER_AGENT,
        url: str = API_URL,
    ) -> None:
        self._owns_session = session is None
        self.session = session if session is not None else self._build_session()
        self.timeout = timeout
        self.user_agent = user_agent
        self.url = url

    @staticmethod
    def _build_session() -> requests.Session:
        session = requests.Session()
        session.trust_env = False
        session.proxies = {}
        return session

    def build_headers(self, permaslug: str) -> Dict[str, str]:
        return {
            "accept": "*/*",
            "referer": "https://openrouter.ai/{}/activity".format(permaslug),
            "user-agent": self.user_agent,
        }

    @staticmethod
    def build_params(permaslug: str, variant: str = DEFAULT_VARIANT) -> Dict[str, str]:
        return {
            "permaslug": permaslug,
            "variant": variant,
        }

    def download(self, permaslug: str, variant: str = DEFAULT_VARIANT) -> Any:
        """Fetch the raw response.

        No ``raise_for_status`` and no retry loop: the legacy script printed the
        status code and attempted ``response.json()`` regardless of the status.
        """

        return self.session.get(
            self.url,
            params=self.build_params(permaslug, variant),
            headers=self.build_headers(permaslug),
            timeout=self.timeout,
        )

    def close(self) -> None:
        """Close the session only when this adapter created it."""

        if self._owns_session:
            self.session.close()


__all__ = ["OpenRouterActivityDownloader"]
