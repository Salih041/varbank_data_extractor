# HPO paketini indirir, üretir ve veritabanına kaydeder. Sunucuda değil, kendi bilgisayarında çalıştırılır.
#
#   uv run python -m app.hpo.publish                 # yerelde hpo.db'ye yazar
#   uv run python -m app.hpo.publish --force         # sürüm aynı olsa da yeniden üretir
#   uv run python -m app.hpo.publish --from <klasör> # indirmeden, klasördeki dosyalarla üretir
#
# Neon'a yazmak için komutu çalıştırırken DATABASE_URL verilir (DEPLOY.md'de anlatılıyor).

import argparse
import tempfile

from app.config import settings
from app.hpo import build, download, store


def publish_from_folder(folder):
    package = build.build_package(folder)
    data = build.package_to_gzip(package)
    store.save_package(package["version"], data)
    return package["version"], len(data)


def main():
    parser = argparse.ArgumentParser(description="HPO paketini üretip veritabanına kaydeder.")
    parser.add_argument("--force", action="store_true", help="sürüm aynı olsa da yeniden üret")
    parser.add_argument("--from", dest="folder", help="indirmek yerine bu klasördeki dosyaları kullan")
    args = parser.parse_args()

    target = "Neon (DATABASE_URL)" if store.using_postgres() else f"SQLite ({settings.hpo_db})"
    print("Hedef veritabanı:", target)

    if args.folder:
        version, size = publish_from_folder(args.folder)
    else:
        remote = download.latest_version()
        current = store.latest_info()
        print("GitHub'daki son sürüm:", remote, "| veritabanındaki:", current["version"] if current else "yok")
        if current and current["version"] == remote and not args.force:
            print("Zaten güncel, bir şey yapılmadı.")
            return
        with tempfile.TemporaryDirectory() as folder:
            print("Dosyalar indiriliyor...")
            download.download_all(folder)
            version, size = publish_from_folder(folder)

    print(f"Kaydedildi: HPO {version}, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
