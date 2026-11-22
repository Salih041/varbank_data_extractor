// HPO sekmesi testleri için küçük, uydurma bir paket ve Varbank satırları (gerçek veri değil).
//
// Ağaç: All > Phenotypic abnormality > Nervous system > {Seizure, Hemiplegia};  Phenotypic abnormality > Skin
//       All > Mode of inheritance > Autosomal dominant inheritance
// HPO kayıtlı 4 gen: ATP1A3 (Hemiplegia), SCN1A (Seizure), KRT1 (Skin), OTHER (Seizure + Skin).
// NOHPO HGNC'de var ama HPO kaydı yok.

const terms = {
  'HP:0000001': ['All', [], []],
  'HP:0000118': ['Phenotypic abnormality', ['HP:0000001'], []],
  'HP:0000707': ['Abnormality of the nervous system', ['HP:0000118'], []],
  'HP:0001250': ['Seizure', ['HP:0000707'], ['Epileptic seizure']],
  'HP:0002301': ['Hemiplegia', ['HP:0000707'], []],
  'HP:0000951': ['Abnormality of the skin', ['HP:0000118'], []],
  'HP:0000005': ['Mode of inheritance', ['HP:0000001'], []],
  'HP:0000006': ['Autosomal dominant inheritance', ['HP:0000005'], []],
};

// IC = -log2(terimi taşıyan gen / 4)
const ic = {
  'HP:0000001': 0,
  'HP:0000118': 0,
  'HP:0000707': -Math.log2(3 / 4),
  'HP:0001250': 1,
  'HP:0002301': 2,
  'HP:0000951': 1,
};

export const HPO_PACKAGE = {
  version: '2026-09-01',
  phenotypeRoot: 'HP:0000118',
  terms,
  altIds: { 'HP:0099999': 'HP:0002301' },
  genes: {
    1: ['ATP1A3', 'ENSG1', [], ['HP:0002301']],
    2: ['SCN1A', 'ENSG2', [], ['HP:0001250']],
    3: ['KRT1', 'ENSG3', [], ['HP:0000951']],
    4: ['NOHPO', 'ENSG4', [], []],
    5: ['OTHER', 'ENSG5', [], ['HP:0001250', 'HP:0000951']],
  },
  ic,
};

const row = (symbol, ensGene, start, conseqClass, mutProt, omim = '') => ({
  chr: '1', start, ref: 'A', alt: 'T', ensGene, symbol, conseqClass, consequence: conseqClass,
  mutCDNA: '', mutProt, varFreq: '', omim, pli: '', inhouse: '',
  samples: ['GT=0/1;ARF=0.45;QD=20.1;DP=31;'],
});

export const VARBANK_ROWS = [
  row('ATP1A3', 'ENSG1', '100', 'MISSENSE', 'p.Val333Asp', '[MIM:614820]Alternating hemiplegia'),
  row('ATP1A3', 'ENSG1', '100', 'MISSENSE', 'p.Val322Asp', '[MIM:614820]Alternating hemiplegia'),
  row('ATP1A3', 'ENSG1', '100', 'MISSENSE', 'p.Val335Asp', '[MIM:614820]Alternating hemiplegia'),
  row('SCN1A', 'ENSG2', '200', 'LOF', 'p.Arg10*'),
  row('KRT1', 'ENSG3', '300', 'MISSENSE', 'p.Gly5Ser'),
  row('NOHPO', 'ENSG4', '400', 'SPLICE', '', '[MIM:1]Some disease'),
];

// Hasta: Hemiplegia + Seizure.
// ATP1A3: Hemiplegia kalite 1, Seizure ile ortak terim Nervous system (kalite 0,42, zayıf) -> skor 1,21
// SCN1A:  Seizure kalite 1 -> skor 0,71.  KRT1: elenir.  NOHPO: HPO kaydı yok.
export const PATIENT_CODES = ['HP:0002301', 'HP:0001250'];
