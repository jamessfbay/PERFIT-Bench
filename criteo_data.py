"""Offline Criteo adapter. No downloads, row logging, or outcome analysis."""

import gzip
import hashlib
from pathlib import Path
import tempfile

import duckdb


SHA256 = "2716e1bf0fd157a93b5bf86924d9088419dfbac2022c6cd90030220634f616dc"
_PATH = Path(__file__).resolve().parent / "data" / "criteo-v2.1.csv.gz"
_ROW_COUNT = 13979592
_FEATURES = tuple(f"f{i}" for i in range(12))
_BINARY = ("treatment", "conversion", "visit", "exposure")
_HEADER = _FEATURES + _BINARY


def attach(db: duckdb.DuckDBPyConnection) -> None:
    """Create validated TEMP ads in the caller's connection, atomically.

    All source columns are DOUBLE; binary columns must be exactly 0 or 1.
    Split is INTEGER hash(f0, ..., f11) % 10, using the untransformed DOUBLE
    features only. DuckDB 2.0.1 is required because hashes can change between
    versions. Call outside an existing transaction; the connection stays open.
    A private compressed snapshot binds the digest to the bytes actually read,
    with bounded Python memory. Validation errors never include source rows.
    """
    if duckdb.__version__ != "2.0.1":
        raise ValueError("criteo: DuckDB 2.0.1 required")
    # Autocommit statements have distinct IDs; an explicit transaction retains
    # its ID. A nested BEGIN would abort the caller's transaction in DuckDB.
    try:
        first = db.execute("SELECT current_transaction_id()").fetchone()
        second = db.execute("SELECT current_transaction_id()").fetchone()
    except duckdb.Error:
        raise ValueError("criteo: unavailable connection or transaction") from None
    if first == second:
        raise ValueError("criteo: attach requires no active transaction")

    with tempfile.TemporaryDirectory(prefix="criteo-") as directory:
        snapshot = Path(directory) / "source.csv.gz"
        digest = hashlib.sha256()
        with _PATH.open("rb") as source, snapshot.open("wb") as target:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
                target.write(block)
        if digest.hexdigest() != SHA256:
            raise ValueError("criteo: SHA256 mismatch")
        try:
            with gzip.open(snapshot, "rb") as source:
                header = source.readline(4096)
            if header.removesuffix(b"\n").removesuffix(b"\r") != ",".join(_HEADER).encode():
                raise ValueError("criteo: unexpected CSV header")
        except (OSError, EOFError):
            raise ValueError("criteo: invalid gzip archive") from None

        columns = ", ".join(f"'{name}': 'DOUBLE'" for name in _HEADER)
        features = ", ".join(_FEATURES)
        invalid = " OR ".join(
            [f"{name} IS NULL OR NOT isfinite({name})" for name in _HEADER]
            + [f"{name} NOT IN (0, 1)" for name in _BINARY]
        )
        started = False
        try:
            db.execute("BEGIN TRANSACTION")
            started = True
            db.execute(
                f"""CREATE OR REPLACE TEMP TABLE ads AS
                SELECT *, CAST(hash({features}) % 10 AS INTEGER) AS split
                FROM read_csv(?, compression='gzip', auto_detect=false,
                    header=false, skip=1, delim=',', quote='"', escape='"',
                    columns={{{columns}}}, null_padding=false,
                    ignore_errors=false, strict_mode=true)""",
                [str(snapshot)],
            )
            count, bad = db.execute(
                f"SELECT count(*), count(*) FILTER (WHERE {invalid}) FROM temp.ads"
            ).fetchone()
            if count != _ROW_COUNT:
                raise ValueError("criteo: incorrect row count")
            if bad:
                raise ValueError("criteo: invalid or null numeric values")
            db.execute("COMMIT")
            started = False
        except (duckdb.Error, ValueError) as error:
            if started:
                db.execute("ROLLBACK")
            if isinstance(error, ValueError):
                raise
            raise ValueError("criteo: CSV load or transaction failed") from None
