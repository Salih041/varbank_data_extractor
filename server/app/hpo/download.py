# Paketler için gereken kaynak dosyaları indirir ve HPO'nun en son sürüm adını öğrenir.
#
# Elle çalıştırmak için:
#   uv run python -m app.hpo.download <klasör>

import json
import sys
import urllib.request
from pathlib import Path

HPO_RELEASE = "https://github.com/obophenotype/human-phenotype-ontology/releases/latest/download/"
SOURCES = {
    "hp.obo": HPO_RELEASE + "hp.obo",
    "genes_to_phenotype.txt": HPO_RELEASE + "genes_to_phenotype.txt",
    # Hastalık düzeyi paketi için
    "phenotype.hpoa": HPO_RELEASE + "phenotype.hpoa",
    "genes_to_disease.txt": HPO_RELEASE + "genes_to_disease.txt",
    "hgnc_complete_set.txt": "https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt",
}
LATEST_RELEASE_API = "https://api.github.com/repos/obophenotype/human-phenotype-ontology/releases/latest"

TIMEOUT_SECONDS = 60
MAX_FILE_BYTES = 200 * 1024 * 1024  # bugün en büyüğü ~36 MB (phenotype.hpoa); çok daha büyüğü bir terslik demektir
CHUNK_BYTES = 1024 * 1024
HEADERS = {"User-Agent": "table-extractor-server"}


def latest_version():
    """GitHub'daki son HPO sürümünün adı, ör. "v2026-09-01" -> "2026-09-01"."""
    request = urllib.request.Request(LATEST_RELEASE_API, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        tag = json.load(response)["tag_name"]
    return tag.removeprefix("v")


def download_file(url, target):
    """Dosyayı parça parça indirir. Boyut sınırı aşılırsa yarım dosyayı silip hata verir."""
    request = urllib.request.Request(url, headers=HEADERS)
    size = 0
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response, open(target, "wb") as out:
        while True:
            chunk = response.read(CHUNK_BYTES)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                out.close()
                Path(target).unlink()
                raise ValueError(f"{url} {MAX_FILE_BYTES // (1024 * 1024)} MB sınırını aşıyor")
            out.write(chunk)
    return size


def download_all(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        size = download_file(url, folder / name)
        print(f"  {name}: {size / 1e6:.1f} MB")
    return folder


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Kullanım: uv run python -m app.hpo.download <klasör>")
    print("Son HPO sürümü:", latest_version())
    download_all(sys.argv[1])
