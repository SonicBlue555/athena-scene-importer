"""Locate the Athena discs folder for the tests.

The add-on itself has no default folder (set it in Blender's preferences).
Tests take the folder from an explicit argument or the ATHENA_DISC_DIR
environment variable; otherwise they exit with a usage message.
"""
import os
import sys


def folder(arg=None):
    path = arg or os.environ.get("ATHENA_DISC_DIR")
    if not path:
        sys.exit("Athena disc folder not set: pass it as an argument or set "
                 "ATHENA_DISC_DIR (the folder holding the three discs or disc folders).")
    return path


def after_dashdash():
    """Arguments after `--` (Blender's --python script args)."""
    argv = sys.argv
    return argv[argv.index("--") + 1:] if "--" in argv else []
