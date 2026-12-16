# Metinden hafıza anahtarlarını çıkarır: gen sembolü, varyant (GEN:p.Değişim), HPO kodu, ClinVar ve OMIM numarası.
# Anahtarlar tam eşleşme içindir; vektörün ayıramadığı kodları (HP:0001250 / HP:0001251) birbirinden ayırır.

import re

HPO_RE = re.compile(r"\bHP:\d{7}\b")
OMIM_RE = re.compile(r"\bMIM:?\s?(\d{6})\b")
CLINVAR_RE = re.compile(r"\bCLINVAR[=:\s]\s*(\d+)\b|/clinvar/variation/(\d+)", re.IGNORECASE)
# "ATP1A3 p.Asp801Asn" veya "ATP1A3:p.Asp801Asn"
VARIANT_RE = re.compile(r"\b([A-Z][A-Z0-9-]{1,14})[\s:(]+(p\.\(?[A-Z][a-z]{2}\d{1,5}(?:[A-Z][a-z]{2}|\*|=)\)?)")
# Gen sembolüne benzeyen büyük harfli sözcükler. Metinlerde yalnızca rakam içerenler alınır (ATP1A3, SCN1A);
# rakamsız büyük harfli sözcükler (DNA, AHC, LOF) çoğunlukla gen değildir.
WORD_RE = re.compile(r"\b[A-Z][A-Z0-9-]{1,14}\b")


def protein_key(gene: str, protein_change: str) -> str:
    return f"{gene}:{protein_change.replace('(', '').replace(')', '')}".upper()


def from_text(text: str, all_symbols: bool = False) -> list[str]:
    # all_symbols=True: rakamsız büyük harfli sözcükler de alınır. Kullanıcının sorusunda kullanılır: soruda geçen
    # "TTN" gibi bir gen kaçmasın. Yanlışlıkla alınan sözcük zararsızdır; eşleşme için hafızada da olması gerekir.
    keys = set(HPO_RE.findall(text))
    keys |= {f"OMIM:{number}" for number in OMIM_RE.findall(text)}
    keys |= {f"CLINVAR:{a or b}" for a, b in CLINVAR_RE.findall(text)}
    for gene, protein in VARIANT_RE.findall(text):
        keys |= {gene, protein_key(gene, protein)}
    for word in WORD_RE.findall(text):
        if word.startswith("HP") and word[2:].isdigit():
            continue
        if all_symbols or any(ch.isdigit() for ch in word):
            keys.add(word)
    return sorted(key.upper() for key in keys)
