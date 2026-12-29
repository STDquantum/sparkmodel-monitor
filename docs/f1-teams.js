const F1Teams = (() => {
  const other = '其他';
  const rules = [
    ['Alpine', /alpine/i],
    ['Aston Martin', /aston martin/i],
    ['Audi', /\baudi\b/i],
    ['Cadillac', /cadillac/i],
    ['Ferrari', /\bferrari\b/i],
    ['Haas', /\bhaas\b/i],
    ['McLaren', /mclaren|迈凯伦|麦克拉伦/i],
    ['Mercedes', /mercedes|梅赛德斯|奔驰/i],
    ['Racing Bulls', /racing bulls|alphatauri|\bvcarb\b|visa cash app rb/i],
    ['Red Bull', /red bull/i],
    ['Sauber', /sauber/i],
    ['Williams', /williams/i],
  ];
  const common = ['Alpine', 'Aston Martin', 'Ferrari', 'Haas', 'McLaren', 'Mercedes', 'Racing Bulls', 'Red Bull', 'Williams'];
  const bySeason = new Map([
    ['2025', new Set([...common, 'Sauber'])],
    ['2026', new Set([...common, 'Audi', 'Cadillac'])],
  ]);
  const allSeasons = new Set([...bySeason.values()].flatMap(teams => [...teams]));

  function teamOf(name, year) {
    const team = rules.find(([, rule]) => rule.test(name || ''))?.[0];
    const teams = year ? bySeason.get(year) : allSeasons;
    return teams?.has(team) ? team : other;
  }

  function rebuildFilter(select, year, selected = select.value) {
    const teams = year ? (bySeason.get(year) || []) : allSeasons;
    const names = [...teams].sort((a, b) => a.localeCompare(b, 'zh-CN'));
    select.length = 1;
    for (const name of names) select.add(new Option(name, name));
    select.value = names.includes(selected) ? selected : '';
  }

  return { teamOf, rebuildFilter };
})();

// Shared by the catalogue and the Git history viewer.
const F1Calendar = (() => {
const gpSchedules={
  '2025':[['Preseason','2025-02-28'],['Australian GP','2025-03-16'],['Chinese GP','2025-03-23'],['Japanese GP','2025-04-06'],['Bahrain GP','2025-04-13'],['Saudi Arabian GP','2025-04-20'],['Miami GP','2025-05-04'],['Emilia-Romagna GP','2025-05-18'],['Monaco GP','2025-05-25'],['Spanish GP','2025-06-01'],['Canadian GP','2025-06-15'],['Austrian GP','2025-06-29'],['British GP','2025-07-06'],['Belgian GP','2025-07-27'],['Hungarian GP','2025-08-03'],['Dutch GP','2025-08-31'],['Italian GP','2025-09-07'],['Azerbaijan GP','2025-09-21'],['Singapore GP','2025-10-05'],['United States GP','2025-10-19'],['Mexico City GP','2025-10-26'],['São Paulo GP','2025-11-09'],['Las Vegas GP','2025-11-22'],['Qatar GP','2025-11-30'],['Abu Dhabi GP','2025-12-07']],
  '2026':[['Preseason','2026-02-20'],['Australian GP','2026-03-08'],['Chinese GP','2026-03-15'],['Japanese GP','2026-03-29'],['Miami GP','2026-05-03'],['Canadian GP','2026-05-24'],['Monaco GP','2026-06-07'],['Catalunya GP','2026-06-14'],['Austrian GP','2026-06-28'],['British GP','2026-07-05'],['Belgian GP','2026-07-19'],['Hungarian GP','2026-07-26'],['Dutch GP','2026-08-23'],['Italian GP','2026-09-06'],['Spanish GP','2026-09-13'],['Azerbaijan GP','2026-09-26'],['Bahrain GP','2026-10-04'],['Singapore GP','2026-10-11'],['United States GP','2026-10-25'],['Mexico City GP','2026-11-01'],['São Paulo GP','2026-11-08'],['Las Vegas GP','2026-11-21'],['Qatar GP','2026-11-29'],['Abu Dhabi GP','2026-12-06']]
};
const gpAliases=[
  ['Preseason',/\bpre[- ]?season\b|\btesting\b|\bshakedown\b/i],['United States GP',/\bAUSTIN\s+GP\b/i],['Australian GP',/\b(?:Australia|Australian|AU|AUS)\s+GP\b/i],['Chinese GP',/\b(?:China|Chinese|CN)(?:\s+GP)?\s+(?:Sprint\s+Race|Sprint)\b|\b(?:China|Chinese|CN)\s+GP\b|中国\s*(?:大奖赛|大赛|站)/i],['Japanese GP',/\b(?:Japan|Japanese)\s+GP\b/i],['Bahrain GP',/\bBahrain\s+GP\b/i],['Saudi Arabian GP',/\bSaudi(?: Arabian)?\s+GP\b/i],['Miami GP',/\bMiami\s+GP\b|迈阿密\s*(?:大奖赛|站)/i],['Emilia-Romagna GP',/\bEmilia[- ]Romagna\s+GP\b|(?:艾米利亚|艾米莉亚)\s*[-－–—·]?\s*罗马涅\s*(?:大奖赛|站)/i],['Monaco GP',/\bMonaco\s+GP\b|摩纳哥\s*(?:大奖赛|站)/i],['Spanish GP',/\b(?:Spain|Spanish|Madrid)\s+GP\b/i],['Canadian GP',/\b(?:Canada|Canadian|CAN)\s+GP\b|加拿大\s*(?:大奖赛|站)/i],['Austrian GP',/\b(?:Austria|Austrian)\s+GP\b/i],['British GP',/\b(?:Great Britain|British)\s+GP\b|\bSilverstone(?:\s+GP)?\b|(?:英国|银石)\s*(?:大奖赛|站)/i],['Belgian GP',/\b(?:Belgium|Belgian|Spa)\s+GP\b/i],['Hungarian GP',/\b(?:Hungary|Hungarian)\s+GP\b/i],['Dutch GP',/\b(?:Netherlands|Dutch)\s+GP\b|\bZandvoort(?:\s+GP)?\b/i],['Italian GP',/\b(?:Italy|Italian|Monza)\s+GP\b|(?:意大利|蒙扎)\s*(?:大奖赛|站)/i],['Azerbaijan GP',/\bAzerbaijan\s+GP\b/i],['Singapore GP',/\bSingapore(?:\s+GP)?\s+202[0-9]\b|\bSingapore\s+GP\b|新加坡\s*(?:大奖赛|站)/i],['United States GP',/\b(?:United States|USA|US)\s+GP\b/i],['Mexico City GP',/\b(?:Mexico City|Mexico|Mexican)\s+GP\b/i],['São Paulo GP',/\b(?:São Paulo|Sao Paulo|Brazil|Brazilian)\s+GP\b/i],['Las Vegas GP',/\bLas Vegas\s+GP\b|拉斯维加斯\s*(?:大奖赛|站)/i],['Qatar GP',/\bQatar\s+GP\b/i],['Abu Dhabi GP',/\bAbu Dhabi\s+GP\b/i],['Catalunya GP',/\b(?:(?:Barcelona-)?Catalunya|Barcelona)\s+GP\b/i]
];
function gpOf(p,year){const name=(p.name||'').replace(/\bgrand\s+prix\b/gi,'GP').replace(/\bgran\s+premio\s+italia\b/gi,'Italian GP');if(year==='2026'&&(p.brand?.toLowerCase()==='minichamps'||/Racing Bulls/i.test(name))&&/\b(?:Spain|Spanish)\s+GP\b/i.test(name))return 'Catalunya GP';return gpAliases.find(([,rule])=>rule.test(name))?.[0]||'OTHERS'}
  return {gpSchedules,gpOf};
})();

const F1Sort = (() => {
  const collator = new Intl.Collator('zh-CN', {numeric:true, sensitivity:'base'});
  const orders = {
    updated: ['updated','gp','scale','team'],
    published: ['published','gp','scale','team'],
    shipped: ['shipped','published','gp','scale'],
    gp: ['gp','scale','team','brand'],
    team: ['team','gp','scale','brand'],
    brand: ['brand','gp','scale','team'],
    scale: ['scale','gp','team','brand'],
    availability: ['availability','gp','scale'],
    sample: ['sample','gp','scale'],
    similar: ['gp','team','driver','scale','brand'],
    name: ['name'], type: ['type'], model: [], 'product-number': []
  };
  const surnames = /\b(?:albon|alonso|antonelli|bearman|bortoleto|bottas|colapinto|doohan|gasly|hadjar|hamilton|hulkenberg|lawson|leclerc|lindblad|norris|ocon|perez|piastri|russell|sainz|stroll|tsunoda|verstappen|zhou)\b/g;
  function driverOf(product) {
    const normalize = value => String(value || '').toLowerCase()
      .normalize('NFD').replace(/\p{M}/gu,'').replace(/huelkenberg/g,'hulkenberg').replace(/\brussel\b/g,'russell').replace(/tsonoda/g,'tsunoda').replace(/vestappen/g,'verstappen');
    const text = normalize(product.name);
    const names = [...new Set(text.match(surnames) || normalize(product.properties?.Driver).match(surnames))].sort();
    return names.join('/') || text.match(/(?:\bno\.?|\bn|#)\s*(\d{1,2})\b/)?.[1] || '';
  }
  function compare(x,y,direction) {
    const missing = v => v == null || v === '' || Number.isNaN(v);
    if (missing(x) || missing(y)) return Number(missing(x))-Number(missing(y));
    return direction * (typeof x === 'number' ? x-y : collator.compare(x,y));
  }
  function sort(items,by,desc,read) {
    const fields = [...(orders[by] || []),'number'];
    const rows = items.map(item => {
      const values = read(item);
      if (by === 'similar') values.driver = driverOf(item);
      const denominator = Number(String(values.scale).split(/[/:]/)[1]);
      values.scale = denominator > 0 ? denominator : null;
      if (values.team === '其他') values.team = '';
      if (values.brand === '其他') values.brand = '';
      return {item,values};
    });
    rows.sort(({values:a},{values:b}) => {
      for (const [i,key] of fields.entries()) {
        const direction = i === 0 ? (desc ? -1 : 1)
          : ['gp','scale','published'].includes(key) ? -1 : 1;
        const result = key === 'gp'
          ? compare(a.year,b.year,direction) || compare(a.round,b.round,direction)
          : compare(a[key],b[key],direction);
        if (result) return result;
      }
      return 0;
    });
    return rows.map(row => row.item);
  }
  function defaultOrder(by) {
    return ['published','shipped','updated'].includes(by) ? 'desc' : 'asc';
  }
  function setOrder(button,order) {
    button.dataset.order = order;
    button.textContent = order === 'asc' ? '↑' : '↓';
    button.title = order === 'asc' ? '升序' : '降序';
  }
  return {sort,defaultOrder,setOrder};
})();
