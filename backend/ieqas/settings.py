"""Settings of the IEQAS calculation core, read from the environment.

The core has no dependency on the CMS's config module, so it can be imported and tested on its own.
"""

from __future__ import annotations

import os

# WO §6: the 10,000-row limit is to be raised for large universities.
UPLOAD_ROW_LIMIT = int(os.environ.get("IEQAS_UPLOAD_ROW_LIMIT", "50000"))

# 미입력 items stored with an indicator result (WO-18); the full list is worked out on demand.
MISSING_ITEMS_KEPT = int(os.environ.get("IEQAS_MISSING_ITEMS_KEPT", "200"))

# Path to LibreOffice's soffice. Empty: look on PATH, then in the default Windows install folders.
SOFFICE_PATH = os.environ.get("SOFFICE_PATH") or None
