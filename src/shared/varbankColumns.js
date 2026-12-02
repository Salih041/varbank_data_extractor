// Varbank varyant tablosunun sütunlarıyla ilgili ortak tanımlar (content script ve panel kullanır).

// Varyant yorumlamak için önemli sütunlar (Tables sekmesindeki "Key variant columns" düğmesi).
export const KEY_VARIANT_COLUMNS = [
  'Chr', 'Start', 'End', 'Ref', 'Alt', 'HGNC', 'ConseqClass', 'MutCDNA', 'MutProt', 'VarFreq', 'pLI', 'Ih_wt/het/hom', 'Ih_freq',
  'OMIM', 'Orphanet', 'MedPred dbNSFP', 'CADD Phred', 'VarInfo',
];

// Numune genotip sütunu: başlığı "A:PRID207:SID3261:AID100144:AHC-1P" gibi
// (grup harfi, proje, numune kimlikleri, numune adı). Hücrede "GT=1/1;ARF=0.96;QD=27.7;DP=25;" yazar.
export const SAMPLE_COLUMN_RE = /^[A-Z]:PRID\d+/;

// 1/2: iki farklı alternatif alel (her biri heterozigot)
const ZYGOSITY = { '0/1': 'het', '1/0': 'het', '1/2': 'het', '1/1': 'hom', '0/0': 'wt' };

// "GT=1/1;ARF=0.96;QD=27.7;DP=25;" -> "hom 1/1 (DP 25, ARF 0.96)"
export function formatGenotype(text) {
  const values = {};
  for (const part of String(text || '').split(';')) {
    const [key, value] = part.split('=');
    if (key && value) values[key.trim()] = value.trim();
  }
  if (!values.GT) return String(text || '').trim().slice(0, 40);

  const gt = values.GT.replace('|', '/');
  const details = [];
  if (values.DP) details.push(`DP ${values.DP}`);
  if (values.ARF) details.push(`ARF ${values.ARF}`);
  const zygosity = ZYGOSITY[gt] ? `${ZYGOSITY[gt]} ` : '';
  return `${zygosity}${gt}${details.length ? ` (${details.join(', ')})` : ''}`;
}
