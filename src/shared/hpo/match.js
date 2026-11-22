// HPO fenotip filtresi. Sayfaya ve Chrome'a bağlı değil, yalnızca hesap yapar.
// Kurallar: docs/sartname/hesap_modulu_sartnamesi.pdf (parantez içindeki adlar şartnamedeki karşılıklar).

export const HPO_DEFAULTS = {
  minQuality: 0.3, // ESIK_KALITE
  minIc: 0.5, // MIN_HASTA_IC
};

export const REASON = {
  MATCHED: 'matched', // "eşleşti"
  NO_MATCH: 'no-match', // "eşleşme yok"
  NO_RECORD: 'no-record', // "HPO kaydı yok"
  NO_USABLE_TERMS: 'no-usable-terms', // "ayırt edici hasta terimi yok"
};

// "ENSG1, ENSG2" gibi metinleri listeye çevirir.
function splitList(text) {
  if (!text) return [];
  return String(text)
    .split(/[,;\s]+/)
    .filter((part) => part !== '');
}

// Bir terimin kendisi ve bütün üst terimleri.
function findAncestors(termId, terms) {
  const result = new Set();
  const toVisit = [termId];
  while (toVisit.length > 0) {
    const current = toVisit.pop();
    if (result.has(current) || !terms[current]) continue;
    result.add(current);
    const parents = terms[current][1];
    for (const parent of parents) toVisit.push(parent);
  }
  return result;
}

// Paket biçimi:
//   terms:  { terimId: [ad, [üst terimler], [eş anlamlılar]] }
//   genes:  { genId: [sembol, ensembl, [eski semboller], [doğrudan HPO terimleri]] }  (HGNC'deki bütün genler)
//   ic:     { terimId: sayı },  altIds: { eskiKod: güncelKod },  phenotypeRoot: "HP:0000118"
// Doğrudan terimi olmayan gen "HPO kaydı yok" demektir.
// (veriyiHazirla)
export function prepareData(pkg) {
  const ancestors = new Map();
  for (const termId of Object.keys(pkg.terms)) {
    ancestors.set(termId, findAncestors(termId, pkg.terms));
  }

  const geneTerms = new Map(); // yalnızca HPO kaydı olan genler
  const geneInfo = new Map();
  const byEnsembl = new Map();
  const bySymbol = new Map();
  const byPrevious = new Map();
  const ambiguous = new Set();

  for (const geneId of Object.keys(pkg.genes)) {
    const gene = pkg.genes[geneId];
    const symbol = gene[0];
    const ensembl = gene[1];
    const previousSymbols = gene[2];
    const directTerms = gene[3];

    if (directTerms.length > 0) {
      const allTerms = new Set();
      for (const term of directTerms) {
        const termAncestors = ancestors.get(term) || [];
        for (const a of termAncestors) allTerms.add(a);
      }
      geneTerms.set(geneId, allTerms);
    }

    geneInfo.set(geneId, { symbol, ensembl });
    if (ensembl) byEnsembl.set(ensembl.toUpperCase(), geneId);
    bySymbol.set(symbol.toUpperCase(), geneId);

    for (const previous of previousSymbols) {
      const key = previous.toUpperCase();
      if (byPrevious.has(key) && byPrevious.get(key) !== geneId) ambiguous.add(key);
      byPrevious.set(key, geneId);
    }
  }

  // Birden fazla gene ait eski sembol yanlış gene götürebilir, kullanılmaz.
  for (const key of ambiguous) byPrevious.delete(key);

  return {
    version: pkg.version,
    terms: pkg.terms, // ad ve eş anlamlılar: arama ve açıklamalar için
    phenotypeRoot: pkg.phenotypeRoot || null,
    ic: pkg.ic,
    altIds: pkg.altIds || {},
    ancestors,
    geneTerms,
    geneInfo,
    byEnsembl,
    bySymbol,
    byPrevious,
    totalGenes: geneTerms.size,
  };
}

// Geni bütün HGNC içinde arar: önce Ensembl kimliği, sonra güncel sembol, sonra eski sembol.
// Takma adlara bakılmaz, gerçek veride yanlış gene götürdüler (GPT -> DPAGT1).
// Bulursa { id, via }, bulamazsa null döner.
// (genTerimleriniAl)
export function findGene(row, data) {
  for (const ensembl of splitList(row.ensGene)) {
    const id = data.byEnsembl.get(ensembl.toUpperCase());
    if (id) return { id, via: 'ensembl' };
  }

  const symbols = splitList(row.symbol).map((s) => s.toUpperCase());
  for (const symbol of symbols) {
    const id = data.bySymbol.get(symbol);
    if (id) return { id, via: 'symbol' };
  }
  for (const symbol of symbols) {
    const id = data.byPrevious.get(symbol);
    if (id) return { id, via: 'previous' };
  }
  return null;
}

// Hasta terimlerini dört gruba ayırır: kullanılacak, çok genel, belirti değil, tanınmayan.
// (hastaTerimleriniHazirla)
export function prepareTerms(codes, data, settings = HPO_DEFAULTS) {
  const result = { used: [], tooGeneral: [], notPhenotype: [], unrecognized: [] };
  const maxIc = Math.log2(data.totalGenes);
  const seen = new Set();

  for (const code of codes) {
    const original = String(code || '').trim().toUpperCase();
    if (original === '') continue;

    const id = data.altIds[original] || original; // eski kodu güncel koda çevir
    if (seen.has(id)) continue;
    seen.add(id);

    if (!data.ancestors.has(id)) {
      result.unrecognized.push(original);
      continue;
    }
    if (data.phenotypeRoot && !data.ancestors.get(id).has(data.phenotypeRoot)) {
      result.notPhenotype.push({ id, original });
      continue;
    }

    let ic = data.ic[id];
    if (ic === undefined) ic = maxIc; // hiçbir gende yoksa en özgül sayılır

    if (ic >= settings.minIc) result.used.push({ id, ic, original });
    else result.tooGeneral.push({ id, ic, original });
  }
  return result;
}

// Hasta teriminin ataları içinde gende de bulunan, IC'si en yüksek terimi (MICA) bulur.
// kalite = MICA'nın IC'si / hasta teriminin IC'si
// IC'si 0 olan terim hiçbir zaman MICA olmaz, çünkü karşılaştırma ">" ile yapılır.
// (terimKarsilastir)
export function compareTerm(termId, termIc, geneTermSet, data) {
  let mica = null;
  let micaIc = 0;

  for (const ancestor of data.ancestors.get(termId)) {
    if (!geneTermSet.has(ancestor)) continue;
    const ic = data.ic[ancestor] || 0;
    if (ic > micaIc) {
      micaIc = ic;
      mica = ancestor;
    }
  }

  const quality = mica ? micaIc / termIc : 0;
  return { mica, micaIc, quality };
}

// Bir geni hasta terimleriyle karşılaştırır.
// En az bir terim eşleşirse gen geçer. Skor yalnızca sıralama içindir.
// (genDegerlendir)
export function evaluateGene(row, usedTerms, data, settings = HPO_DEFAULTS) {
  const found = findGene(row, data);
  const result = {
    geneId: found ? found.id : null,
    via: found ? found.via : null,
    passed: true,
    reason: '',
    score: null,
    matches: [],
  };

  if (!found || !data.geneTerms.has(found.id)) {
    result.reason = REASON.NO_RECORD;
    return result;
  }
  if (usedTerms.length === 0) {
    result.reason = REASON.NO_USABLE_TERMS;
    return result;
  }

  const geneTermSet = data.geneTerms.get(found.id);
  let total = 0;

  for (const term of usedTerms) {
    const comparison = compareTerm(term.id, term.ic, geneTermSet, data);
    total += comparison.micaIc; // eşleşmeyen terim de skora girer

    if (comparison.mica && comparison.quality >= settings.minQuality) {
      result.matches.push({
        term: term.id,
        common: comparison.mica,
        quality: Math.round(comparison.quality * 100) / 100,
        weak: comparison.quality < 1,
      });
    }
  }

  result.passed = result.matches.length > 0;
  result.reason = result.passed ? REASON.MATCHED : REASON.NO_MATCH;
  result.score = total / usedTerms.length;
  return result;
}

// Bütün satırları filtreler. Satır { symbol, ensGene, ... } ya da yalnızca gen sembolü olabilir.
// Aynı gen birçok transkript satırında göründüğü için her gen bir kez hesaplanır.
// (hesapla)
export function runFilter(rows, codes, data, settings = HPO_DEFAULTS) {
  const terms = prepareTerms(codes, data, settings);
  const genes = new Map(); // anahtar -> genin sonucu
  const resultRows = [];
  let noRecordCount = 0;

  for (const input of rows) {
    const row = typeof input === 'string' ? { symbol: input } : input;
    const symbol = String(row.symbol || '').trim();
    const ensGene = String(row.ensGene || '').trim();

    if (symbol === '' && ensGene === '') {
      resultRows.push({ ...row, gene: null }); // "gen yok"
      continue;
    }

    const key = ensGene.toUpperCase() + '|' + symbol.toUpperCase();
    if (!genes.has(key)) {
      const evaluation = evaluateGene({ symbol, ensGene }, terms.used, data, settings);
      genes.set(key, { symbol, ensGene, ...evaluation });
      if (evaluation.reason === REASON.NO_RECORD) noRecordCount += 1;
    }
    resultRows.push({ ...row, gene: genes.get(key) });
  }

  return { terms, genes, rows: resultRows, noRecordCount };
}
