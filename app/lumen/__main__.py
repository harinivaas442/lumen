import sys


def main() -> int:
    if "--scan-once" in sys.argv:
        from .scanner import run_scan_once
        return run_scan_once()
    if "--hotkey" in sys.argv:
        from .hotkey import run_hotkey
        return run_hotkey()
    if "--agent" in sys.argv:
        from .agent import run_agent
        return run_agent()
    from .ui.main_window import run_ui
    return run_ui(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
