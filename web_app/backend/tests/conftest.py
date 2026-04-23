"""
Shared pytest configuration. Adds ``backend/`` to sys.path so the existing
flat module layout (``policy_gap``, ``audit_report``, ...) can be imported
without a package prefix when running ``pytest`` from the repository root.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Keep the app in development mode for tests so imports like ``security`` do
# not hard-fail on missing JWT_SECRET_KEY.
os.environ.setdefault("APP_ENV", "development")
