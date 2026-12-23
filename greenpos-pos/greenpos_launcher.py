"""Entry point used by PyInstaller (and handy for ``python greenpos_launcher.py``).

``python -m greenpos`` runs ``greenpos/__main__.py`` as a package module, but a
frozen executable runs its entry script as a top-level script, where relative
imports (``from .config import ...``) are not allowed.  Importing the package
properly here keeps both paths working.
"""

from greenpos.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
