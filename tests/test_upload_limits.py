import asyncio
import gzip
import io
import zipfile

import pytest
from fastapi import HTTPException, UploadFile

from backend.main import read_table


def upload(filename: str, payload: bytes) -> UploadFile:
    return UploadFile(filename=filename, file=io.BytesIO(payload))


def test_gzip_upload_is_rejected_when_expanded_size_exceeds_limit():
    payload = gzip.compress(b"date,sku,quantity\n" + b"x" * (33 * 1024 * 1024))
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_table(upload("oversized.csv.gz", payload)))
    assert error.value.status_code == 413


def test_xlsx_upload_is_rejected_when_archive_has_too_many_members():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for index in range(1001):
            archive.writestr(f"member-{index}.xml", "<x/>")
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_table(upload("oversized.xlsx", stream.getvalue())))
    assert error.value.status_code == 413


def test_gzip_upload_with_small_expanded_csv_is_read():
    payload = gzip.compress(b"date,sku,quantity\n2026-01-01,A,3\n")
    frame = asyncio.run(read_table(upload("sales.csv.gz", payload)))
    assert frame.to_dict(orient="records") == [
        {"date": "2026-01-01", "sku": "A", "quantity": 3}
    ]


def test_raw_upload_is_rejected_after_reading_only_limit_plus_one_bytes():
    payload = b"x" * (5 * 1024 * 1024)
    with pytest.raises(HTTPException) as error:
        asyncio.run(read_table(upload("oversized.csv", payload)))
    assert error.value.status_code == 413
