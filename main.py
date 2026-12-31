import socket

import uvicorn

import server.events  # noqa: F401 — registers SocketIO event handlers
import server.routes  # noqa: F401 — registers FastAPI routes
from server.app import socket_app

HOST = "0.0.0.0"
PORT = 8000


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    local_ip = get_local_ip()
    print(f"\n  Mr. White Game Server")
    print(f"  ─────────────────────")
    print(f"  Local:   http://localhost:{PORT}")
    print(f"  Network: http://{local_ip}:{PORT}")
    print(f"\n  Share the network URL with players to join.\n")

    uvicorn.run(socket_app, host=HOST, port=PORT, log_level="info")
