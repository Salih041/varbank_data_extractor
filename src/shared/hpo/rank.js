// Varyantları gruplama ve sıralama. Girdi, runFilter'ın döndürdüğü satırlardır.

export const CLASS_ORDER = ['LOF', 'SPLICE', 'MISSENSE'];

// LOF 0, SPLICE 1, MISSENSE 2, diğerleri 3. Küçük sayı daha ağır demek.
function classRank(className) {
  const index = CLASS_ORDER.indexOf(className);
  if (index === -1) return CLASS_ORDER.length;
  return index;
}

// "MISSENSE,SPLICE" -> "SPLICE"
export function worstClass(text) {
  const parts = String(text || '').toUpperCase().split(/[,;\s]+/);
  let worst = '';
  for (const part of parts) {
    if (part === '') continue;
    if (worst === '' || classRank(part) < classRank(worst)) worst = part;
  }
  return worst;
}

export function variantKey(row) {
  const parts = [row.chr, row.start, row.ref, row.alt];
  return parts.map((p) => String(p || '').trim()).join(':');
}

// Aynı varyantın transkript satırlarını (aynı Chr:Start:Ref:Alt ve aynı gen) tek grupta toplar.
// Grubun sınıfı, satırlarının en ağır sınıfıdır.
export function groupVariants(rows) {
  const groups = new Map();

  for (let i = 0; i < rows.length; i++) {
    const row = rows[i];
    let position = variantKey(row);
    if (position === ':::') position = 'satir-' + i; // konum bilgisi yoksa birleştirme
    const key = position + '|' + String(row.symbol || '').trim().toUpperCase();

    if (!groups.has(key)) {
      groups.set(key, { key, gene: row.gene, rows: [], worst: '' });
    }
    const group = groups.get(key);
    group.rows.push(row);
    group.worst = worstClass(group.worst + ',' + (row.conseqClass || ''));
  }

  return Array.from(groups.values());
}

// Büyük skor önce, skoru olmayan en sona.
function compareScore(a, b) {
  const scoreA = a.gene ? a.gene.score : null;
  const scoreB = b.gene ? b.gene.score : null;
  if (scoreA === scoreB) return 0;
  if (scoreA === null) return 1;
  if (scoreB === null) return -1;
  return scoreB - scoreA;
}

function compareClass(a, b) {
  return classRank(a.worst) - classRank(b.worst);
}

function compareSymbol(a, b) {
  const symbolA = String(a.rows[0].symbol || '');
  const symbolB = String(b.rows[0].symbol || '');
  return symbolA.localeCompare(symbolB);
}

// mode 'score': önce skor, eşitse sınıf (LOF -> SPLICE -> MISSENSE).
// mode 'class': önce sınıf, eşitse skor.
export function sortVariants(groups, mode = 'score') {
  const sorted = [...groups];
  sorted.sort((a, b) => {
    let result;
    if (mode === 'class') {
      result = compareClass(a, b) || compareScore(a, b);
    } else {
      result = compareScore(a, b) || compareClass(a, b);
    }
    return result || compareSymbol(a, b);
  });
  return sorted;
}
