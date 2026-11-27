import importlib.util
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VERIFIER_PATH = REPO_ROOT / "deploy" / "scripts" / "verify-live-deployment.py"


def _load_verifier_module():
    if not VERIFIER_PATH.is_file():
        raise FileNotFoundError(f"Missing verifier script: {VERIFIER_PATH}")
    spec = importlib.util.spec_from_file_location("verify_live_deployment", VERIFIER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    import sys as _sys
    _sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _start_mock_server(handler_cls: type[BaseHTTPRequestHandler]) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


class LiveVerifyTests(unittest.TestCase):
    def test_verify_deployment_succeeds_after_transient_502_cold_start(self) -> None:
        mod = _load_verifier_module()
        state = {"health_calls": 0}
        fe_origin_holder = {"url": ""}

        class BackendHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A003
                return

            def do_OPTIONS(self) -> None:
                if self.path == "/api/health":
                    self.send_response(200)
                    self.send_header("Access-Control-Allow-Origin", fe_origin_holder["url"])
                    self.end_headers()
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self) -> None:
                if self.path == "/api/auth/login":
                    content_len = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(content_len).decode("utf-8")
                    body = json.loads(raw or "{}")
                    if body.get("email") == "tsh.co@tshorg.vn" and body.get("password"):
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(
                            json.dumps(
                                {
                                    "token": "mock.hmac.tok",
                                    "tenant_slug": "default",
                                    "commune_name": "UBND Phường Trung Tâm",
                                    "user": {"email": "tsh.co@tshorg.vn", "role": "owner"},
                                }
                            ).encode("utf-8")
                        )
                        return
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"detail":"Invalid credentials"}')
                    return
                self.send_response(404)
                self.end_headers()

            def do_GET(self) -> None:
                if self.path == "/api/health":
                    state["health_calls"] += 1
                    if state["health_calls"] == 1:
                        self.send_response(502)
                        self.end_headers()
                        self.wfile.write(b"Render waking up")
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps({"status": "ok", "service": "ubnd-ai-backend"}).encode("utf-8")
                    )
                    return
                if self.path.startswith("/api/m04/documents"):
                    if not (
                        self.headers.get("Authorization")
                        or self.headers.get("X-Actor-Email")
                    ):
                        self.send_response(401)
                        self.end_headers()
                        self.wfile.write(b'{"detail":"Unauthenticated"}')
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    docs = [
                        {"id": i, "doc_number": "30/2020/NĐ-CP" if i == 0 else f"{i}/NĐ-CP"}
                        for i in range(10)
                    ]
                    self.wfile.write(json.dumps({"documents": docs}).encode("utf-8"))
                    return
                if self.path == "/api/m07/api-connectors":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps(
                            {
                                "connectors": [{"id": 1, "provider": "google-gemini"}],
                                "supported_models": [{"id": "gemini-4-hydrogen"}],
                            }
                        ).encode("utf-8")
                    )
                    return
                if self.path == "/api/dieu-hanh/kinh-te-xa-hoi":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps({"indicators": [{"id": i} for i in range(32)]}).encode("utf-8")
                    )
                    return
                if self.path == "/api/dieu-hanh/trung-tam":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps({"north_star_kpis": [{"key": f"k{i}"} for i in range(6)]}).encode("utf-8")
                    )
                    return
                if self.path == "/api/soan-thao/catalog":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(
                        json.dumps({"doc_types": [{"slug": f"s-{i}"} for i in range(15)]}).encode("utf-8")
                    )
                    return
                self.send_response(404)
                self.end_headers()

        class FrontendHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A003
                return

            def do_GET(self) -> None:
                if self.path in ("/", "/?dept=VP", "/ai/hoi-dap", "/dieu-hanh", "/dashboard/kinh-te-xa-hoi"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    html = (
                        '<meta name="theme-color" content="#0C1E35" />'
                        '<link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro" />'
                        '<main id="main-workspace"><p>Trợ lý AI Hành chính</p></main>'
                    )
                    self.wfile.write(html.encode("utf-8"))
                    return
                if self.path == "/hello-check":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write("<span>Đã kết nối FastAPI (42 ms)</span>".encode("utf-8"))
                    return
                if self.path == "/api/health":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"status": "ok"}).encode("utf-8"))
                    return
                self.send_response(404)
                self.end_headers()

        be_srv, be_url = _start_mock_server(BackendHandler)
        fe_srv, fe_url = _start_mock_server(FrontendHandler)
        fe_origin_holder["url"] = fe_url
        try:
            report = mod.verify_deployment(
                be_url,
                fe_url,
                timeout_sec=3.0,
                max_attempts=3,
                retry_delay_sec=0.05,
                verify_digital_ward=True,
            )
            self.assertGreaterEqual(state["health_calls"], 2)
            self.assertEqual(report["backend_health"], "PASS")
            self.assertEqual(report["backend_auth_login"], "PASS")
            self.assertEqual(report["backend_m04_docs"], "PASS")
            self.assertEqual(report["backend_unaccented_search"], "PASS")
            self.assertEqual(report["backend_cors"], "PASS")
            self.assertEqual(report["frontend_ssr_civic_ui"], "PASS")
            self.assertEqual(report["frontend_hello_roundtrip"], "PASS")
            self.assertEqual(report["frontend_api_proxy"], "PASS")
            self.assertEqual(report["backend_digital_ward_ktxh_32"], "PASS")
            self.assertEqual(report["frontend_digital_ward_18_routes_ssr"], "PASS")
        finally:
            be_srv.shutdown()
            be_srv.server_close()
            fe_srv.shutdown()
            fe_srv.server_close()

    def test_verify_deployment_fails_on_missing_cors_header(self) -> None:
        mod = _load_verifier_module()

        class NoCorsBackendHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A003
                return

            def do_OPTIONS(self) -> None:
                self.send_response(200)
                self.end_headers()

            def do_POST(self) -> None:
                content_len = int(self.headers.get("Content-Length", "0"))
                if content_len:
                    self.rfile.read(content_len)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"token":"mock.tok","user":{"email":"tsh.co@tshorg.vn"}}')

            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if self.path == "/api/health":
                    self.wfile.write(
                        json.dumps({"status": "ok", "service": "ubnd-ai-backend"}).encode("utf-8")
                    )
                elif self.path == "/api/m07/api-connectors":
                    self.wfile.write(
                        json.dumps(
                            {
                                "connectors": [{"id": 1, "provider": "google-gemini"}],
                                "supported_models": [{"id": "gemini-4-hydrogen"}],
                            }
                        ).encode("utf-8")
                    )
                else:
                    docs = [{"id": i} for i in range(10)]
                    self.wfile.write(json.dumps({"documents": docs}).encode("utf-8"))

        class OkFrontendHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A003
                return

            def do_GET(self) -> None:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"#0C1E35 Be+Vietnam+Pro")

        be_srv, be_url = _start_mock_server(NoCorsBackendHandler)
        fe_srv, fe_url = _start_mock_server(OkFrontendHandler)
        try:
            with self.assertRaisesRegex(mod.VerificationError, "CORS"):
                mod.verify_deployment(
                    be_url,
                    fe_url,
                    timeout_sec=2.0,
                    max_attempts=2,
                    retry_delay_sec=0.02,
                )
        finally:
            be_srv.shutdown()
            be_srv.server_close()
            fe_srv.shutdown()
            fe_srv.server_close()

    def test_verify_deployment_fails_on_stale_frontend_ui(self) -> None:
        mod = _load_verifier_module()
        fe_origin_holder = {"url": ""}

        class OkBackendHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A003
                return

            def do_OPTIONS(self) -> None:
                self.send_response(200)
                self.send_header("Access-Control-Allow-Origin", fe_origin_holder["url"])
                self.end_headers()

            def do_POST(self) -> None:
                content_len = int(self.headers.get("Content-Length", "0"))
                if content_len:
                    self.rfile.read(content_len)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"token":"mock.tok","user":{"email":"tsh.co@tshorg.vn"}}')

            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                if self.path == "/api/health":
                    self.wfile.write(
                        json.dumps({"status": "ok", "service": "ubnd-ai-backend"}).encode("utf-8")
                    )
                elif self.path == "/api/m07/api-connectors":
                    self.wfile.write(
                        json.dumps(
                            {
                                "connectors": [{"id": 1, "provider": "google-gemini"}],
                                "supported_models": [{"id": "gemini-4-hydrogen"}],
                            }
                        ).encode("utf-8")
                    )
                else:
                    docs = [{"id": i} for i in range(10)]
                    self.wfile.write(json.dumps({"documents": docs}).encode("utf-8"))

        class StaleFrontendHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A003
                return

            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write("<html><body>Old legacy UI</body></html>".encode("utf-8"))

        be_srv, be_url = _start_mock_server(OkBackendHandler)
        fe_srv, fe_url = _start_mock_server(StaleFrontendHandler)
        fe_origin_holder["url"] = fe_url
        try:
            with self.assertRaisesRegex(mod.VerificationError, "Civic UI"):
                mod.verify_deployment(
                    be_url,
                    fe_url,
                    timeout_sec=2.0,
                    max_attempts=2,
                    retry_delay_sec=0.02,
                )
        finally:
            be_srv.shutdown()
            be_srv.server_close()
            fe_srv.shutdown()
            fe_srv.server_close()

    def test_ipv4_force_context_restricts_getaddrinfo_to_af_inet(self) -> None:
        import socket
        from unittest.mock import patch

        mod = _load_verifier_module()
        original_getaddrinfo = socket.getaddrinfo
        fake_entries = [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", 443, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ]
        with patch("socket.getaddrinfo", return_value=fake_entries):
            with mod._force_ipv4_context():
                filtered = socket.getaddrinfo("example.com", 443)
                self.assertEqual(len(filtered), 1)
                self.assertEqual(filtered[0][0], socket.AF_INET)
        self.assertIs(socket.getaddrinfo, original_getaddrinfo)


if __name__ == "__main__":
    unittest.main()

