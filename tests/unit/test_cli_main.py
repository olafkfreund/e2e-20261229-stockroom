# Criterion (AC#13): the default bind address is 127.0.0.1 — when --host is
# absent, main() passes host "127.0.0.1" to uvicorn.run (uvicorn mocked).

from unittest.mock import patch

from stockroom.__main__ import main


def _host_from_call(mock_run):
    args, kwargs = mock_run.call_args
    return kwargs.get("host")


def test_main_without_host_flag_passes_127_0_0_1_to_uvicorn_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("stockroom.__main__.uvicorn.run") as mock_run:
        main([])
    assert mock_run.called
    assert _host_from_call(mock_run) == "127.0.0.1"
