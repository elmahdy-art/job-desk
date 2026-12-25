"""Opens your desk in the browser. It needs Python and nothing else, and only this computer can reach it.

    python open_desk.py
    python open_desk.py --port 8000 --no-browser     on a port you pick, and you open the page yourself
"""
import argparse
import sys
import threading
import webbrowser

if sys.version_info < (3, 13):
    sys.exit("Job desk needs Python 3.13 or newer, and this is Python %d.%d." % sys.version_info[:2])

from desk import folder, server  # noqa: E402


def start(port: int | None) -> server.Desk:
    """On the port that was asked for. When none was, on the usual one, or on any free one if that is taken."""
    try:
        return server.Desk(folder(), server.PORT if port is None else port)
    except OSError:
        if port is None:
            return server.Desk(folder())
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, help=f"the port to use, instead of {server.PORT}")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = ap.parse_args(argv)
    try:
        desk = start(args.port)
    except (OSError, OverflowError):
        print(f"Port {args.port} is already in use, or this computer does not allow it, so pick another one.")
        return 2
    print(f"Your desk is open at {desk.url}", flush=True)
    print(f"Your answers are kept in {desk.name}.")
    print("Keep this window open while you use the page. To close the desk, press Ctrl and C.", flush=True)
    if not args.no_browser:   # some browsers keep the program waiting, so it is opened on the side
        threading.Thread(target=webbrowser.open, args=[desk.url], daemon=True).start()
    try:
        desk.serve_forever()
    except KeyboardInterrupt:
        print("The desk is closed.")
    finally:
        desk.server_close()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # some terminals on Windows can't print every folder name otherwise
    sys.exit(main())
