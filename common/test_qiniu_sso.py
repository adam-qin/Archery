from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from common.authenticate.qiniu_sso import (
    QiniuSSOError,
    _email_to_username,
    _fetch_user_email,
)


class QiniuSSOValidationTests(SimpleTestCase):
    def test_username_allows_all_ascii_digits(self):
        self.assertEqual(_email_to_username("user012456789@qiniu.com"), "user012456789")

    def test_username_rejects_reserved_names(self):
        with self.assertRaises(QiniuSSOError):
            _email_to_username("admin@qiniu.com")

    @override_settings(QINIU_SSO_SECRET="a" * 32, QINIU_SSO_CLIENT_ID="client", QINIU_SSO_HOST="https://sso.example.com", QINIU_SSO_ALLOWED_EMAIL_DOMAINS=["example.com"])
    @patch("common.authenticate.qiniu_sso.decrypt_qiniu_token", return_value="token")
    @patch("common.authenticate.qiniu_sso.requests.get")
    def test_fetch_user_email_uses_configured_domain(self, get, _decrypt):
        response = Mock()
        response.json.return_value = {"data": {"email": "alice@example.com"}}
        response.raise_for_status.return_value = None
        get.return_value = response

        self.assertEqual(_fetch_user_email("encrypted"), "alice@example.com")

    @override_settings(QINIU_SSO_SECRET="a" * 32, QINIU_SSO_CLIENT_ID="client", QINIU_SSO_HOST="https://sso.example.com", QINIU_SSO_ALLOWED_EMAIL_DOMAINS=["example.com"])
    @patch("common.authenticate.qiniu_sso.decrypt_qiniu_token", return_value="token")
    @patch("common.authenticate.qiniu_sso.requests.get")
    def test_fetch_user_email_rejects_unconfigured_domain(self, get, _decrypt):
        response = Mock()
        response.json.return_value = {"data": {"email": "alice@evil.example"}}
        response.raise_for_status.return_value = None
        get.return_value = response

        with self.assertRaises(QiniuSSOError):
            _fetch_user_email("encrypted")
