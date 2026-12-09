"""Chat UI for the local PolyStrata/KVMem engine.

Why a TCP relay instead of an HTTP proxy: the engine mixes Content-Length and
chunked (SSE) responses, and re-parsing them in a Python handler kept stalling.
Here we peek only the request line to decide "static file" vs "relay", then pipe
raw bytes both ways, so streaming, keep-alive and error bodies all pass through
untouched. Served on one origin, so the browser never sees a CORS problem.

    http://127.0.0.1:18201/           chat page
    http://127.0.0.1:18201/v1/...     relayed to the engine
"""
import os
import select
import socket
import socketserver
import sys
import threading

LISTEN_PORT = int(os.environ.get('KVMEM_UI_PORT', '18201'))
ENGINE_HOST = '127.0.0.1'
ENGINE_PORT = int(os.environ.get('KVMEM_ENGINE_PORT', '18200'))
HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_PATHS = {b'/', b'/index.html', b'/chat.html'}


def serve_static(conn, request_head):
    try:
        with open(os.path.join(HERE, 'chat.html'), 'rb') as fh:
            body = fh.read()
    except OSError:
        body = b'<h1>chat.html missing</h1>'
    head = (b'HTTP/1.1 200 OK\r\n'
            b'Content-Type: text/html; charset=utf-8\r\n'
            b'Content-Length: ' + str(len(body)).encode() + b'\r\n'
            b'Cache-Control: no-store\r\n'
            b'Connection: close\r\n\r\n')
    conn.sendall(head + body)


def relay(conn, request_head):
    try:
        upstream = socket.create_connection((ENGINE_HOST, ENGINE_PORT), timeout=10)
    except OSError as exc:
        body = ('{"error":{"message":"engine unreachable: %s"}}' % exc).encode()
        conn.sendall(b'HTTP/1.1 503 Service Unavailable\r\n'
                     b'Content-Type: application/json\r\n'
                     b'Content-Length: ' + str(len(body)).encode() +
                     b'\r\nConnection: close\r\n\r\n' + body)
        return
    upstream.settimeout(None)
    conn.settimeout(None)
    try:
        if request_head:
            upstream.sendall(request_head)
        socks = [conn, upstream]
        while True:
            readable, _, errored = select.select(socks, [], socks, 300)
            if errored or not readable:
                break
            done = False
            for src in readable:
                dst = upstream if src is conn else conn
                try:
                    data = src.recv(65536)
                except OSError:
                    done = True
                    break
                if not data:
                    done = True
                    break
                try:
                    dst.sendall(data)
                except OSError:
                    done = True
                    break
            if done:
                break
    finally:
        try:
            upstream.close()
        except OSError:
            pass


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        conn = self.request
        try:
            head = conn.recv(4096, socket.MSG_PEEK)
        except OSError:
            return
        if not head:
            return
        first = head.split(b'\r\n', 1)[0].split(b'\n', 1)[0]
        parts = first.split(b' ')
        path = parts[1] if len(parts) > 1 else b'/'
        if path.split(b'?')[0] in STATIC_PATHS and (len(parts) == 0 or parts[0] == b'GET'):
            # Drain the request header we already peeked.
            try:
                conn.recv(len(head))
            except OSError:
                pass
            serve_static(conn, head)
            return
        try:
            pending = conn.recv(len(head))
        except OSError:
            pending = b''
        relay(conn, pending)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    srv = Server(('127.0.0.1', LISTEN_PORT), Handler)
    print('chat UI ready on http://127.0.0.1:%d/' % LISTEN_PORT, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
