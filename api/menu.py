import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from menu_data import DRINKS_MENU, PIZZA_MENU, PIZZA_SIZES, SAUCES_MENU


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = json.dumps(
            {
                "ok": True,
                "menu": PIZZA_MENU,
                "drinks": DRINKS_MENU,
                "sauces": SAUCES_MENU,
                "sizes": PIZZA_SIZES,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
