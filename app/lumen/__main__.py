import sys


def main() -> int:
    if "--agent" in sys.argv:
        from .agent import run_agent
        return run_agent()
    from .ui.main_window import run_ui
    return run_ui(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
