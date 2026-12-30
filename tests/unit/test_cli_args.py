# AC#13: without --host, the service binds 127.0.0.1 only.
# parse_args defaults to host 127.0.0.1, port 8000, db stockroom.db
# and honours overrides.
import pytest

from stockroom.__main__ import parse_args


def test_parse_args_no_args_host_defaults_to_loopback():
    args = parse_args([])
    assert args.host == "127.0.0.1"


def test_parse_args_no_args_port_defaults_to_8000():
    args = parse_args([])
    assert args.port == 8000


def test_parse_args_no_args_db_defaults_to_stockroom_db():
    args = parse_args([])
    assert args.db == "stockroom.db"


def test_parse_args_host_override_is_honoured():
    args = parse_args(["--host", "0.0.0.0"])
    assert args.host == "0.0.0.0"


def test_parse_args_port_override_is_honoured():
    args = parse_args(["--port", "9001"])
    assert args.port == 9001


def test_parse_args_db_override_is_honoured():
    args = parse_args(["--db", "other.db"])
    assert args.db == "other.db"


@pytest.mark.parametrize(
    "argv",
    [["--port", "9001"], ["--db", "other.db"]],
    ids=["port-only", "db-only"],
)
def test_parse_args_other_overrides_keep_host_loopback(argv):
    args = parse_args(argv)
    assert args.host == "127.0.0.1"
