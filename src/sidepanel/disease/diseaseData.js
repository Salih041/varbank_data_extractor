// Hastalık düzeyi HPO paketi (Disease sekmesi). Gen paketinden ayrı indirilir ve saklanır.

import { prepareDiseaseData } from '../../shared/hpo/diseaseMatch.js';
import { createPackageStore } from '../hpo/hpoData.js';

export const diseaseStore = createPackageStore({
  path: '/hpo/disease',
  metaKey: 'diseaseMeta',
  packageKey: 'diseasePackage',
  keys: ['terms', 'genes', 'diseases', 'ic', 'altIds'],
  prepare: prepareDiseaseData,
});
