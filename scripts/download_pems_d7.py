"""Authenticated bulk download + extract of PeMS District 7 5-minute data.

Logs into https://pems.dot.ca.gov, walks the clearinghouse JSON index for
the requested months, and streams each daily ``station_5min`` ``.txt.gz``
through memory — filtering to a single mainline station — so we do not
retain the ~25 MB raw files on disk.

Credentials are read from env vars ``PEMS_USERNAME`` / ``PEMS_PASSWORD``.
The output is a single Parquet file at
``data/raw/pems_d7_station_5min_{start}_{end}.parquet``.

Usage:
    PEMS_USERNAME=... PEMS_PASSWORD=... \\
    python scripts/download_pems_d7.py --station 717822 --months 2024-01,2024-02,2024-03
"""

from __future__ import annotations

import argparse
import gzip
import io
import os
import sys
from pathlib import Path

import pandas as pd
import requests
from loguru import logger

PEMS_BASE = "https://pems.dot.ca.gov"
LOGIN_URL = f"{PEMS_BASE}/?dnode=login"
INDEX_URL = (
    f"{PEMS_BASE}/?srq=clearinghouse&district_id={{district}}&geotag="
    f"&yy={{year}}&type=station_5min&returnformat=text"
)
DOWNLOAD_URL = f"{PEMS_BASE}/?download={{file_id}}&dnode=Clearinghouse"

STATION_5MIN_COLS: tuple[str, ...] = (
    "timestamp",
    "station_id",
    "district",
    "freeway",
    "direction",
    "lane_type",
    "station_length",
    "samples",
    "pct_observed",
    "flow",
    "occupancy",
    "speed",
)


def login(session: requests.Session, username: str, password: str) -> None:
    """Submit the PeMS login form and verify we got an authenticated session.

    Args:
        session: Active :class:`requests.Session` instance; cookies are
            mutated in place.
        username: PeMS account username / email.
        password: Password.

    Raises:
        RuntimeError: If the login response does not include the
            post-auth banner (``Welcome, ...``).
    """
    session.get(PEMS_BASE + "/")  # prime PHPSESSID
    r = session.post(
        LOGIN_URL,
        data={"username": username, "password": password, "login": "Login"},
        allow_redirects=True,
    )
    if "banner-right-logout" not in r.text:
        raise RuntimeError("PeMS login failed (no logout banner detected)")
    logger.info("PeMS login OK")


def list_files_for_month(
    session: requests.Session,
    district: int,
    year: int,
    month: int,
) -> list[dict]:
    """Return the clearinghouse file-list entries for one district-month.

    Args:
        session: Authenticated session.
        district: District id (1-12).
        year: Four-digit year.
        month: Month number (1-12).

    Returns:
        List of dicts with ``file_id``, ``file_name``, ``url``, ``bytes``.
    """
    r = session.get(INDEX_URL.format(district=district, year=year))
    r.raise_for_status()
    payload = r.json()
    month_key = pd.Timestamp(year=year, month=month, day=1).strftime("%B")
    entries = payload.get("data", {}).get(month_key, [])
    return entries


def stream_filter(
    session: requests.Session,
    file_id: str,
    station_ids: set[int],
) -> pd.DataFrame:
    """Download one daily gz, parse in memory, keep only selected stations.

    Args:
        session: Authenticated session.
        file_id: Clearinghouse file id.
        station_ids: Station ids to retain.

    Returns:
        DataFrame with the 12 leading columns defined in
        :data:`STATION_5MIN_COLS`.
    """
    r = session.get(DOWNLOAD_URL.format(file_id=file_id), stream=True)
    r.raise_for_status()
    buf = io.BytesIO(r.content)
    with gzip.open(buf, "rt") as fh:
        df = pd.read_csv(
            fh,
            header=None,
            usecols=list(range(12)),
            names=list(STATION_5MIN_COLS),
            parse_dates=["timestamp"],
            dtype={"station_id": "int64", "district": "int16"},
            na_values=[""],
        )
    df = df[df["station_id"].isin(station_ids)].reset_index(drop=True)
    return df


def download_range(
    username: str,
    password: str,
    district: int,
    station_ids: list[int],
    months: list[tuple[int, int]],
    output_path: Path,
) -> pd.DataFrame:
    """Orchestrate login + per-day stream/filter + write.

    Args:
        username: PeMS username.
        password: PeMS password.
        district: District id.
        station_ids: Stations to retain across the whole download.
        months: List of ``(year, month)`` tuples.
        output_path: Destination Parquet path.

    Returns:
        The concatenated DataFrame (also written to ``output_path``).
    """
    session = requests.Session()
    login(session, username, password)

    station_set = set(station_ids)
    dfs: list[pd.DataFrame] = []
    for year, month in months:
        entries = list_files_for_month(session, district, year, month)
        logger.info("{}-{:02d}: {} daily files", year, month, len(entries))
        for entry in entries:
            fid = entry["file_id"]
            name = entry["file_name"]
            daily = stream_filter(session, fid, station_set)
            logger.debug("{} -> {} rows kept", name, len(daily))
            dfs.append(daily)

    if not dfs:
        raise RuntimeError("No rows retained — check station_ids")

    merged = (
        pd.concat(dfs, ignore_index=True)
        .sort_values(["station_id", "timestamp"])
        .reset_index(drop=True)
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(output_path, index=False)
    logger.info(
        "Wrote {} rows ({} unique timestamps) -> {}",
        len(merged),
        merged["timestamp"].nunique(),
        output_path,
    )
    return merged


def _parse_months(arg: str) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for token in arg.split(","):
        ts = pd.Timestamp(token.strip())
        out.append((ts.year, ts.month))
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--station",
        type=int,
        action="append",
        required=True,
        help="Station id to retain (can pass multiple times)",
    )
    p.add_argument(
        "--months", required=True, help="Comma-separated YYYY-MM list, e.g. 2024-01,2024-02,2024-03"
    )
    p.add_argument("--district", type=int, default=7)
    p.add_argument(
        "--out",
        type=str,
        default=None,
        help="Output parquet path (default: data/raw/pems_d{D}_station_5min_{START}_{END}.parquet)",
    )
    args = p.parse_args()

    username = os.environ.get("PEMS_USERNAME")
    password = os.environ.get("PEMS_PASSWORD")
    if not (username and password):
        logger.error("PEMS_USERNAME and PEMS_PASSWORD env vars must be set")
        sys.exit(2)

    months = _parse_months(args.months)
    if args.out:
        out_path = Path(args.out)
    else:
        root = Path(__file__).resolve().parents[1] / "data" / "raw"
        start = f"{months[0][0]}{months[0][1]:02d}"
        end = f"{months[-1][0]}{months[-1][1]:02d}"
        out_path = root / f"pems_d{args.district}_station_5min_{start}_{end}.parquet"

    download_range(
        username=username,
        password=password,
        district=args.district,
        station_ids=args.station,
        months=months,
        output_path=out_path,
    )


if __name__ == "__main__":
    main()
