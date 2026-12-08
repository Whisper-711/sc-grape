"""Single integration point with the degree36 framework.

Production uses ``degree36.core.http_action_base.HttpActionBase`` (degree36 0.4
contract).  The fallback at the bottom of this module exists *only* so that the
pre-migration CLI keeps working in environments where degree36 is not
installed; it does not emulate any framework component.
"""

from __future__ import annotations

try:  # pragma: no cover - exercised implicitly by the import environment
    from degree36.core.http_action_base import HttpActionBase

    DEGREE36_AVAILABLE = True
except ModuleNotFoundError as error:  # pragma: no cover - framework absent
    # Fall back only when the top-level degree36 package is absent.  If
    # degree36 is installed but this module path/symbol is missing, the
    # installation is incompatible and must surface instead of being masked.
    if error.name != "degree36":
        raise

    DEGREE36_AVAILABLE = False

    class HttpActionBase:  # type: ignore[no-redef]
        """Minimal stand-in: dispatch ``run()`` to ``on_run()``.

        This mirrors the documented Action contract (``run()`` returns None)
        without emulating downloaders, DAOs, checkers or dumpers.
        """

        def run(self):
            return self.on_run()


__all__ = ["DEGREE36_AVAILABLE", "HttpActionBase"]
