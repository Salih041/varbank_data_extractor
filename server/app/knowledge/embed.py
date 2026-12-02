# Metni vektöre çeviren yerel embedding modeli (fastembed, ONNX). İlk kullanımda bir kez yüklenir.
# Hazırlıkta (parçalar) ve aramada (sorgu) aynı model kullanılmalı; yoksa vektörler karşılaştırılamaz.

import threading

import numpy as np

from app.config import settings

# Parçalar küçük gruplar halinde çevrilir: büyük grup bellekte geçici olarak çok yer kaplıyor.
BATCH_SIZE = 4

model = {"instance": None}
lock = threading.Lock()


def get_model():
    with lock:
        if model["instance"] is None:
            from fastembed import TextEmbedding  # yalnızca gerektiğinde yüklenir (testler hızlı kalsın)

            model["instance"] = TextEmbedding(
                settings.embedding_model, cache_dir=settings.embedding_cache_dir or None, threads=1
            )
        return model["instance"]


def normalize(vectors) -> np.ndarray:
    # Uzunluğu 1'e getirilen vektörlerde kosinüs benzerliği düz çarpım (dot product) olur.
    vectors = np.asarray(vectors, dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def embed_documents(texts: list[str]) -> np.ndarray:
    return normalize(list(get_model().embed(texts, batch_size=BATCH_SIZE)))


def embed_query(text: str) -> np.ndarray:
    # query_embed, modelin arama sorguları için beklediği öneki (varsa) ekler.
    return normalize(list(get_model().query_embed(text)))[0]
