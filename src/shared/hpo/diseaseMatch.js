// Hastalık düzeyinde HPO filtresi. Hasta, genin bağlı olduğu her hastalıkla ayrı ayrı karşılaştırılır.
// Kurallar: şartname sunumu ve test_eslestirme_hastalik.py (parantez içindeki adlar oradaki karşılıklar).
// Gen bulma ve sonuç nedenleri gen düzeyindeki match.js ile aynıdır.

import { HPO_DEFAULTS, REASON, findGene } from './match.js';

const NO_SYMBOL = '-';

// Bir terimin kendisi ve bütün üst terimleri.
function findAncestors(termId, terms) {
  const result = new Set();
  const toVisit = [termId];
  while (toVisit.length > 0) {
    const current = toVisit.pop();
    if (result.has(current) || !terms[current]) continue;
    result.add(current);
    for (const parent of terms[current][1]) toVisit.push(parent);
  }
  return result;
}

// Paket biçimi (server/app/hpo/disease_build.py):
//   terms:    { terimId: [ad, [üst terimler], [eş anlamlılar]] }
//   genes:    { genId: [sembol, ensembl, [eski semboller], [hastalık kimlikleri]] }
//   diseases: { hastalıkId: [ad, [doğrudan belirtiler], [kalıtım terimleri]] }
//   ic, altIds, phenotypeRoot
// Hastalık listesi boş olan gen "HPO kaydı yok" demektir.
export function prepareDiseaseData(pkg) {
  const ancestors = new Map();
  for (const termId of Object.keys(pkg.terms)) {
    ancestors.set(termId, findAncestors(termId, pkg.terms));
  }

  // Her hastalığın belirtileri, üst terimleriyle genişletilmiş olarak (şartname: diseaseTerms).
  const diseaseTerms = new Map();
  for (const diseaseId of Object.keys(pkg.diseases)) {
    const expanded = new Set();
    for (const term of pkg.diseases[diseaseId][1]) {
      for (const a of ancestors.get(term) || []) expanded.add(a);
    }
    diseaseTerms.set(diseaseId, expanded);
  }

  // Gen arama tabloları match.js'teki findGene ile kullanılır.
  const geneTerms = new Map(); // genId -> [hastalık kimlikleri]; findGene "kayıt var mı" diye bakar
  const byEnsembl = new Map();
  const bySymbol = new Map();
  const byPrevious = new Map();
  const ambiguous = new Set();

  for (const geneId of Object.keys(pkg.genes)) {
    const [symbol, ensembl, previousSymbols, diseases] = pkg.genes[geneId];
    if (diseases.length > 0) geneTerms.set(geneId, diseases);
    if (ensembl) byEnsembl.set(ensembl.toUpperCase(), geneId);
    // HPO, adı olmayan genlere "-" sembolü veriyor; bunlar sembolle aranmaz.
    if (symbol && symbol !== NO_SYMBOL) bySymbol.set(symbol.toUpperCase(), geneId);
    for (const previous of previousSymbols) {
      const key = previous.toUpperCase();
      if (byPrevious.has(key) && byPrevious.get(key) !== geneId) ambiguous.add(key);
      byPrevious.set(key, geneId);
    }
  }
  for (const key of ambiguous) byPrevious.delete(key);

  return {
    level: 'disease',
    version: pkg.version,
    hpoaVersion: pkg.hpoaVersion || '',
    terms: pkg.terms,
    diseases: pkg.diseases,
    phenotypeRoot: pkg.phenotypeRoot || null,
    ic: pkg.ic,
    altIds: pkg.altIds || {},
    ancestors,
    diseaseTerms,
    geneTerms,
    byEnsembl,
    bySymbol,
    byPrevious,
  };
}

// Terimin kendi IC'si yoksa (hiçbir hastalıkta kayıtlı değilse) IC'si olan üst terimlerinin
// en yükseği kullanılır; hiçbiri yoksa 0. (hasta_ic_bul)
export function patientTermIc(termId, data) {
  if (data.ic[termId] !== undefined) return data.ic[termId];
  let best = 0;
  let found = false;
  for (const a of data.ancestors.get(termId) || []) {
    if (data.ic[a] !== undefined && (!found || data.ic[a] > best)) {
      best = data.ic[a];
      found = true;
    }
  }
  return best;
}

// Hasta terimlerini dört gruba ayırır: kullanılacak, çok genel, belirti değil, tanınmayan.
// (Hasta terimlerini hazırlama)
export function prepareDiseaseTerms(codes, data, settings = HPO_DEFAULTS) {
  const result = { used: [], tooGeneral: [], notPhenotype: [], unrecognized: [] };
  const seen = new Set();

  for (const code of codes) {
    const original = String(code || '').trim().toUpperCase();
    if (original === '') continue;

    const id = data.altIds[original] || original;
    if (seen.has(id)) continue;
    seen.add(id);

    if (!data.ancestors.has(id)) {
      result.unrecognized.push(original);
      continue;
    }
    // Kalıtım gibi "belirti olmayan" terimler kullanılmaz (gen düzeyindeki kuralın aynısı).
    if (data.phenotypeRoot && !data.ancestors.get(id).has(data.phenotypeRoot)) {
      result.notPhenotype.push({ id, original });
      continue;
    }

    const ic = patientTermIc(id, data);
    if (ic >= settings.minIc) result.used.push({ id, ic, original });
    else result.tooGeneral.push({ id, ic, original });
  }
  return result;
}

// Kaliteden okunur etiket. 0,7 ve 0,5 görsel sınırlardır, filtre kararını etkilemez. (guc_etiketi)
export function strengthLabel(quality, minQuality = HPO_DEFAULTS.minQuality) {
  if (quality >= 0.7) return 'strong';
  if (quality >= 0.5) return 'moderate';
  if (quality >= minQuality) return 'weak';
  return 'none';
}

// Bir hastalığı hasta terimleriyle karşılaştırır. (hastalik_degerlendir)
// Her terim için: hasta teriminin ataları ∩ hastalığın kümesi içinde IC'si en yüksek terim (MICA),
// kalite = MICA'nın IC'si / hasta teriminin IC'si. Skor = MICA IC'lerinin ortalaması (eşleşmeyenler dahil).
export function evaluateDisease(diseaseId, usedTerms, data, settings = HPO_DEFAULTS) {
  const diseaseSet = data.diseaseTerms.get(diseaseId);
  const details = [];
  let total = 0;
  let matchedCount = 0;

  for (const term of usedTerms) {
    let mica = null;
    let micaIc = 0;
    for (const a of data.ancestors.get(term.id)) {
      if (!diseaseSet.has(a)) continue;
      const ic = data.ic[a] || 0;
      if (ic > micaIc) {
        micaIc = ic;
        mica = a;
      }
    }
    const quality = mica ? micaIc / term.ic : 0;
    const matched = Boolean(mica) && quality >= settings.minQuality;
    total += micaIc;
    if (matched) matchedCount += 1;
    details.push({ term: term.id, common: mica, commonIc: micaIc, quality: Math.round(quality * 100) / 100, matched });
  }

  const info = data.diseases[diseaseId];
  return {
    id: diseaseId,
    name: info[0],
    inheritance: info[2],
    passed: matchedCount > 0,
    matchedCount,
    score: total / usedTerms.length,
    details,
  };
}

// Bir geni bağlı olduğu bütün hastalıklarla karşılaştırır. Hastalıklar sıralanır: önce eşleşenler,
// sonra eşleşen terim sayısı, sonra skor. En iyi hastalık genin sonucudur.
export function evaluateGeneByDisease(row, usedTerms, data, settings = HPO_DEFAULTS) {
  const found = findGene(row, data);
  const result = {
    geneId: found ? found.id : null,
    via: found ? found.via : null,
    passed: true,
    reason: '',
    score: null,
    best: null,
    diseases: [],
    matches: [], // en iyi hastalıkta eşleşen terimler (gen düzeyiyle aynı alan adı)
  };

  // Gen pakette yoksa ya da bağlı hastalıklarının belirti kaydı yoksa: geçer, "HPO kaydı yok".
  if (!found || !data.geneTerms.has(found.id)) {
    result.reason = REASON.NO_RECORD;
    return result;
  }
  if (usedTerms.length === 0) {
    result.reason = REASON.NO_USABLE_TERMS;
    return result;
  }

  const diseases = data.geneTerms.get(found.id).map((id) => evaluateDisease(id, usedTerms, data, settings));
  diseases.sort((a, b) => Number(b.passed) - Number(a.passed) || b.matchedCount - a.matchedCount || b.score - a.score);

  const best = diseases[0];
  result.diseases = diseases;
  result.best = best;
  result.passed = best.passed;
  result.reason = best.passed ? REASON.MATCHED : REASON.NO_MATCH;
  result.score = best.score;
  result.matches = best.details.filter((d) => d.matched);
  return result;
}

// Bütün satırları filtreler. Aynı gen birçok transkript satırında göründüğü için her gen bir kez hesaplanır.
export function runDiseaseFilter(rows, codes, data, settings = HPO_DEFAULTS) {
  const terms = prepareDiseaseTerms(codes, data, settings);
  const genes = new Map();
  const resultRows = [];
  let noRecordCount = 0;

  for (const input of rows) {
    const row = typeof input === 'string' ? { symbol: input } : input;
    const symbol = String(row.symbol || '').trim();
    const ensGene = String(row.ensGene || '').trim();

    // Varbank'ta gen adı olmayan satır boş ya da "-" olabilir.
    if ((symbol === '' || symbol === NO_SYMBOL) && ensGene === '') {
      resultRows.push({ ...row, gene: null });
      continue;
    }

    const key = ensGene.toUpperCase() + '|' + symbol.toUpperCase();
    if (!genes.has(key)) {
      const evaluation = evaluateGeneByDisease({ symbol, ensGene }, terms.used, data, settings);
      genes.set(key, { symbol, ensGene, ...evaluation });
      if (evaluation.reason === REASON.NO_RECORD) noRecordCount += 1;
    }
    resultRows.push({ ...row, gene: genes.get(key) });
  }

  return { terms, genes, rows: resultRows, noRecordCount };
}
