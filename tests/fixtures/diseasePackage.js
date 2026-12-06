// Disease sekmesi testleri için küçük, uydurma bir hastalık düzeyi paketi (gerçek veri değil).
// Terim ağacı hpoPackage.js ile aynı. Belirti kaydı olan 5 hastalık:
//   AHC2 [Hemiplegia], DYT12 [Nervous system], DRAVET [Seizure], SKIN1 [Skin], MIXED [Seizure, Skin]
// Genler: ATP1A3 -> AHC2 + DYT12, SCN1A -> DRAVET, KRT1 -> SKIN1, OTHER -> MIXED, NOHPO -> hastalık yok.
import { HPO_PACKAGE } from './hpoPackage.js';

// IC = -log2(terimi taşıyan hastalık / 5)
const ic = {
  'HP:0000001': 0,
  'HP:0000118': 0,
  'HP:0000707': Math.log2(5 / 4),
  'HP:0001250': Math.log2(5 / 2),
  'HP:0002301': Math.log2(5),
  'HP:0000951': Math.log2(5 / 2),
};

export const DISEASE_PACKAGE = {
  version: '2026-09-01',
  hpoaVersion: '2026-09-02',
  level: 'disease',
  phenotypeRoot: 'HP:0000118',
  terms: HPO_PACKAGE.terms,
  altIds: HPO_PACKAGE.altIds,
  genes: {
    1: ['ATP1A3', 'ENSG1', [], ['OMIM:128235', 'OMIM:614820']],
    2: ['SCN1A', 'ENSG2', [], ['OMIM:607208']],
    3: ['KRT1', 'ENSG3', [], ['OMIM:146590']],
    4: ['NOHPO', 'ENSG4', [], []],
    5: ['OTHER', 'ENSG5', [], ['ORPHA:5']],
  },
  diseases: {
    'OMIM:614820': ['Alternating hemiplegia of childhood 2', ['HP:0002301'], ['HP:0000006']],
    'OMIM:128235': ['Dystonia-12', ['HP:0000707'], ['HP:0000006']],
    'OMIM:607208': ['Dravet syndrome', ['HP:0001250'], []],
    'OMIM:146590': ['Skin disease one', ['HP:0000951'], []],
    'ORPHA:5': ['Seizure and skin syndrome', ['HP:0001250', 'HP:0000951'], []],
  },
  ic,
};
