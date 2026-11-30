"""Einfaches Logging in eine Datei im LibreOffice-Benutzerprofil."""

import logging
import os

_logger = None


def setup(directory):
    """Richtet das Logging ein. ``directory`` ist das Konfigurationsverzeichnis."""
    global _logger
    logger = logging.getLogger("kisidebar")
    if logger.handlers:
        _logger = logger
        return logger
    logger.setLevel(logging.INFO)
    try:
        os.makedirs(directory, exist_ok=True)
        handler = logging.FileHandler(os.path.join(directory, "ki-sidebar.log"), encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())
    _logger = logger
    return logger


def get():
    return _logger or logging.getLogger("kisidebar")
