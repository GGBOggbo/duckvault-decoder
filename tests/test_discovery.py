from duck_decoder.discovery import discover_inputs, discover_pngs


def test_discover_pngs_accepts_files_and_recursive_folders(tmp_path):
    direct = tmp_path / "direct.png"
    direct.touch()
    nested = tmp_path / "folder" / "nested"
    nested.mkdir(parents=True)
    inside = nested / "inside.PNG"
    inside.touch()
    (nested / "skip.jpg").touch()
    assert discover_pngs([direct, tmp_path / "folder"]) == [
        direct.resolve(),
        inside.resolve(),
    ]


def test_discover_pngs_deduplicates_paths(tmp_path):
    source = tmp_path / "duck.png"
    source.touch()
    assert discover_pngs([source, tmp_path]) == [source.resolve()]


def test_discovery_reports_ignored_non_png_files(tmp_path):
    (tmp_path / "duck.png").touch()
    (tmp_path / "photo.jpg").touch()
    result = discover_inputs([tmp_path])
    assert result.paths == [tmp_path.joinpath("duck.png").resolve()]
    assert result.ignored == 1
