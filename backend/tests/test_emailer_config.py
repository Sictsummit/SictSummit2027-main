"""Render-startup regression: the backend must import and start WITHOUT
EMERGENT_EMAIL_KEY (the organizer sends via their own Resend account).
Email failures must be loud (logged + status failed), never crash imports."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
PY = sys.executable


def _run_import_snippet(code: str, env_overrides: dict) -> subprocess.CompletedProcess:
    """Import emailer in a directory WITHOUT backend/.env (Render has none)
    so load_dotenv cannot repopulate stripped variables."""
    import tempfile, shutil
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copy(BACKEND / "emailer.py", tmp / "emailer.py")
        env = {k: v for k, v in os.environ.items()
               if k not in ("EMERGENT_EMAIL_KEY", "EMAIL_FROM_NAME", "RESEND_API_KEY",
                            "RESEND_FROM_ADDRESS", "RESEND_FROM_EMAIL")}
        env.update(env_overrides)
        return subprocess.run([PY, "-c", code], cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class TestEmailerImportsWithoutEmergentKey:
    def test_import_succeeds_without_any_email_config(self):
        r = _run_import_snippet("import emailer; print('OK', emailer.EMAIL_KEY, emailer.EMAIL_FROM_NAME)", {})
        assert r.returncode == 0, r.stderr
        assert "OK None" in r.stdout  # EMAIL_KEY is None, no crash
        assert "SCIT Summit Organizing Team" in r.stdout  # sane default display name

    def test_managed_send_raises_clear_error_without_key(self):
        code = (
            "import asyncio, emailer\n"
            "try:\n"
            "    asyncio.run(emailer._send_via_managed('a@b.com', 's', '<p/>'))\n"
            "    raise SystemExit('FAIL: no error raised')\n"
            "except RuntimeError as e:\n"
            "    assert 'EMERGENT_EMAIL_KEY' in str(e) and 'RESEND' in str(e)\n"
            "    print('PASS')\n"
        )
        r = _run_import_snippet(code, {"RESEND_API_KEY": ""})
        assert r.returncode == 0, r.stderr
        assert "PASS" in r.stdout

    def test_resend_from_email_takes_precedence(self):
        code = "import emailer; assert emailer.RESEND_FROM_ADDRESS == 'hello@sictians.com', emailer.RESEND_FROM_ADDRESS; print('PASS')"
        r = _run_import_snippet(code, {"RESEND_FROM_EMAIL": "hello@sictians.com",
                                       "RESEND_FROM_ADDRESS": "old@example.com"})
        assert r.returncode == 0, r.stderr
        assert "PASS" in r.stdout

    def test_legacy_alias_still_read(self):
        code = "import emailer; assert emailer.RESEND_FROM_ADDRESS == 'legacy@example.com', emailer.RESEND_FROM_ADDRESS; print('PASS')"
        r = _run_import_snippet(code, {"RESEND_FROM_ADDRESS": "legacy@example.com"})
        assert r.returncode == 0, r.stderr
        assert "PASS" in r.stdout

    def test_own_account_routing_with_verified_domain_sender(self):
        """A non-gmail RESEND_FROM_EMAIL routes sends via the organizer's own
        Resend account (no EMERGENT_EMAIL_KEY involved)."""
        code = (
            "import emailer\n"
            "assert emailer.RESEND_API_KEY == 'rk_test'\n"
            "assert not emailer._gmail_blocked()\n"
            "print('PASS')\n"
        )
        r = _run_import_snippet(code, {"RESEND_API_KEY": "rk_test", "RESEND_FROM_EMAIL": "hello@sictians.com"})
        assert r.returncode == 0, r.stderr
        assert "PASS" in r.stdout
