import urllib.parse
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from channels.db import database_sync_to_async
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

User = get_user_model()


@database_sync_to_async
def get_user_from_token(token_string):
    if not token_string:
        return AnonymousUser()
    try:
        token = AccessToken(token_string)
        user_id = token.get('user_id')
        if not user_id:
            return AnonymousUser()
        return User.objects.get(id=user_id, is_active=True)
    except (InvalidToken, TokenError, User.DoesNotExist, Exception):
        return AnonymousUser()


class JWTAuthMiddleware:
    """
    ASGI middleware for Django Channels to authenticate WebSocket connections via JWT.
    Looks for the token in:
    1. Query string: ?token=<jwt_access_token>
    2. Authorization header: Bearer <jwt_access_token>
    3. Sec-WebSocket-Protocol: bearer.<jwt_access_token>
    """

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        scope = dict(scope)
        user = scope.get('user')

        if not user or user.is_anonymous:
            token = None

            # 1. Check query string: ?token=...
            query_string = scope.get('query_string', b'').decode('utf-8')
            if query_string:
                query_params = urllib.parse.parse_qs(query_string)
                if 'token' in query_params and query_params['token']:
                    token = query_params['token'][0]

            # 2. Check headers if not found in query string
            if not token and 'headers' in scope:
                headers = dict(scope['headers'])

                # Check Authorization header
                auth_header = headers.get(b'authorization', b'').decode('utf-8')
                if auth_header.startswith('Bearer '):
                    token = auth_header[7:].strip()

                # Check Sec-WebSocket-Protocol
                if not token and b'sec-websocket-protocol' in headers:
                    protocols = [
                        p.strip()
                        for p in headers[b'sec-websocket-protocol'].decode('utf-8').split(',')
                    ]
                    for protocol in protocols:
                        if protocol.startswith('bearer.'):
                            token = protocol[7:].strip()
                            break

            if token:
                scope['user'] = await get_user_from_token(token)
            else:
                scope['user'] = AnonymousUser()

        return await self.inner(scope, receive, send)


def JWTAuthMiddlewareStack(inner):
    return JWTAuthMiddleware(inner)

