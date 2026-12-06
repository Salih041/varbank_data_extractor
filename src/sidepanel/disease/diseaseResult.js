// Disease sekmesinin ekran dışı yardımcıları: okunur metinler, dışa aktarma ve sohbet tablosu.
// Bölümlere ayırma (buildSections) ve terim arama HPO sekmesinden aynen kullanılır.

import { strengthLabel } from '../../shared/hpo/diseaseMatch.js';
import { groupSummary, termName } from '../hpo/hpoResult.js';

export const STRENGTH_TEXT = { strong: 'strong match', moderate: 'moderate match', weak: 'weak match', none: 'no match' };

export function diseaseLabel(disease) {
  return `${disease.id} ${disease.name}`;
}

// "Autosomal recessive inheritance, X-linked inheritance" ya da bilgi yoksa "unknown".
export function inheritanceText(disease, data) {
  if (!disease.inheritance || disease.inheritance.length === 0) return 'unknown';
  return disease.inheritance.map((id) => termName(id, data)).join(', ');
}

// "Focal-onset seizure ↔ Seizure (0.62)"; ortak terim yoksa "Focal-onset seizure: no shared phenotype".
export function termMatchText(detail, data) {
  const patient = termName(detail.term, data);
  if (!detail.common) return `${patient}: no shared phenotype`;
  return `${patient} ↔ ${termName(detail.common, data)} (${detail.quality.toFixed(2)})`;
}

export function matchStrength(detail, minQuality) {
  return detail.matched ? STRENGTH_TEXT[strengthLabel(detail.quality, minQuality)] : 'no match';
}

// "2/3 patient terms"
export function diseaseMatchText(disease, usedCount) {
  return `${disease.matchedCount}/${usedCount} patient terms`;
}

function diseaseSummary(group, data, usedCount) {
  const base = groupSummary(group, data);
  const best = group.gene ? group.gene.best : null;
  return {
    ...base,
    matches: best ? best.details.filter((d) => d.matched).map((d) => termMatchText(d, data)) : [],
    disease: best ? diseaseLabel(best) : '',
    inheritance: best ? inheritanceText(best, data) : '',
    diseaseMatch: best ? diseaseMatchText(best, usedCount) : '',
    otherDiseases: group.gene ? group.gene.diseases.slice(1).map((d) => ({
      disease: diseaseLabel(d),
      matched: d.matchedCount,
      score: Math.round(d.score * 100) / 100,
    })) : [],
  };
}

function hpoLabel(t, data) {
  return `${t.id} ${termName(t.id, data)}`;
}

// JSON olarak indirilecek sonuç.
export function toDiseaseExport(state, sections, data) {
  const terms = state.result.terms;
  const usedCount = terms.used.length;
  return {
    source: {
      site: 'varbank2', grid: 'hpo-disease-filter', page: state.pagingText, level: 'disease',
      hpoVersion: data.version, hpoaVersion: data.hpoaVersion, filteredAt: state.filteredAt,
    },
    thresholds: state.thresholds,
    patientTerms: {
      used: terms.used.map((t) => hpoLabel(t, data)),
      tooGeneral: terms.tooGeneral.map((t) => hpoLabel(t, data)),
      notPhenotype: terms.notPhenotype.map((t) => hpoLabel(t, data)),
      unrecognized: terms.unrecognized,
    },
    genes: sections.genes,
    matched: sections.matched.map((g) => diseaseSummary(g, data, usedCount)),
    noHpoRecord: sections.noRecord.map((g) => diseaseSummary(g, data, usedCount)),
    eliminated: sections.eliminated.map((g) => diseaseSummary(g, data, usedCount)),
  };
}

export const DISEASE_CHAT_CHOICES = {
  matched: 'matched variants',
  withNoRecord: 'matched + no HPO record',
};

export const DISEASE_CHAT_COLUMNS = ['Gene', 'Status', 'Variant', 'Class', 'Genotype', 'MutProt', 'VarFreq', 'pLI', 'Score',
  'Disease', 'Inheritance', 'Disease_match', 'HPO_match', 'OMIM', 'Orphanet', 'MedPred', 'CADD', 'VarInfo'];

function chatRow(group, data, status, usedCount) {
  const s = diseaseSummary(group, data, usedCount);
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
    Disease: s.disease,
    Inheritance: s.inheritance,
    Disease_match: s.diseaseMatch,
    HPO_match: s.matches.join('; '),
    OMIM: s.omim,
    Orphanet: s.orphanet,
    MedPred: s.medPred,
    CADD: s.cadd,
    VarInfo: s.varInfo,
  };
}

// Sohbete gönderilecek tablo; biçim HPO sekmesininkiyle aynı ({patientTerms, source, columns, rows}).
// Eşleşenler önce gelir, sınıra sığmayan satırlar sondan kesilir.
export function toDiseaseChatData(state, sections, data, choice = 'matched') {
  const usedCount = state.result.terms.used.length;
  const rows = sections.matched.map((group) => chatRow(group, data, 'matched', usedCount));
  if (choice === 'withNoRecord') {
    for (const group of sections.noRecord) rows.push(chatRow(group, data, 'no HPO record', usedCount));
  }
  const terms = state.result.terms;
  return {
    patientTerms: { used: terms.used.map((t) => hpoLabel(t, data)), tooGeneral: terms.tooGeneral.map((t) => hpoLabel(t, data)) },
    source: {
      site: 'varbank2', grid: 'hpo-disease-filter', caption: `HPO disease filter: ${DISEASE_CHAT_CHOICES[choice]}`,
      tab: 'Variants', page: state.pagingText,
    },
    columns: DISEASE_CHAT_COLUMNS,
    rows,
  };
}
