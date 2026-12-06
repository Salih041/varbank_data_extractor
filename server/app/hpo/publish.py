# HPO paketlerini (gen düzeyi ve hastalık düzeyi) indirir, üretir ve veritabanına kaydeder.
# Sunucuda değil, kendi bilgisayarında çalıştırılır.
#
#   uv run python -m app.hpo.publish                 # yerelde hpo.db'ye yazar
#   uv run python -m app.hpo.publish --force         # sürüm aynı olsa da yeniden üretir
#   uv run python -m app.hpo.publish --from <klasör> # indirmeden, klasördeki dosyalarla üretir
#
# Neon'a yazmak için komutu çalıştırırken DATABASE_URL verilir (DEPLOY.md'de anlatılıyor).

import argparse
import tempfile

from app.config import settings
from app.hpo import build, disease_build, download, store


def publish_from_folder(folder):
    """Gen düzeyi paketini üretip kaydeder."""
    package = build.build_package(folder)
    data = build.package_to_gzip(package)
    store.save_package(package["version"], data)
    return package["version"], len(data)


def publish_disease_from_folder(folder, report=None):
    """Hastalık düzeyi paketini üretip kaydeder."""
    package = disease_build.build_disease_package(folder, report=report)
    data = build.package_to_gzip(package)
    store.save_package(package["version"], data, table=store.DISEASE_TABLE)
    return package["version"], len(data)


def is_current(table, remote):
    current = store.latest_info(table)
    return current is not None and current["version"] == remote


def publish_packages(folder, do_gene, do_disease):
    if do_gene:
        version, size = publish_from_folder(folder)
        print(f"Gen düzeyi paketi kaydedildi: HPO {version}, {size / 1e6:.1f} MB")
    if do_disease:
        version, size = publish_disease_from_folder(folder, report=print)
        print(f"Hastalık düzeyi paketi kaydedildi: HPO {version}, {size / 1e6:.1f} MB")


def main():
    parser = argparse.ArgumentParser(description="HPO paketlerini üretip veritabanına kaydeder.")
    parser.add_argument("--force", action="store_true", help="sürüm aynı olsa da yeniden üret")
    parser.add_argument("--from", dest="folder", help="indirmek yerine bu klasördeki dosyaları kullan")
    args = parser.parse_args()

    target = "Neon (DATABASE_URL)" if store.using_postgres() else f"SQLite ({settings.hpo_db})"
    print("Hedef veritabanı:", target)

    if args.folder:
        publish_packages(args.folder, True, True)
        return

    remote = download.latest_version()
    do_gene = args.force or not is_current(store.GENE_TABLE, remote)
    do_disease = args.force or not is_current(store.DISEASE_TABLE, remote)
    print("GitHub'daki son sürüm:", remote)
    if not do_gene and not do_disease:
        print("İki paket de güncel, bir şey yapılmadı.")
        return
    with tempfile.TemporaryDirectory() as folder:
        print("Dosyalar indiriliyor...")
        download.download_all(folder)
        publish_packages(folder, do_gene, do_disease)


if __name__ == "__main__":
    main()
