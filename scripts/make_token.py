#!/usr/bin/env python3
"""Generate a signed development JWT for the loan service.

    export JWT_SECRET=$(openssl rand -hex 32)
    python3 scripts/make_token.py --role admin
    python3 scripts/make_token.py --role member --sub alice

The secret is read from the environment only; it is never written to disk or to Git.
"""
import argparse
import os
import sys
import time

import jwt

DEFAULT_ISSUER = "scm-4046-auth"
DEFAULT_AUDIENCE = "scm-4046-loan-api"


def make_token(secret: str, role: str = "member", sub: str = "dev-user",
               issuer: str = DEFAULT_ISSUER, audience: str = DEFAULT_AUDIENCE,
               ttl: int = 3600) -> str:
    now = int(time.time())
    claims = {"sub": sub, "role": role, "iss": issuer, "aud": audience,
              "iat": now, "exp": now + ttl}
    return jwt.encode(claims, secret, algorithm="HS256")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--role", choices=["admin", "member"], default="member")
    parser.add_argument("--sub", default=None, help="subject (default: <role>-user)")
    parser.add_argument("--ttl", type=int, default=3600, help="lifetime in seconds")
    parser.add_argument("--issuer", default=DEFAULT_ISSUER)
    parser.add_argument("--audience", default=DEFAULT_AUDIENCE)
    args = parser.parse_args()
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        print("error: set JWT_SECRET in the environment first", file=sys.stderr)
        return 1
    print(make_token(secret, args.role, args.sub or f"{args.role}-user",
                     args.issuer, args.audience, args.ttl))
    return 0


if __name__ == "__main__":
    sys.exit(main())
