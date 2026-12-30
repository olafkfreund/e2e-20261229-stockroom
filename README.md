# Stockroom

Stockroom is a small stock-keeping HTTP service. It keeps a catalogue of parts
in a SQLite database, records stock movements (receipts and issues) with a
running balance, reports which parts need reordering, and bulk-loads parts from
CSV. SKUs are case-insensitive and stored upper-cased.

## Requirements

- Python 3.12

## Install

```bash
python -m venv .venv        # or: uv venv
source .venv/bin/activate
pip install -e '.[test]'
```

## Start

```bash
python -m stockroom --host 127.0.0.1 --port 8000 --db stockroom.db
```

| Option   | Default          | Meaning                  |
|----------|------------------|--------------------------|
| `--host` | `127.0.0.1`      | Bind address             |
| `--port` | `8000`           | Bind port                |
| `--db`   | `stockroom.db`   | SQLite database path     |

The database file is created automatically on first start. By default the
server listens on loopback only; pass `--host 0.0.0.0` explicitly to expose it.
There is no authentication.

## API

| Method | Path                         | Description                                   |
|--------|------------------------------|-----------------------------------------------|
| GET    | `/health`                    | Liveness check                                |
| POST   | `/api/parts`                 | Create a part (`sku`, `name`, `reorder_level`) |
| GET    | `/api/parts`                 | List parts, ordered by SKU                    |
| GET    | `/api/parts/{sku}`           | Get one part                                  |
| POST   | `/api/parts/{sku}/movements` | Record a movement (`change`, `reason`)        |
| GET    | `/api/parts/{sku}/movements` | List movements for a part                     |
| GET    | `/api/reorder`               | Parts with `on_hand < reorder_level`, most missing first |
| POST   | `/api/import`                | Import parts from CSV (`Content-Type: text/csv`) |

### Examples

```bash
# Create a part
curl -X POST http://127.0.0.1:8000/api/parts \
  -H 'Content-Type: application/json' \
  -d '{"sku": "bolt-m6", "name": "M6 bolt", "reorder_level": 100}'

# Receive stock; the Idempotency-Key makes retries safe
curl -X POST http://127.0.0.1:8000/api/parts/BOLT-M6/movements \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: receipt-0001' \
  -d '{"change": 40, "reason": "delivery"}'

# Issue stock (negative change)
curl -X POST http://127.0.0.1:8000/api/parts/BOLT-M6/movements \
  -H 'Content-Type: application/json' \
  -d '{"change": -5, "reason": "production"}'

# Movement history and reorder report
curl http://127.0.0.1:8000/api/parts/BOLT-M6/movements
curl http://127.0.0.1:8000/api/reorder

# Import parts from CSV (header must be exactly sku,name,reorder_level)
curl -X POST http://127.0.0.1:8000/api/import \
  -H 'Content-Type: text/csv' \
  --data-binary $'sku,name,reorder_level\nNUT-M6,M6 nut,200\nWASHER-6,M6 washer,300\n'
```

Replaying a movement with the same `Idempotency-Key` and the same body returns
the original result without applying it again; reusing the key with a different
body returns `409`. The import is all-or-nothing: if any line is invalid, no
rows are applied. It responds with `{"created": n, "updated": n}`.

## Errors

Errors are JSON with a single `detail` field:

```json
{"detail": "Part BOLT-M6 not found"}
```

| Status | Meaning                                                        |
|--------|----------------------------------------------------------------|
| 404    | Part not found                                                 |
| 409    | Conflict (duplicate SKU, idempotency key reuse, insufficient stock) |
| 415    | Unsupported media type (e.g. import without `text/csv`)        |
| 422    | Validation error (bad body or invalid CSV; names the line)     |
| 500    | Unexpected server error                                        |

## Test

```bash
pytest
```
