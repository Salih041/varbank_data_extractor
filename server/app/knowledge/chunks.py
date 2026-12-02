# Bilgi dosyasını aranabilir parçalara böler: her "## " başlığı bir parça.

import hashlib
from pathlib import Path

GUIDE_PATH = Path(__file__).resolve().parents[2] / "knowledge" / "varbank_guide.md"


def split_chunks(text: str) -> list[dict]:
    chunks = []
    for part in text.split("\n## ")[1:]:  # ilk parça dosyanın başlığı ve açıklaması
        heading, _, body = part.partition("\n")
        chunks.append({"heading": heading.strip(), "text": body.strip()})
    return chunks


def load_chunks(path: Path | None = None) -> list[dict]:
    return split_chunks((path or GUIDE_PATH).read_text(encoding="utf-8"))


def fingerprint(chunks: list[dict], model: str) -> str:
    # Metin ya da embedding modeli değişince parmak izi de değişir ve vektörler yeniden oluşturulur.
    digest = hashlib.sha256(model.encode())
    for chunk in chunks:
        digest.update(chunk["heading"].encode())
        digest.update(chunk["text"].encode())
    return digest.hexdigest()


def embedding_text(chunk: dict) -> str:
    # Başlık da vektöre katılır: "VarFreq" gibi sütun adları genelde başlıkta geçiyor.
    return f"{chunk['heading']}\n{chunk['text']}"
