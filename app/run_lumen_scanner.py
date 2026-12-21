"""Console-subsystem entry point launched invisibly by Lumen's Credential Provider.

Keep this separate from the windowed desktop executable so inherited stdout
handles work reliably when LogonUI starts the scanner with CREATE_NO_WINDOW.
"""
from lumen.scanner import run_scan_once


if __name__ == "__main__":
    raise SystemExit(run_scan_once())
