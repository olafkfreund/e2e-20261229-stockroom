# Criterion (AC#10): CSV import creates/updates; an invalid row gives 422 with
# the line number of the first bad row (header is line 1), and nothing is stored.
# POST /api/import takes CSV text with header `sku,name,reorder_level` and content
# type `text/csv`; creates new parts, updates name and reorder level of existing
# ones, and returns 200 with {"created": int, "updated": int}.
import json
import os
import urllib.error
import urllib.request
import uuid


def _request(method, path, body=None, content_type=None):
    base_url = os.environ["TFACTORY_TARGET_URL"]
    data = None
    headers = {}
    if body is not None:
        data = body.encode("utf-8") if isinstance(body, str) else body
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=headers, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = None
    return status, parsed


def _sku():
    return "IM" + uuid.uuid4().hex[:8].upper()


def _import(csv_text):
    return _request("POST", "/api/import", csv_text, "text/csv")


def test_import_new_rows_returns_200_with_created_count():
    a, b = _sku(), _sku()
    csv_text = f"sku,name,reorder_level\n{a},Widget A,5\n{b},Widget B,7\n"
    status, body = _import(csv_text)
    assert status == 200
    assert body == {"created": 2, "updated": 0}
    st_a, part_a = _request("GET", f"/api/parts/{a}")
    assert st_a == 200
    assert part_a["name"] == "Widget A"
    assert part_a["reorder_level"] == 5


def test_import_existing_part_updates_name_and_reorder_level():
    sku = _sku()
    status, body = _import(f"sku,name,reorder_level\n{sku},Old Name,1\n")
    assert status == 200
    assert body == {"created": 1, "updated": 0}

    new_sku = _sku()
    status, body = _import(
        f"sku,name,reorder_level\n{sku},New Name,9\n{new_sku},Fresh,2\n"
    )
    assert status == 200
    assert body == {"created": 1, "updated": 1}
    st, part = _request("GET", f"/api/parts/{sku}")
    assert st == 200
    assert part["name"] == "New Name"
    assert part["reorder_level"] == 9


def test_import_invalid_row_returns_422_naming_first_bad_line():
    good = _sku()
    bad1 = _sku()
    bad2 = _sku()
    csv_text = (
        "sku,name,reorder_level\n"
        f"{good},Good,1\n"
        f"{bad1},Bad,-3\n"
        f"{bad2},,4\n"
    )
    status, body = _import(csv_text)
    assert status == 422
    assert "detail" in body
    assert "3" in json.dumps(body["detail"])


def test_import_invalid_row_stores_nothing():
    good = _sku()
    bad = _sku()
    csv_text = (
        "sku,name,reorder_level\n"
        f"{good},Good,1\n"
        f"{bad},Bad,notanumber\n"
    )
    status, _ = _import(csv_text)
    assert status == 422
    st_good, _ = _request("GET", f"/api/parts/{good}")
    st_bad, _ = _request("GET", f"/api/parts/{bad}")
    assert st_good == 404
    assert st_bad == 404


def test_import_invalid_row_does_not_update_existing_part():
    sku = _sku()
    _import(f"sku,name,reorder_level\n{sku},Original,4\n")
    status, _ = _import(
        f"sku,name,reorder_level\n{sku},Changed,8\nBAD SKU!,Nope,1\n"
    )
    assert status == 422
    st, part = _request("GET", f"/api/parts/{sku}")
    assert st == 200
    assert part["name"] == "Original"
    assert part["reorder_level"] == 4


def test_import_wrong_content_type_is_rejected():
    sku = _sku()
    status, _ = _request(
        "POST",
        "/api/import",
        f"sku,name,reorder_level\n{sku},Widget,1\n",
        "application/json",
    )
    assert status in (415, 422)
    st, _ = _request("GET", f"/api/parts/{sku}")
    assert st == 404
