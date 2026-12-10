"""Connect Codex's MCP stdio client to the host's private per-turn socket."""

import os
import selectors
import socket
import sys


def main():
    with socket.socket(socket.AF_UNIX) as connection, selectors.DefaultSelector() as ready:
        connection.connect(sys.argv[1])
        ready.register(0, selectors.EVENT_READ)
        ready.register(connection, selectors.EVENT_READ)
        while True:
            for key, _ in ready.select():
                if key.fileobj == 0:
                    chunk = os.read(0, 65536)
                    if not chunk:
                        return
                    connection.sendall(chunk)
                else:
                    chunk = connection.recv(65536)
                    if not chunk:
                        return
                    sys.stdout.buffer.write(chunk)
                    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
