import builtins

from myproject import pipelines as pipeline_module


def test_open_spider_failure_closes_already_opened_files(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_module, "RESULTS_DIR", tmp_path / "results")
    opened = []
    real_open = builtins.open

    def flaky_open(path, mode="r", *args, **kwargs):
        if len(opened) == 2:
            raise OSError("disk full")
        file = real_open(path, mode, *args, **kwargs)
        opened.append(file)
        return file

    monkeypatch.setattr(builtins, "open", flaky_open)
    pipeline = pipeline_module.ProxyPipeline()

    try:
        pipeline.open_spider(None)
    except OSError:
        pass

    assert len(opened) == 2
    assert all(file.closed for file in opened)
    assert pipeline.protocol_files == {}


def test_unknown_protocol_falls_back_to_mixed(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_module, "RESULTS_DIR", tmp_path / "results")
    pipeline = pipeline_module.ProxyPipeline()
    pipeline.open_spider(None)
    try:
        item = {"type": "wireguard", "config": "wg://test-node"}
        assert pipeline.process_item(item, None) is item
    finally:
        pipeline.close_spider(None)

    assert (tmp_path / "results" / "mixed.txt").read_text(encoding="utf-8") == "wg://test-node\n"
    assert pipeline.items_by_protocol["wireguard"] == 1
