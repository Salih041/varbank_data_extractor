# HPO paketinin saklanması (store.py), publish komutu ve /hpo adresleri.
# Her test kendi geçici SQLite dosyasını kullanır; gerçek Neon'a ya da internete gidilmez.

import gzip
import json
from pathlib import Path

import pytest

from app import rate_limit
from app.config import settings
from app.hpo import publish, store

FIXTURES = Path(__file__).parent / "fixtures" / "hpo"


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "database_url", None)
    monkeypatch.setattr(settings, "hpo_db", str(tmp_path / "hpo.db"))
    monkeypatch.setitem(store.cache, "version", None)
    monkeypatch.setitem(store.cache, "data", None)
    rate_limit.reset()


def test_empty_store(db):
    assert store.latest_info() is None
    assert store.latest_package() is None


def test_save_and_read(db):
    store.save_package("2026-09-01", b"paket")
    info = store.latest_info()
    assert info["version"] == "2026-09-01"
    assert info["sizeBytes"] == 5
    assert store.latest_package() == ("2026-09-01", b"paket")


def test_only_last_two_versions_are_kept(db):
    store.save_package("2026-07-01", b"a")
    store.save_package("2026-08-01", b"b")
    store.save_package("2026-09-01", b"c")
    connection = store.connect()
    versions = [row[0] for row in connection.execute("SELECT version FROM hpo_package ORDER BY version")]
    connection.close()
    assert versions == ["2026-08-01", "2026-09-01"]
    assert store.latest_package() == ("2026-09-01", b"c")


def test_same_version_is_replaced(db):
    store.save_package("2026-09-01", b"eski")
    store.save_package("2026-09-01", b"yeni")
    assert store.latest_package() == ("2026-09-01", b"yeni")


def test_publish_from_folder(db):
    version, size = publish.publish_from_folder(FIXTURES)
    assert version == "2026-09-01"
    saved = json.loads(gzip.decompress(store.latest_package()[1]))
    assert saved["phenotypeRoot"] == "HP:0000118"
    assert store.latest_info()["sizeBytes"] == size


def test_version_endpoint_404_without_package(db, client):
    response = client.get("/hpo/version")
    assert response.status_code == 404
    assert response.json() == {"detail": "NO_PACKAGE"}


def test_version_and_package_endpoints(db, client):
    publish.publish_from_folder(FIXTURES)

    info = client.get("/hpo/version").json()
    assert info["version"] == "2026-09-01"

    response = client.get("/hpo/package")
    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    package = response.json()  # istemci gzip'i kendisi açar
    assert package["version"] == "2026-09-01"
    assert package["genes"]["7"] == ["H", "ENSG00000000007", [], []]


def test_package_endpoint_needs_no_access_key(db, client):
    publish.publish_from_folder(FIXTURES)
    response = client.get("/hpo/package", headers={"Authorization": ""})
    assert response.status_code == 200


def test_package_download_rate_limit(db, client, monkeypatch):
    publish.publish_from_folder(FIXTURES)
    monkeypatch.setattr(rate_limit, "HPO_DOWNLOADS_PER_HOUR", 2)
    assert client.get("/hpo/package").status_code == 200
    assert client.get("/hpo/package").status_code == 200
    assert client.get("/hpo/package").status_code == 429
