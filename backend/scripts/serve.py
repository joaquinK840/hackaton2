"""Arranca el backend escuchando en varias direcciones a la vez con un solo proceso
(un solo modelo en memoria y un solo escritor de SQLite).

Uso:
    python backend/scripts/serve.py --host 127.0.0.1 --host 192.168.137.1 --port 8000

Se usa en lugar de `uvicorn --host 0.0.0.0` para NO exponer la API en otras redes
del equipo (Wi-Fi externo, VPN, etc.), solo en localhost y en la red del punto de acceso.
"""
import argparse
import errno
import socket
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

import uvicorn  # noqa: E402

# Una IP recién creada (p. ej. al encender el punto de acceso) tarda unos segundos en ser utilizable
ADDRESS_WAIT_SECONDS = 20
EXIT_BIND_FAILED = 3


def _address_not_ready(e: OSError) -> bool:
    return getattr(e, "winerror", None) == 10049 or e.errno == errno.EADDRNOTAVAIL


def bind(host: str, port: int) -> socket.socket:
    deadline = time.monotonic() + ADDRESS_WAIT_SECONDS
    while True:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((host, port))
            sock.set_inheritable(True)
            return sock
        except OSError as e:
            sock.close()
            if _address_not_ready(e) and time.monotonic() < deadline:
                time.sleep(0.5)
                continue
            print(f"No se pudo escuchar en {host}:{port}: {e}", file=sys.stderr, flush=True)
            sys.exit(EXIT_BIND_FAILED)


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor del backend RAG Ambiental")
    parser.add_argument("--host", action="append", dest="hosts", help="IP donde escuchar (repetible)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    hosts = list(dict.fromkeys(args.hosts or ["127.0.0.1"]))
    sockets = [bind(h, args.port) for h in hosts]

    config = uvicorn.Config("app.main:app", host=hosts[0], port=args.port, log_level="info")
    server = uvicorn.Server(config)
    for h in hosts:
        print(f"Backend escuchando en http://{h}:{args.port}", flush=True)
    server.run(sockets=sockets)


if __name__ == "__main__":
    main()
