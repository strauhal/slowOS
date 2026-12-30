"""Builds remain disabled while the board policies are unapproved."""


def build():
    raise RuntimeError("Offline validation only. Build and export disabled pending review.")
