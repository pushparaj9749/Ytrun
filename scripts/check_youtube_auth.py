#!/usr/bin/env python3
"""Check Google OAuth refresh-token exchange without exposing credentials.

This performs only a token exchange; it does not access or modify a YouTube
channel, check permissions, or guarantee that an upload would succeed.
"""
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

TOKEN_ENDPOINT = 'https://oauth2.googleapis.com/token'
REQUIRED = ('YOUTUBE_CLIENT_ID', 'YOUTUBE_CLIENT_SECRET', 'YOUTUBE_REFRESH_TOKEN')
MAX_RESPONSE_BYTES = 65536


class RejectRedirects(HTTPRedirectHandler):
    """Never forward OAuth credentials to a redirect destination."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check_auth(environ=None, opener=None):
    """Return (success, safe message); never include response bodies or exceptions."""
    env = os.environ if environ is None else environ
    missing = [name for name in REQUIRED if not isinstance(env.get(name), str) or not env[name].strip()]
    if missing:
        return False, 'Missing required environment variables: ' + ', '.join(missing)
    payload = urlencode({'client_id': env['YOUTUBE_CLIENT_ID'],
                         'client_secret': env['YOUTUBE_CLIENT_SECRET'],
                         'refresh_token': env['YOUTUBE_REFRESH_TOKEN'],
                         'grant_type': 'refresh_token'}).encode('utf-8')
    request = Request(TOKEN_ENDPOINT, data=payload, method='POST',
                      headers={'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'})
    try:
        client = opener if opener is not None else build_opener(RejectRedirects())
        with client.open(request, timeout=20) as response:
            if response.status != 200:
                return False, 'OAuth exchange failed: token endpoint returned a non-success status.'
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return False, 'OAuth exchange failed: token response was too large.'
        data = json.loads(body.decode('utf-8'))
        if not isinstance(data, dict):
            return False, 'OAuth exchange failed: invalid token response.'
        token, token_type, expires = data.get('access_token'), data.get('token_type'), data.get('expires_in')
        if (not isinstance(token, str) or not token.strip() or
                not isinstance(token_type, str) or token_type.lower() != 'bearer' or
                type(expires) is not int or expires <= 0):
            return False, 'OAuth exchange failed: invalid token response.'
        return True, 'OAuth refresh-token exchange succeeded. Channel access and upload permissions were not tested.'
    except HTTPError:
        return False, 'OAuth exchange failed: token endpoint rejected the request.'
    except (URLError, TimeoutError, OSError):
        return False, 'OAuth exchange failed: network or TLS error.'
    except (ValueError, UnicodeError):
        return False, 'OAuth exchange failed: invalid token response.'
    except Exception:
        # Never print exception text, traceback or response body; these can contain secrets.
        return False, 'OAuth exchange failed: unexpected error.'


def main():
    success, message = check_auth()
    print(message, file=sys.stdout if success else sys.stderr)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
