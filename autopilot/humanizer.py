"""Loads the ig-human skill's humanize.py so the autopilot uses the exact same rules."""
import importlib.util

from .config import SKILLS

_spec = importlib.util.spec_from_file_location("ig_humanize", SKILLS / "ig-human" / "humanize.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


def humanize(text):
    """Returns (clean_text, report dict)."""
    clean, fixes = _mod.clean(text or "")
    rep = _mod.score(clean)
    rep["fixes"] = fixes
    return clean, rep
