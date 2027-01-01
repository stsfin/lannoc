"""The web server that Z9 listens with: HTTP, HTTPS, and port 80 for Let's Encrypt."""
from __future__ import annotations

import ipaddress
import os
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class OwnPortHTTPServer(ThreadingHTTPServer):
    """Listens on IPv4, on one IPv6 address, or on both with the address "::"."""
    request_queue_size = 128  # Python's 5 is too few on Linux: visitors who come at the same moment are cut off
    allow_reuse_address = os.name != "nt"  # on Windows it lets a second program share the port, and either may get the visitor

    def __init__(self, server_address: tuple[str, int], handler: type[BaseHTTPRequestHandler], bind_and_activate: bool = True) -> None:
        if ":" in server_address[0]:
            self.address_family = socket.AF_INET6
        self._visitors: set[Any] = set()
        self._visitors_lock = threading.Lock()
        super().__init__(server_address, handler, bind_and_activate)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        with self._visitors_lock:
            self._visitors.add(request)
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._visitors_lock:
                self._visitors.discard(request)

    def drop_visitors(self) -> None:
        """Cuts the connections that are still open. Closing the server only keeps new ones out."""
        with self._visitors_lock:
            still_here = list(self._visitors)
        for sock in still_here:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:  # gone in the meantime
                pass

    def server_bind(self) -> None:
        if self.address_family == socket.AF_INET6:  # Windows and some Linux systems would leave IPv4 out
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that closes a tab cuts its connection. That is no error of Z9, and needs no traceback in the log."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def get_request(self) -> tuple[Any, Any]:
        """An IPv4 visitor of an IPv6 listener comes as ::ffff:192.0.2.1. Lockouts, allowlists and logs know the address as 192.0.2.1."""
        request, address = super().get_request()
        if self.address_family == socket.AF_INET6:
            mapped = ipaddress.ip_address(address[0].split("%", 1)[0]).ipv4_mapped
            if mapped:
                address = (str(mapped), address[1])
        return request, address


def listen_url(scheme: str, host: str, port: int) -> str:
    return f"{scheme}://{f'[{host}]' if ':' in host else host}:{port}/"
