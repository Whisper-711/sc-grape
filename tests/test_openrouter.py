"""Offline acceptance tests for the migrated OpenRouter collector.

The transport boundary (``requests.Session``) is faked; no network access is
performed.  The tests assert the legacy stdout/filename/JSON contract and the
degree36 wiring of Action/Downloader/settings.
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
# Put the project root first so the flat degree36 modules (action.py,
# settings.py, ...) cannot be shadowed by same-named third-party packages.
_ROOT_STR = str(ROOT)
_ADDED_ROOT_TO_SYS_PATH = _ROOT_STR not in sys.path
if _ADDED_ROOT_TO_SYS_PATH:
    sys.path.insert(0, _ROOT_STR)

import framework  # noqa: E402
import openrouter  # noqa: E402
from action import (  # noqa: E402
    OpenRouterActivityAction,
    build_filename,
    render_error,
    render_success,
)
from downloader import OpenRouterActivityDownloader  # noqa: E402
from settings import (  # noqa: E402
    API_URL,
    DEFAULT_PERMASLUG,
    DEFAULT_VARIANT,
    PATHS,
    PREVIEW_CHARS,
    PROJECT_NAME,
    REQUEST_TIMEOUT,
    USER_AGENT,
)

# Do not leave the repository root on sys.path for unrelated test modules.
if _ADDED_ROOT_TO_SYS_PATH:
    try:
        sys.path.remove(_ROOT_STR)
    except ValueError:  # pragma: no cover - defensive
        pass

FIXED_NOW = datetime(2026, 1, 2, 3, 4, 5)
FIXED_STAMP = "20260102_030405"
DEFAULT_FILENAME = "gpt4o_mini_transcribe_activity_{}.json".format(FIXED_STAMP)
BODY = '{"data": [1, 2, 3]}'
PAYLOAD = {"data": [1, 2, 3]}


class FakeResponse:
    def __init__(
        self,
        status_code=200,
        payload=None,
        text=None,
        json_error=None,
    ):
        self.status_code = status_code
        self._payload = PAYLOAD if payload is None else payload
        self.text = BODY if text is None else text
        self._json_error = json_error

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response if response is not None else FakeResponse()
        self.error = error
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {
                "url": url,
                "params": params,
                "headers": headers,
                "timeout": timeout,
            }
        )
        if self.error is not None:
            raise self.error
        return self.response


class FakeDownloader:
    def __init__(self, *args, **kwargs):
        self.init_args = args
        self.init_kwargs = kwargs
        self.calls = []

    def download(self, permaslug, variant):
        self.calls.append((permaslug, variant))
        return FakeResponse()


class RecordingDownloader(FakeDownloader):
    """Keeps the instance created by ``openrouter.main`` for assertions."""

    instances = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        RecordingDownloader.instances.append(self)


class FailingDownloader:
    def __init__(self, *args, **kwargs):
        pass

    def download(self, permaslug, variant):
        raise RuntimeError("boom")


class SettingsTests(unittest.TestCase):
    def test_settings_expose_degree36_project_contract(self):
        self.assertEqual(PROJECT_NAME, "sc_grape")
        self.assertEqual(DEFAULT_PERMASLUG, "openai/gpt-4o-mini-transcribe")
        self.assertEqual(DEFAULT_VARIANT, "standard")
        self.assertEqual(REQUEST_TIMEOUT, 30)
        self.assertEqual(PREVIEW_CHARS, 1000)
        self.assertIn("Mozilla/5.0", USER_AGENT)
        self.assertTrue(API_URL.endswith("/model-activity"))
        self.assertIsInstance(PATHS, dict)
        self.assertEqual(PATHS["base"], ROOT)

    def test_action_uses_the_real_degree36_base_when_installed(self):
        if not framework.DEGREE36_AVAILABLE:
            self.skipTest("degree36 is not installed in this environment")
        from degree36.core.http_action_base import HttpActionBase

        self.assertIn(HttpActionBase, OpenRouterActivityAction.__mro__)


class FilenameTests(unittest.TestCase):
    def test_default_model_keeps_legacy_filename(self):
        self.assertEqual(build_filename(DEFAULT_PERMASLUG, FIXED_NOW), DEFAULT_FILENAME)

    def test_other_models_get_deterministic_filename(self):
        self.assertEqual(
            build_filename("x-ai/grok-4.3-20260430", FIXED_NOW),
            "grok_4_3_20260430_activity_{}.json".format(FIXED_STAMP),
        )


class RenderingTests(unittest.TestCase):
    def test_success_block_matches_legacy_stdout(self):
        expected = (
            "=" * 60
            + "\n"
            + "状态码: 200\n"
            + "=" * 60
            + "\n"
            + "\n前1000字符:\n\n"
            + BODY
            + "\n"
            + "\n数据已保存到: {}\n".format(DEFAULT_FILENAME)
        )
        self.assertEqual(
            render_success(200, BODY, DEFAULT_FILENAME, 1000),
            expected,
        )

    def test_preview_chars_truncates_body_and_label(self):
        rendered = render_success(200, "abcdef", "out.json", 3)
        self.assertIn("前3字符", rendered)
        self.assertIn("\nabc\n", rendered)
        self.assertNotIn("abcd", rendered)

    def test_error_block_matches_legacy_stdout(self):
        self.assertEqual(render_error(RuntimeError("boom")), "\n请求失败:\nboom\n")


class DownloaderTests(unittest.TestCase):
    def test_session_keeps_legacy_transport_settings(self):
        downloader = OpenRouterActivityDownloader()
        try:
            self.assertIs(downloader.session.trust_env, False)
            self.assertEqual(downloader.session.proxies, {})
            # Legacy requests default: certificate verification stays enabled.
            self.assertIs(downloader.session.verify, True)
        finally:
            downloader.close()

    def test_adapter_created_session_is_closed(self):
        session = FakeSession()
        session.close = mock.Mock()
        with mock.patch("downloader.requests.Session", return_value=session):
            downloader = OpenRouterActivityDownloader()

        self.assertTrue(downloader._owns_session)
        downloader.close()

        session.close.assert_called_once()

    def test_injected_session_is_never_closed_by_the_adapter(self):
        session = FakeSession()
        session.close = mock.Mock()
        downloader = OpenRouterActivityDownloader(session=session)
        downloader.close()
        session.close.assert_not_called()

    def test_request_shape_matches_legacy_script(self):
        session = FakeSession()
        downloader = OpenRouterActivityDownloader(session=session, timeout=30)

        downloader.download(DEFAULT_PERMASLUG)

        self.assertEqual(len(session.calls), 1)
        call = session.calls[0]
        self.assertEqual(call["url"], API_URL)
        self.assertEqual(
            call["params"],
            {"permaslug": DEFAULT_PERMASLUG, "variant": DEFAULT_VARIANT},
        )
        self.assertEqual(
            call["headers"],
            {
                "accept": "*/*",
                "referer": "https://openrouter.ai/{}/activity".format(
                    DEFAULT_PERMASLUG
                ),
                "user-agent": USER_AGENT,
            },
        )
        self.assertEqual(call["timeout"], 30)

    def test_custom_permaslug_and_variant_are_sent(self):
        session = FakeSession()
        downloader = OpenRouterActivityDownloader(session=session)

        downloader.download("x-ai/grok-4.3-20260430", variant="standard")

        call = session.calls[0]
        self.assertEqual(
            call["params"]["permaslug"], "x-ai/grok-4.3-20260430"
        )
        self.assertEqual(call["params"]["variant"], "standard")
        self.assertEqual(
            call["headers"]["referer"],
            "https://openrouter.ai/x-ai/grok-4.3-20260430/activity",
        )

    def test_custom_timeout_is_used_for_the_request(self):
        session = FakeSession()
        downloader = OpenRouterActivityDownloader(session=session, timeout=2.5)

        downloader.download(DEFAULT_PERMASLUG)

        self.assertEqual(session.calls[0]["timeout"], 2.5)

    def test_download_propagates_transport_errors_for_the_action_to_report(self):
        session = FakeSession(error=RuntimeError("network down"))
        downloader = OpenRouterActivityDownloader(session=session)
        with self.assertRaises(RuntimeError):
            downloader.download(DEFAULT_PERMASLUG)


class ActionTests(unittest.TestCase):
    def test_success_writes_legacy_json_and_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = FakeSession(FakeResponse())
            downloader = OpenRouterActivityDownloader(session=session)
            stdout = io.StringIO()
            action = OpenRouterActivityAction(
                downloader=downloader,
                output_dir=Path(tmp),
                stdout=stdout,
                clock=lambda: FIXED_NOW,
            )

            action.run()

            output_path = Path(tmp) / DEFAULT_FILENAME
            self.assertTrue(output_path.exists())
            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                json.dumps(PAYLOAD, ensure_ascii=False, indent=2),
            )
            self.assertEqual(
                stdout.getvalue(),
                (
                    "=" * 60
                    + "\n"
                    + "状态码: 200\n"
                    + "=" * 60
                    + "\n"
                    + "\n前1000字符:\n\n"
                    + BODY
                    + "\n"
                    + "\n数据已保存到: {}\n".format(DEFAULT_FILENAME)
                ),
            )
            self.assertIsNotNone(action.snapshot)
            self.assertEqual(action.snapshot.filename, DEFAULT_FILENAME)
            self.assertEqual(action.snapshot.status_code, 200)
            self.assertEqual(action.snapshot.payload, PAYLOAD)

    def test_non_200_response_is_still_parsed_and_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = FakeSession(FakeResponse(status_code=404))
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(session=session),
                output_dir=Path(tmp),
                stdout=io.StringIO(),
                clock=lambda: FIXED_NOW,
            )

            action.run()

            self.assertTrue((Path(tmp) / DEFAULT_FILENAME).exists())
            self.assertIn("状态码: 404", action.stdout.getvalue())

    def test_request_failure_prints_legacy_error_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = FakeSession(error=RuntimeError("boom"))
            stdout = io.StringIO()
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(session=session),
                output_dir=Path(tmp),
                stdout=stdout,
                clock=lambda: FIXED_NOW,
            )

            action.run()

            self.assertEqual(stdout.getvalue(), "\n请求失败:\nboom\n")
            self.assertEqual(list(Path(tmp).iterdir()), [])
            self.assertIsNone(action.snapshot)

    def test_json_parse_failure_keeps_banner_then_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            response = FakeResponse(json_error=ValueError("bad json"))
            stdout = io.StringIO()
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(session=FakeSession(response)),
                output_dir=Path(tmp),
                stdout=stdout,
                clock=lambda: FIXED_NOW,
            )

            action.run()

            rendered = stdout.getvalue()
            self.assertTrue(rendered.startswith("=" * 60))
            self.assertIn("状态码: 200", rendered)
            # The legacy script only printed the saved line after a successful
            # write, so a parse failure must never claim the file was saved.
            self.assertNotIn("数据已保存到", rendered)
            self.assertTrue(rendered.endswith("\n请求失败:\nbad json\n"))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_run_returns_none_like_degree36_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(session=FakeSession()),
                output_dir=Path(tmp),
                stdout=io.StringIO(),
                clock=lambda: FIXED_NOW,
            )
            self.assertIsNone(action.run())

    def test_printed_filename_always_matches_the_written_file(self):
        # The clock advances between calls; the action must read it once so the
        # printed name and the actual file cannot disagree.
        ticks = iter(
            [
                FIXED_NOW,
                datetime(2026, 1, 2, 3, 4, 6),
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(session=FakeSession()),
                output_dir=Path(tmp),
                stdout=stdout,
                clock=lambda: next(ticks),
            )

            action.run()

            self.assertTrue((Path(tmp) / DEFAULT_FILENAME).exists())
            self.assertIn(
                "数据已保存到: {}".format(DEFAULT_FILENAME),
                stdout.getvalue(),
            )

    def test_owned_session_is_closed_after_run(self):
        session = FakeSession()
        session.close = mock.Mock()
        downloader = OpenRouterActivityDownloader(session=session)
        # A session created by the adapter (not injected by the caller) is owned
        # by the adapter and must be closed explicitly.
        downloader._owns_session = True

        with tempfile.TemporaryDirectory() as tmp:
            action = OpenRouterActivityAction(
                downloader=downloader,
                output_dir=Path(tmp),
                stdout=io.StringIO(),
                clock=lambda: FIXED_NOW,
            )
            action.run()

        session.close.assert_called_once()

    def test_injected_session_is_left_open(self):
        session = FakeSession()
        session.close = mock.Mock()
        downloader = OpenRouterActivityDownloader(session=session)

        with tempfile.TemporaryDirectory() as tmp:
            action = OpenRouterActivityAction(
                downloader=downloader,
                output_dir=Path(tmp),
                stdout=io.StringIO(),
                clock=lambda: FIXED_NOW,
            )
            action.run()

        session.close.assert_not_called()

    def test_owned_session_is_closed_even_when_the_request_fails(self):
        session = FakeSession(error=RuntimeError("boom"))
        session.close = mock.Mock()
        downloader = OpenRouterActivityDownloader(session=session)
        downloader._owns_session = True

        with tempfile.TemporaryDirectory() as tmp:
            action = OpenRouterActivityAction(
                downloader=downloader,
                output_dir=Path(tmp),
                stdout=io.StringIO(),
                clock=lambda: FIXED_NOW,
            )
            action.run()

        session.close.assert_called_once()

    def test_non_ascii_payload_is_saved_unescaped(self):
        payload = {"label": "中文标签", "data": [1]}
        body = json.dumps(payload, ensure_ascii=False)

        with tempfile.TemporaryDirectory() as tmp:
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(
                    session=FakeSession(FakeResponse(payload=payload, text=body))
                ),
                output_dir=Path(tmp),
                stdout=io.StringIO(),
                clock=lambda: FIXED_NOW,
            )

            action.run()

            written = (Path(tmp) / DEFAULT_FILENAME).read_text(encoding="utf-8")
            self.assertIn("中文标签", written)
            self.assertNotIn("\\u4e2d", written)

    def test_default_preview_prints_exactly_1000_characters(self):
        body = "x" * 1500

        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(
                    session=FakeSession(
                        FakeResponse(text=body, payload={"ok": True})
                    )
                ),
                output_dir=Path(tmp),
                stdout=stdout,
                clock=lambda: FIXED_NOW,
            )

            action.run()

            rendered = stdout.getvalue()
            self.assertIn("\n前1000字符:\n\n", rendered)
            self.assertIn("x" * 1000 + "\n", rendered)
            self.assertNotIn("x" * 1001, rendered)

    def test_write_failure_never_claims_the_file_was_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "not-a-directory"
            blocker.write_text("x", encoding="utf-8")
            stdout = io.StringIO()
            action = OpenRouterActivityAction(
                downloader=OpenRouterActivityDownloader(session=FakeSession()),
                output_dir=blocker,
                stdout=stdout,
                clock=lambda: FIXED_NOW,
            )

            action.run()

            self.assertIn("请求失败:", stdout.getvalue())
            self.assertNotIn("数据已保存到", stdout.getvalue())
            self.assertIsNone(action.snapshot)


class CliTests(unittest.TestCase):
    def test_parser_defaults_match_legacy_values(self):
        args = openrouter.build_parser().parse_args([])
        self.assertEqual(args.permaslug, DEFAULT_PERMASLUG)
        self.assertEqual(args.variant, DEFAULT_VARIANT)
        self.assertIsNone(args.output_dir)
        self.assertEqual(args.timeout, REQUEST_TIMEOUT)
        self.assertEqual(args.preview_chars, PREVIEW_CHARS)

    def test_timeout_defaults_to_thirty_seconds(self):
        args = openrouter.build_parser().parse_args([])
        self.assertEqual(args.timeout, 30)

    def test_timeout_accepts_fractional_seconds(self):
        args = openrouter.build_parser().parse_args(["--timeout", "2.5"])
        self.assertEqual(args.timeout, 2.5)

    def test_timeout_rejects_non_positive_and_non_finite_values(self):
        for value in ("0", "-1", "nan", "inf"):
            with self.subTest(value=value):
                stderr = io.StringIO()
                with redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as caught:
                        openrouter.build_parser().parse_args(
                            ["--timeout", value]
                        )

                self.assertEqual(caught.exception.code, 2)
                self.assertIn("timeout", stderr.getvalue())

    def test_timeout_rejects_non_numeric_values(self):
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as caught:
                openrouter.build_parser().parse_args(["--timeout", "abc"])

        self.assertEqual(caught.exception.code, 2)
        self.assertIn("timeout must be a number", stderr.getvalue())

    def test_cli_default_timeout_is_forwarded_to_downloader(self):
        RecordingDownloader.instances = []
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch(
                "openrouter.OpenRouterActivityDownloader", RecordingDownloader
            ):
                with mock.patch("action.datetime") as fake_datetime:
                    fake_datetime.now.return_value = FIXED_NOW
                    with redirect_stdout(io.StringIO()):
                        exit_code = openrouter.main(["--output-dir", tmp])

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(RecordingDownloader.instances), 1)
        self.assertEqual(
            RecordingDownloader.instances[0].init_kwargs["timeout"],
            REQUEST_TIMEOUT,
        )

    def test_no_argument_cli_writes_snapshot_to_current_directory(self):
        previous_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            stdout = io.StringIO()
            try:
                with mock.patch(
                    "openrouter.OpenRouterActivityDownloader", FakeDownloader
                ):
                    with mock.patch("action.datetime") as fake_datetime:
                        fake_datetime.now.return_value = FIXED_NOW
                        with redirect_stdout(stdout):
                            exit_code = openrouter.main([])
            finally:
                os.chdir(previous_cwd)

            self.assertEqual(exit_code, 0)
            self.assertTrue((Path(tmp) / DEFAULT_FILENAME).exists())
            self.assertIn("数据已保存到: {}".format(DEFAULT_FILENAME), stdout.getvalue())

    def test_cli_forwards_optional_arguments(self):
        RecordingDownloader.instances = []
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with mock.patch(
                "openrouter.OpenRouterActivityDownloader", RecordingDownloader
            ):
                with mock.patch("action.datetime") as fake_datetime:
                    fake_datetime.now.return_value = FIXED_NOW
                    with redirect_stdout(stdout):
                        exit_code = openrouter.main(
                            [
                                "--permaslug",
                                "x-ai/grok-4.3-20260430",
                                "--variant",
                                "standard",
                                "--output-dir",
                                tmp,
                                "--timeout",
                                "12",
                                "--preview-chars",
                                "7",
                            ]
                        )

            self.assertEqual(exit_code, 0)
            self.assertEqual(len(RecordingDownloader.instances), 1)
            downloader = RecordingDownloader.instances[0]
            self.assertEqual(downloader.init_kwargs["timeout"], 12)
            self.assertEqual(
                downloader.calls,
                [("x-ai/grok-4.3-20260430", "standard")],
            )
            self.assertIn("前7字符", stdout.getvalue())
            self.assertIn('\n{"data"\n', stdout.getvalue())
            self.assertNotIn(BODY, stdout.getvalue())
            self.assertTrue(
                (
                    Path(tmp)
                    / "grok_4_3_20260430_activity_{}.json".format(FIXED_STAMP)
                ).exists()
            )

    def test_main_request_failure_returns_zero_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with mock.patch(
                "openrouter.OpenRouterActivityDownloader", FailingDownloader
            ):
                with redirect_stdout(stdout):
                    exit_code = openrouter.main(["--output-dir", tmp])

            self.assertEqual(exit_code, 0)
            self.assertEqual(stdout.getvalue(), "\n请求失败:\nboom\n")
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
