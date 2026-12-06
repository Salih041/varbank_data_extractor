// HPO sekmesinin ekran dışı yardımcıları: terim arama, sonucu bölümlere ayırma, dışa aktarma.
// React'e bağlı değiller, ayrı test edilirler.

import { REASON } from '../../shared/hpo/match.js';
import { groupVariants, sortVariants } from '../../shared/hpo/rank.js';
import { formatGenotype } from '../../shared/varbankColumns.js';

// Numunelerin genotipi. Tek numunede yalnızca değer, birden fazlasında "S1: ...; S2: ..." (kimlik yok).
export function genotypeText(samples) {
  const list = samples || [];
  if (list.length === 1) return list[0] ? formatGenotype(list[0]) : '';
  const parts = [];
  for (let i = 0; i < list.length; i++) {
    if (list[i]) parts.push(`S${i + 1}: ${formatGenotype(list[i])}`);
  }
  return parts.join('; ');
}

export function termName(id, data) {
  const term = data.terms[id];
  return term ? term[0] : id;
}

// Metindeki bütün HP kodları, tekrarsız.
export function parseCodes(text) {
  const codes = [];
  for (const match of String(text || '').matchAll(/HP:\d{7}/gi)) {
    const code = match[0].toUpperCase();
    if (!codes.includes(code)) codes.push(code);
  }
  return codes;
}

// Terim adında ve eş anlamlılarında arar. Adı aranan kelimeyle başlayanlar önce gelir.
export function searchTerms(query, data, limit = 10) {
  const q = String(query || '').trim().toLowerCase();
  if (q.length < 3) return [];

  const startsWith = [];
  const contains = [];
  for (const id of Object.keys(data.terms)) {
    const name = data.terms[id][0];
    const synonyms = data.terms[id][2];
    const lowerName = name.toLowerCase();
    if (lowerName.startsWith(q)) {
      startsWith.push({ id, name, synonym: null });
    } else if (lowerName.includes(q)) {
      contains.push({ id, name, synonym: null });
    } else {
      const synonym = synonyms.find((s) => s.toLowerCase().includes(q));
      if (synonym) contains.push({ id, name, synonym });
    }
    if (startsWith.length >= limit) break;
  }
  return startsWith.concat(contains).slice(0, limit);
}

// Filtre sonucunu ekranın bölümlerine ayırır. Her bölüm varyant gruplarından oluşur
// (aynı varyantın transkript satırları tek grup).
export function buildSections(filterResult, sortMode = 'score') {
  const matched = [];
  const noRecord = [];
  const eliminated = [];
  const unfiltered = []; // ayırt edici terim yoksa: hepsi geçer, sıralanamaz
  let noGene = 0;

  for (const group of groupVariants(filterResult.rows)) {
    if (!group.gene) noGene += 1;
    else if (group.gene.reason === REASON.MATCHED) matched.push(group);
    else if (group.gene.reason === REASON.NO_RECORD) noRecord.push(group);
    else if (group.gene.reason === REASON.NO_MATCH) eliminated.push(group);
    else unfiltered.push(group);
  }

  const genes = { matched: 0, noRecord: 0, eliminated: 0, unfiltered: 0, total: filterResult.genes.size };
  for (const gene of filterResult.genes.values()) {
    if (gene.reason === REASON.MATCHED) genes.matched += 1;
    else if (gene.reason === REASON.NO_RECORD) genes.noRecord += 1;
    else if (gene.reason === REASON.NO_MATCH) genes.eliminated += 1;
    else genes.unfiltered += 1;
  }

  return {
    matched: sortVariants(matched, sortMode),
    noRecord: sortVariants(noRecord, 'class'),
    eliminated: sortVariants(eliminated, 'score'),
    unfiltered: sortVariants(unfiltered, 'class'),
    noGene,
    genes,
  };
}

// "Hemiplegia ↔ Hemiplegia (1.00)" gibi okunur açıklama.
export function matchText(match, data) {
  const patient = termName(match.term, data);
  const common = termName(match.common, data);
  return `${patient} ↔ ${common} (${match.quality.toFixed(2)})`;
}

export function groupSummary(group, data) {
  const first = group.rows[0];
  return {
    gene: first.symbol || first.ensGene,
    ensGene: first.ensGene,
    variant: `${first.chr}:${first.start} ${first.ref}>${first.alt}`,
    class: group.worst,
    genotype: genotypeText(first.samples),
    mutProt: [...new Set(group.rows.map((r) => r.mutProt).filter(Boolean))].join(', '),
    omim: first.omim,
    orphanet: first.orphanet || '',
    medPred: first.medPred || '',
    cadd: first.cadd || '',
    varInfo: first.varInfo || '',
    varFreq: first.varFreq || '',
    pli: first.pli || '',
    score: group.gene && group.gene.score !== null ? Math.round(group.gene.score * 100) / 100 : null,
    matches: group.gene ? group.gene.matches.map((m) => matchText(m, data)) : [],
  };
}

// JSON olarak indirilecek sonuç.
export function toExport(state, sections, data) {
  const terms = state.result.terms;
  const label = (t) => `${t.id} ${termName(t.id, data)}`;
  return {
    source: { site: 'varbank2', grid: 'hpo-filter', page: state.pagingText, hpoVersion: data.version, filteredAt: state.filteredAt },
    thresholds: state.thresholds,
    patientTerms: {
      used: terms.used.map(label),
      tooGeneral: terms.tooGeneral.map(label),
      notPhenotype: terms.notPhenotype.map(label),
      unrecognized: terms.unrecognized,
    },
    genes: sections.genes,
    matched: sections.matched.map((g) => groupSummary(g, data)),
    noHpoRecord: sections.noRecord.map((g) => groupSummary(g, data)),
    eliminated: sections.eliminated.map((g) => groupSummary(g, data)),
  };
}

export const CHAT_CHOICES = {
  matched: 'matched variants',
  withNoRecord: 'matched + no HPO record',
};

function chatRow(group, data, status) {
  const s = groupSummary(group, data);
  return {
    Gene: s.gene,
    Status: status,
    Variant: s.variant,
    Class: s.class,
    Genotype: s.genotype,
    MutProt: s.mutProt,
    VarFreq: s.varFreq,
    pLI: s.pli,
    Score: s.score === null ? '' : String(s.score),
    HPO_match: s.matches.join('; '),
    OMIM: s.omim,
    Orphanet: s.orphanet,
    MedPred: s.medPred,
    CADD: s.cadd,
    VarInfo: s.varInfo,
  };
}

// Sohbete gönderilecek tablo. choice: 'matched' ya da 'withNoRecord' (eşleşenler + HPO kaydı olmayanlar).
// Eşleşenler önce gelir: sınıra sığmayan satırlar sondan kesildiği için önce kayıt yok satırları düşer.
// Biçim, Tables sekmesinin çıktısıyla aynı ({source, columns, rows}).
// Hastanın terimleri de gider: filtrede kullanılanlar ve "çok genel" diye ayrılanlar.
// Fenotip olmayan ve tanınmayan kodlar gönderilmez.
export function toChatData(state, sections, data, choice = 'matched') {
  const rows = sections.matched.map((group) => chatRow(group, data, 'matched'));
  if (choice === 'withNoRecord') {
    for (const group of sections.noRecord) rows.push(chatRow(group, data, 'no HPO record'));
  }
  const terms = state.result.terms;
  const label = (t) => `${t.id} ${termName(t.id, data)}`;
  return {
    patientTerms: { used: terms.used.map(label), tooGeneral: terms.tooGeneral.map(label) },
    source: { site: 'varbank2', grid: 'hpo-filter', caption: `HPO filter: ${CHAT_CHOICES[choice]}`, tab: 'Variants', page: state.pagingText },
    columns: ['Gene', 'Status', 'Variant', 'Class', 'Genotype', 'MutProt', 'VarFreq', 'pLI', 'Score', 'HPO_match', 'OMIM',
      'Orphanet', 'MedPred', 'CADD', 'VarInfo'],
    rows,
  };
}
