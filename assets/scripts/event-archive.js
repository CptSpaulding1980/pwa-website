// Filter und Sortierung für /events/. Der Zustand steht in der Adresse, damit man eine Auswahl verlinken kann.
(() => {
  const form = document.querySelector('.archive-filter');
  const list = document.querySelector('.event-archive');
  const count = document.querySelector('.archive-count');
  const empty = document.querySelector('.archive-empty');
  const rows = [...list.children]; // Reihenfolge des Servers: neueste zuerst
  const fold = text => text.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
  const value = (row, key) => row.dataset[key] === '' ? null : Number(row.dataset[key]);
  // Shows ohne Wertung stehen bei beiden Bewertungs-Sortierungen am Ende
  const byRating = sign => (a, b) => {
    const x = value(a, 'rating'), y = value(b, 'rating');
    if (x === null || y === null) return (x === null) - (y === null);
    return sign * (x - y) || value(b, 'matches') - value(a, 'matches');
  };
  const orders = {best: byRating(-1), worst: byRating(1), long: (a, b) => value(b, 'matches') - value(a, 'matches')};
  const defaults = {sort: 'new'};
  let order = 'new';

  function apply() {
    const data = new FormData(form);
    const leagues = data.getAll('liga');
    const words = fold(data.get('q')).split(/[\s,]+/).filter(Boolean);
    const [year, series, rating, size, sort] = ['jahr', 'reihe', 'wertung', 'matches', 'sort'].map(k => data.get(k));
    let shown = 0;
    for (const row of rows) {
      const d = row.dataset, points = value(row, 'rating');
      const match = (!leagues.length || leagues.includes(d.liga))
        && d.date.startsWith(year)
        && (!series || d.reihe === series)
        && (!rating || (points !== null && (rating < 0 ? points < -rating : points >= rating)))
        && (!size || value(row, 'matches') >= size)
        && (!data.get('titel') || d.titel === '1')
        && words.every(word => d.text.includes(word));
      row.hidden = !match;
      shown += match;
    }
    if (sort !== order) {
      order = sort;
      const sorted = sort === 'old' ? [...rows].reverse() : orders[sort] ? [...rows].sort(orders[sort]) : rows;
      list.append(...sorted);
    }
    list.classList.toggle('is-ranked', sort === 'best' || sort === 'worst');
    count.textContent = shown === rows.length ? `${shown} Shows` : `${shown} von ${rows.length} Shows`;
    empty.hidden = shown > 0;

    const query = new URLSearchParams();
    if (leagues.length) query.set('liga', leagues.join(','));
    for (const [key, v] of data) if (key !== 'liga' && v && v !== defaults[key]) query.set(key, v);
    const search = query.toString().replaceAll('%2C', ',');
    history.replaceState(null, '', location.pathname + (search ? '?' + search : ''));
  }

  const query = new URLSearchParams(location.search);
  const leagues = (query.get('liga') || '').split(',');
  for (const field of form.elements) {
    if (field.name === 'liga') field.checked = leagues.includes(field.value);
    else if (field.type === 'checkbox') field.checked = query.has(field.name);
    else if (field.type === 'search') field.value = query.get(field.name) || '';
    else if (field.tagName === 'SELECT' && [...field.options].some(o => o.value === query.get(field.name))) field.value = query.get(field.name);
  }
  form.addEventListener('input', apply);
  form.addEventListener('submit', event => event.preventDefault());
  form.addEventListener('reset', () => setTimeout(apply));
  form.hidden = false;
  apply();
})();
