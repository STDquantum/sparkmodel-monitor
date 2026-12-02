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
