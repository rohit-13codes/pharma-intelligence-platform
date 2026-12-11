"""Verify the loopback staging TLS and secure-cookie boundary."""
import argparse
import json
from pathlib import Path
import socket
import ssl

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("certificate", type=Path)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--port", type=int, default=8443)
    args = parser.parse_args()
    context = ssl.create_default_context(cafile=str(args.certificate))
    with socket.create_connection(("127.0.0.1", args.port), timeout=5) as connection:
        with context.wrap_socket(connection, server_hostname="localhost") as tls:
            protocol = tls.version()
            assert protocol in ("TLSv1.2", "TLSv1.3")
    origin = f"https://localhost:{args.port}"
    account = json.loads(args.fixture.read_text(encoding="utf-8"))["administrator"]
    credentials = {key: account[key] for key in ("username", "password")}
    with httpx.Client(base_url=origin, verify=context, trust_env=False, timeout=10) as api:
        page = api.get("/")
        assert page.status_code == 200 and "<div id=\"root\">" in page.text
        assert page.headers["strict-transport-security"] == "max-age=86400"
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        assert api.get("/api/live").status_code == 200
        assert api.get("/api/health").status_code == 200
        assert api.get("/api/dashboard").status_code == 401
        assert api.post("/api/auth/login", json=credentials, headers={"Origin": "https://other.test"}).status_code == 403
        login = api.post("/api/auth/login", json=credentials, headers={"Origin": origin})
        assert login.status_code == 200
        cookies = login.headers.get_list("set-cookie")
        assert len(cookies) == 2
        assert all({"secure", "httponly", "samesite=strict"} <= set(cookie.lower().split("; ")) for cookie in cookies)
        assert api.get("/api/dashboard").status_code == 200
        assert api.get("/api/intelligence/forecasts").status_code == 200
        assert api.post("/api/auth/forgot-password", json={"email": "staging@example.test"},
                        headers={"Origin": origin}).status_code == 503
        assert api.post("/api/auth/logout", headers={"Origin": origin}).status_code == 204
        assert api.get("/api/dashboard").status_code == 401
    print(f"{protocol} with checked CA and hostname; security headers, cookies, origin, dashboard, forecasts and logout passed.")
    print("Staging account email is disabled (HTTP 503).")


if __name__ == "__main__":
    main()
