#!/usr/bin/env python3
"""
中学数学ゲームアーケード Vol.2.5 — GAS版 ローカルプレビュー・シミュレーター
===========================================================================
・gas/Index.html 内の <?!= include('...') ?> テンプレート構文を展開し、
  Google Apps Script Webアプリと同等の単一HTMLをローカル配信します（既定ポート: 8802）。
・ブラウザ上では GasBridge.html が自動的に localStorage モードで動作するため、
  厳選10大ゲーム・全22章単元マップ・30秒ミニ講義・24体ガチャ・リベンジ道場・ランキングをそのまま確認できます。

起動方法:
  python3 preview_local.py
  python3 preview_local.py --port 8802 --no-browser
"""
from __future__ import annotations

import argparse
import re
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_PORT = 8802
ROOT_DIR = Path(__file__).resolve().parent
GAS_DIR = ROOT_DIR / "gas"

INCLUDE_RE = re.compile(r"<\?!=\s*include\(\s*['\"]([^'\"]+)['\"]\s*\)\s*\?>")


def render_gas_index(gas_dir: Path | None = None, _depth: int = 0) -> str:
    """Expand GAS <?!= include('Name') ?> directives starting from gas/Index.html."""
    base = Path(gas_dir) if gas_dir is not None else GAS_DIR
    index_path = base / "Index.html"
    if not index_path.exists():
        raise FileNotFoundError(f"Index.html not found: {index_path}")

    def _expand(html_text: str, depth: int) -> str:
        if depth > 10:
            raise RecursionError("Too many nested <?!= include(...) ?> directives")

        def _repl(match: re.Match[str]) -> str:
            name = match.group(1).strip()
            cand = base / (name if name.endswith(".html") else f"{name}.html")
            if not cand.exists():
                raise FileNotFoundError(f"GAS partial not found: {cand}")
            return _expand(cand.read_text(encoding="utf-8"), depth + 1)

        return INCLUDE_RE.sub(_repl, html_text)

    return _expand(index_path.read_text(encoding="utf-8"), _depth)


def make_handler(gas_dir: Path):
    class GasPreviewHandler(BaseHTTPRequestHandler):
        server_version = "MathArcadeVol2GASPreview/2.0"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if args and len(args) >= 2 and str(args[1]).startswith(("4", "5")):
                sys.stderr.write(f"[PREVIEW] {self.address_string()} - {format % args}\n")

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html", "/Index.html"):
                try:
                    html = render_gas_index(gas_dir)
                    data = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(data)
                except Exception as exc:
                    err = f"GAS template render error: {exc}".encode("utf-8")
                    self.send_response(500)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(err)))
                    self.end_headers()
                    self.wfile.write(err)
                return

            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return

            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Not Found")

    return GasPreviewHandler


def pick_port(start_port: int = DEFAULT_PORT, host: str = "127.0.0.1") -> int:
    for offset in range(50):
        port = start_port + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"ポート {start_port} 付近に空きがありません。")


def create_server(
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
    gas_dir: Path | None = None,
) -> tuple[ThreadingHTTPServer, int]:
    target_dir = Path(gas_dir) if gas_dir is not None else GAS_DIR
    chosen = port if port == 0 else pick_port(port, host=host)
    server = ThreadingHTTPServer((host, chosen), make_handler(target_dir))
    return server, server.server_address[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="中学数学ゲームアーケード Vol.2 GAS版 ローカルプレビューサーバー"
    )
    parser.add_argument("--host", default="127.0.0.1", help="バインドホスト (既定: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"ポート番号 (既定: {DEFAULT_PORT})")
    parser.add_argument("--no-browser", action="store_true", help="起動時にブラウザを自動で開かない")
    args = parser.parse_args()

    server, port = create_server(host=args.host, port=args.port)
    url = f"http://{args.host}:{port}"

    print("=" * 68)
    print("  🎮 中学数学ゲームアーケード Vol.2 — GAS版 ローカルプレビュー")
    print("=" * 68)
    print(f"  プレビューURL : {url}")
    print(f"  配信元フォルダ : {GAS_DIR}")
    print("  ※ ローカル環境では GasBridge が自動的に localStorage で動作します。")
    print("  終了するには Ctrl+C を押してください。")
    print("=" * 68)

    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nローカルプレビューサーバーを終了しました。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
