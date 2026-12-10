"""Vercel serverless entrypoint for the LedgerVoice FastAPI application."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if os.environ.get("VERCEL"):
    import app.ledger as _ledger_mod

    _tmp_db = Path("/tmp/ar_ledger.db")
    _orig_db = _ledger_mod.DEFAULT_DB_PATH
    if _orig_db.exists() and not _tmp_db.exists():
        shutil.copy2(_orig_db, _tmp_db)
        os.chmod(_tmp_db, 0o666)

    _orig_init = _ledger_mod.ARLedger.__init__

    def _vercel_ledger_init(self, db_path: Path | str = _tmp_db) -> None:
        if Path(db_path) == _orig_db:
            db_path = _tmp_db
        _orig_init(self, db_path=db_path)

    _ledger_mod.DEFAULT_DB_PATH = _tmp_db
    _ledger_mod.ARLedger.__init__ = _vercel_ledger_init  # type: ignore[method-assign]

from app.server import app  # noqa: E402, F401
