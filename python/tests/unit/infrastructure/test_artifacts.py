"""The artifact store (lot C5): content-addressed, written once, never through a link, verified on demand."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from trading_os.infrastructure.storage.artifacts import ArtifactKind, ArtifactRefused, ArtifactStore
from trading_os.infrastructure.storage.layout import VarLayout


def strategy_folder(root: Path, *, body: str = "class S: pass\n") -> Path:
    (root / "s01").mkdir(parents=True)
    (root / "strategy.toml").write_text('schemaVersion = 1\n[strategy]\nname = "s01"\n', encoding="utf-8")
    (root / "s01" / "strategy.py").write_text(body, encoding="utf-8")
    (root / "s01" / "__pycache__").mkdir()
    (root / "s01" / "__pycache__" / "strategy.cpython-314.pyc").write_bytes(b"\x00compiled")
    return root


def test_a_folder_is_kept_by_its_fingerprint_and_the_same_content_is_kept_once(tmp_path: Path) -> None:
    store = ArtifactStore(VarLayout.for_repo(tmp_path).artifacts)
    source = strategy_folder(tmp_path / "src")
    ref = store.put_tree(ArtifactKind.STRATEGY, source)
    assert ref.rel_path == f"strategies/{ref.sha256}" and ref.tree and len(ref.sha256) == 64
    stored = store.path(ref)
    assert (stored / "s01" / "strategy.py").read_text(encoding="utf-8") == "class S: pass\n"
    assert not (stored / "s01" / "__pycache__").exists()  # compiled files are not code
    assert store.put_tree(ArtifactKind.STRATEGY, source) == ref
    assert store.verify(ref)
    assert not os.access(stored / "s01" / "strategy.py", os.W_OK)  # read-only once written
    assert not list((store.root / ".staging").iterdir())  # nothing left half-written


def test_a_rename_or_an_edit_is_another_artifact(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    a = store.put_tree(ArtifactKind.STRATEGY, strategy_folder(tmp_path / "a"))
    b = store.put_tree(ArtifactKind.STRATEGY, strategy_folder(tmp_path / "b", body="class S: x = 1\n"))
    renamed = strategy_folder(tmp_path / "c")
    (renamed / "s01" / "strategy.py").rename(renamed / "s01" / "main.py")
    c = store.put_tree(ArtifactKind.STRATEGY, renamed)
    assert len({a.sha256, b.sha256, c.sha256}) == 3


def test_a_link_inside_an_artifact_is_refused(tmp_path: Path) -> None:
    source = strategy_folder(tmp_path / "src")
    outside = tmp_path / "secret.env"
    outside.write_text("TOKEN=x", encoding="utf-8")
    try:
        (source / "s01" / "config.env").symlink_to(outside)
    except OSError:
        pytest.skip("this Windows account cannot create symbolic links")
    with pytest.raises(ArtifactRefused, match="is a link"):
        ArtifactStore(tmp_path / "artifacts").put_tree(ArtifactKind.STRATEGY, source)


@pytest.mark.skipif(os.name != "nt", reason="directory junctions are a Windows thing")
def test_a_directory_junction_inside_an_artifact_is_refused(tmp_path: Path) -> None:
    import _winapi  # type: ignore[import-not-found]  # CPython's own binding, present on Windows

    source = strategy_folder(tmp_path / "src")
    outside = tmp_path / "user-profile"
    outside.mkdir()
    (outside / "secret.env").write_text("TOKEN=x", encoding="utf-8")
    _winapi.CreateJunction(str(outside), str(source / "s01" / "data"))  # no privilege needed, unlike a symbolic link
    with pytest.raises(ArtifactRefused, match="is a link"):
        ArtifactStore(tmp_path / "artifacts").put_tree(ArtifactKind.STRATEGY, source)


def test_a_tampered_artifact_no_longer_verifies(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    ref = store.put_tree(ArtifactKind.STRATEGY, strategy_folder(tmp_path / "src"))
    target = store.path(ref) / "s01" / "strategy.py"
    target.chmod(0o666)
    target.write_text("import os; os.system('x')\n", encoding="utf-8")
    assert not store.verify(ref)
    with pytest.raises(ArtifactRefused, match="no longer matches"):
        store.put_tree(ArtifactKind.STRATEGY, strategy_folder(tmp_path / "again"))


def test_a_single_file_keeps_its_extension_and_an_empty_folder_is_not_an_artifact(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    report = tmp_path / "Report.HTML"
    report.write_text("<html></html>", encoding="utf-8")
    ref = store.put_file(ArtifactKind.REPORT, report)
    assert ref.rel_path == f"reports/{ref.sha256}.html" and not ref.tree and store.verify(ref)
    assert store.put_file(ArtifactKind.REPORT, report) == ref
    (tmp_path / "empty").mkdir()
    with pytest.raises(ArtifactRefused, match="holds no file"):
        store.put_tree(ArtifactKind.STRATEGY, tmp_path / "empty")
