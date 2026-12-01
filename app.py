#!/usr/bin/env python3
"""
Linux Guard - Ponto de entrada
================================
Sobe o backend (FastAPI/uvicorn) em uma thread separada e, em seguida,
abre a interface gráfica (PySide6). Um único processo, um único comando.
"""

import sys
import os
import threading
import time
import socket

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE_DIR, "backend"))
sys.path.insert(0, os.path.join(BASE_DIR, "frontend"))

HOST = "127.0.0.1"
PORT = 8756


def port_is_open(host, port, timeout=0.3):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


def run_backend():
    import uvicorn
    uvicorn.run("main:app", host=HOST, port=PORT, log_level="warning")


def main():
    if not port_is_open(HOST, PORT):
        backend_thread = threading.Thread(target=run_backend, daemon=True)
        backend_thread.start()

        # Espera o backend ficar de pé antes de abrir a GUI (até 10s)
        for _ in range(50):
            if port_is_open(HOST, PORT):
                break
            time.sleep(0.2)
    else:
        print(f"[Linux Guard] Backend já parece estar rodando em {HOST}:{PORT}, reutilizando.")

    from main_window import main as run_gui
    run_gui()


if __name__ == "__main__":
    main()
