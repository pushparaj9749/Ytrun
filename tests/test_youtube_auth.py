import contextlib
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs

from scripts.check_youtube_auth import TOKEN_ENDPOINT, check_auth, main

FAKE = {'YOUTUBE_CLIENT_ID': 'fake-client', 'YOUTUBE_CLIENT_SECRET': 'fake-secret',
        'YOUTUBE_REFRESH_TOKEN': 'fake-refresh'}


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, limit): return self.payload[:limit]


class FakeOpener:
    def __init__(self, payload=None, status=200, error=None):
        self.payload, self.status, self.error = payload, status, error
        self.request = None
        self.timeout = None
    def open(self, request, timeout):
        self.request, self.timeout = request, timeout
        if self.error: raise self.error
        return FakeResponse(self.payload, self.status)


class AuthTests(unittest.TestCase):
    def test_success_and_request(self):
        fake = FakeOpener(json.dumps({'access_token': 'fake-access', 'token_type': 'Bearer', 'expires_in': 3600}).encode())
        ok, message = check_auth(FAKE, fake)
        self.assertTrue(ok)
        self.assertEqual(fake.request.full_url, TOKEN_ENDPOINT)
        self.assertEqual(fake.request.get_method(), 'POST')
        self.assertEqual(fake.timeout, 20)
        body = parse_qs(fake.request.data.decode())
        self.assertEqual(body['grant_type'], ['refresh_token'])
        self.assertEqual(body['client_id'], [FAKE['YOUTUBE_CLIENT_ID']])
        self.assertEqual(body['client_secret'], [FAKE['YOUTUBE_CLIENT_SECRET']])
        self.assertEqual(body['refresh_token'], [FAKE['YOUTUBE_REFRESH_TOKEN']])
        for secret in (*FAKE.values(), 'fake-access'): self.assertNotIn(secret, message)
        self.assertIn('not tested', message)

    def test_missing_does_not_call_endpoint(self):
        fake = FakeOpener(error=AssertionError('must not call'))
        ok, msg = check_auth({'YOUTUBE_CLIENT_ID': 'x'}, fake)
        self.assertFalse(ok)
        self.assertIn('YOUTUBE_REFRESH_TOKEN', msg)
        self.assertIsNone(fake.request)

    def test_invalid_responses(self):
        for body in (b'not json', b'[]', b'{}', b'{"access_token":"fake-access","token_type":"Bearer","expires_in":true}',
                     b'{"access_token":"","token_type":"Bearer","expires_in":3600}',
                     b'{"access_token":"fake-access","token_type":"Other","expires_in":3600}',
                     b'x' * 65537, b'\xff'):
            with self.subTest(body=body[:30]):
                ok, message = check_auth(FAKE, FakeOpener(body))
                self.assertFalse(ok)
                self.assertNotIn('fake-access', message)

    def test_http_network_and_exception_are_redacted(self):
        for exc in (HTTPError(TOKEN_ENDPOINT, 400, 'fake-secret fake-refresh', {}, None),
                    URLError('fake-secret'), RuntimeError('fake-refresh')):
            ok, message = check_auth(FAKE, FakeOpener(error=exc))
            self.assertFalse(ok)
            for secret in FAKE.values(): self.assertNotIn(secret, message)
        self.assertFalse(check_auth(FAKE, FakeOpener(b'{}', status=302))[0])

    def test_exit_codes_and_output(self):
        out, err = io.StringIO(), io.StringIO()
        with patch('scripts.check_youtube_auth.check_auth', return_value=(True, 'safe success')), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(main(), 0)
        self.assertEqual(out.getvalue().strip(), 'safe success')
        with patch('scripts.check_youtube_auth.check_auth', return_value=(False, 'safe failure')), contextlib.redirect_stderr(err):
            self.assertEqual(main(), 1)
        self.assertIn('safe failure', err.getvalue())

    def test_redirects_refused(self):
        from scripts.check_youtube_auth import RejectRedirects
        self.assertIsNone(RejectRedirects().redirect_request(None, None, 302, '', {}, 'https://example.org/'))


if __name__ == '__main__': unittest.main()
