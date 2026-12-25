"""Runs NEXUS for the launcher: `python -m api.serve [port]`. How it ends says what should happen next, see LEAVE in api.system."""
import sys

import uvicorn

from api.main import app


def main() -> None:
    port, code = int(sys.argv[1]) if len(sys.argv) > 1 else 8000, 0
    # Browsers may look for `localhost` under either of its two addresses, so it answers on both, and on no other.
    server = uvicorn.Server(uvicorn.Config(app, host="localhost", port=port, timeout_graceful_shutdown=5, server_header=False))

    def leave(how: int) -> None:
        nonlocal code
        code, server.should_exit = how, True

    app.state.leave = leave
    server.run()
    sys.exit(code or (0 if server.started else 1))


if __name__ == "__main__":
    main()
