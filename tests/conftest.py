"""Run every test against a throw-away HOME so that the real config (language, macros,
backups) and cache of the person running the tests are never read or modified."""
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix="gravastar-test-home-")
os.environ["HOME"] = _HOME
os.environ.pop("XDG_CONFIG_HOME", None)
os.environ.pop("XDG_CACHE_HOME", None)
