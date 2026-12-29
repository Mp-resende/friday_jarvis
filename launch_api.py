"""
Bootstrap launcher for dashboard_server.py
Ensures venv site-packages are loaded before importing the server.
Run with: python launch_api.py
"""
import sys
import os

# Force venv site-packages into sys.path before anything else
_here = os.path.dirname(os.path.abspath(__file__))
_venv_site = os.path.join(_here, "venv", "Lib", "site-packages")
if os.path.isdir(_venv_site):
    sys.path.insert(0, _venv_site)

# Now run the server module
if __name__ == "__main__":
    # Import and run directly
    import runpy
    runpy.run_path(os.path.join(_here, "dashboard_server.py"), run_name="__main__")
