// The Set up page, Today, the Job board, the Tracker and the Memory. It sends what was typed to the desk, and shows what the desk says about it. Every list, default,
// check and rule comes from Python, so there is none in here. It never asks anybody but the desk.

const $ = (what, at = document) => at.querySelector(what), $$ = (what, at = document) => [...at.querySelectorAll(what)];
function make(tag, set = {}, ...inside) {
  const e = Object.assign(document.createElement(tag), set);
  e.append(...inside);
  return e;
}
const form = $('#form'), side = $('#side'), lists = $$('.f:has(.chips)', form);
let key = $('meta[name=desk-key]').content;
const demo = document.body.classList.contains('demo');
const demoPrice = 'Demo cost $0. Any prices or plan usage below are examples.';
function costCopy(text) {
  if (!demo || !text) return text;
  return text.replaceAll('You pay for that', 'Estimated cost in a real search')
    .replaceAll('that counts toward your', 'in a real search that would count toward your')
    .replaceAll('You pay nothing on top', 'In a real search you pay nothing on top');
}
let choices;            // what the form offers
let mark = '';          // which version of the file this page last saw
let kept = '';          // the answers as they were opened or saved, to know what changed since
let words = '';         // what the desk said about the file
let lines = new Map();  // the panel as it is now

// ------------------------------------------------------------ asking the desk
async function ask(what, body = {}) {
  const send = () => fetch(what, { method: 'POST', headers: { 'X-Desk-Key': key }, body: JSON.stringify(body) });
  let reply = await send();
  if (reply.status === 403) {   // the desk was started again since this page opened, and has a new key
    const page = await (await fetch('/')).text();
    const next = new DOMParser().parseFromString(page, 'text/html');
    if (demo !== next.body.classList.contains('demo')) throw new Error('The desk changed between demo and real use. Reload before continuing.');
    key = $('meta[name=desk-key]', next).content;
    reply = await send();
  }
  if (!reply.ok) throw new Error(await reply.text());
  return reply.json();
}
// A TypeError is how a browser says that nobody answered.
const gone = (why, then = 'and what you typed is still here.') => why instanceof TypeError ? `The desk is not running. Start it again, ${then}`
  : why.message;

// The desk asks a job service about one employer a second, so many of them take a while. Until the answer is there, `where` says how far it
// is. A screen reader does not read that by itself, or it would talk all the time.
async function count(where, work) {
  const rest = () => new Promise(done => setTimeout(done, 250));
  let over = false;
  const say = words => calm(() => { if (!over || !words) $(where).textContent = words; });
  work = work.finally(() => { over = true; say(''); });
  for (await Promise.race([work.catch(() => {}), rest()]); !over; await Promise.race([work.catch(() => {}), rest()])) {
    const got = await ask('far').catch(() => ({}));
    say(got.far ?? '');
  }
  return work;
}

// Nothing on the page moves while a mouse button or a finger is down. Otherwise the click that follows would land on
// something else, or on nothing.
let down = false, release = 0, mouse = [0, 0];
const later = [], calm = act => down ? later.push(act) : act();
const calmly = act => new Promise((done, failed) => calm(() => { try { done(act()); } catch (why) { failed(why); } }));   // for what has to wait until it has happened
const up = () => { release ||= setTimeout(() => { down = false; release = 0; for (const act of later.splice(0)) act(); }); };
addEventListener('pointerdown', e => {
  mouse = [e.clientX, e.clientY];
  clearTimeout(release);   // the last click may still be letting go
  release = 0;
  down = true;
}, true);
addEventListener('pointerup', up, true);
addEventListener('pointercancel', up, true);
addEventListener('pointermove', e => { if (down && !e.buttons) up(); }, true);
addEventListener('blur', up);

// ------------------------------------------------------------ the form
function build() {
  for (const [where, options] of Object.entries(choices.lists)) {
    const select = $(`select[name="${where}"]`), checks = $(`[data-checks="${where}"]`);
    if (select) select.replaceChildren(...options.map(([value, said]) => new Option(said, value)));
    else checks.replaceChildren(...options.map(([value, said]) =>
      make('label', {}, make('input', { type: 'checkbox', name: where, value }), said)));
  }
  for (const [where, options] of Object.entries(choices.picks)) {
    $(`[data-f="${where}"]`, form).replaceChildren(...options.map(([value, said, does]) => make('label', {},
      make('input', { type: 'radio', name: where, value }), make('span', {}, said, make('span', { textContent: does })))));
  }
  for (const [part, { rows, columns }] of Object.entries(choices.grids)) {
    const cell = (name, said, [value, column]) => make('td', {}, make('label', {},
      make('input', { type: 'radio', name: `${part}.${name}`, value, ariaLabel: `${said}: ${column}` })));
    const row = ([name, said, hidden]) => {
      const head = make('th', { scope: 'row' }, said);
      if (hidden) head.append(' ', make('span', { className: 'private', textContent: 'stays private' }));
      return make('tr', {}, head, ...columns.map(column => cell(name, said, column)));
    };
    const heads = columns.map(([, said]) => make('th', { scope: 'col', textContent: said }));
    const table = make('table', { className: 'grid' },
      make('thead', {}, make('tr', {}, make('td'), ...heads)), make('tbody', {}, ...rows.map(row)));
    table.setAttribute('aria-labelledby', part);
    $(`[data-grid="${part}"]`).replaceChildren(table);
  }
  for (const hint of $$('[data-hint]', form)) {
    hint.id = `hint-${hint.dataset.hint}`;
    hint.textContent = choices.hints[hint.dataset.hint];
  }
  for (const box of $$('[data-f]', form)) {   // room for a sentence about the answer, right under it
    const where = box.dataset.f, field = box.tagName === 'FIELDSET' ? box : $('input, select, textarea', box);
    box.insertBefore(make('p', { className: 'bad', id: `bad-${where}`, hidden: true }), $('.hint', box));
    field.setAttribute('aria-describedby', `bad-${where} hint-${where}`);
  }
  $('#model').setAttribute('aria-describedby', `${$('#model').getAttribute('aria-describedby')} takes`);
}

// Keep a single form, even in guided mode. Moving between steps never saves or clears a field.
const steps = $$('#steps button'), sections = $$(':scope > .sec', form);
let currentStep = 0, expanded = false;
function stepTo(n, showAll = false, move = true) {
  currentStep = n;
  expanded = showAll;
  sections.forEach((section, i) => { section.hidden = !expanded && Math.floor(i / 2) !== n; });
  steps.forEach((button, i) => {
    if (!expanded && n === i) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  });
  $('#step-count').textContent = expanded ? 'All questions' : 'Step ' + (n + 1) + ' of ' + steps.length;
  $('#all-steps').textContent = expanded ? 'Step by step' : 'Show all';
  $('#step-move').hidden = expanded;
  $('#previous-step').hidden = n === 0;
  $('#next-step').hidden = n === steps.length - 1;
  if (n < steps.length - 1) $('#next-step').textContent = 'Next · ' + steps[n + 1].textContent;
  if (move) {
    (expanded ? $('#all-steps') : steps[n]).focus({ preventScroll: true });
    $('.guide').scrollIntoView({ block: 'start' });
  }
}
steps.forEach((step, i) => { step.onclick = () => stepTo(i); });
$('#all-steps').onclick = () => stepTo(currentStep, !expanded);
$('#previous-step').onclick = () => stepTo(Math.max(0, currentStep - 1));
$('#next-step').onclick = () => stepTo(Math.min(steps.length - 1, currentStep + 1));
stepTo(0, false, false);
function showField(input) {
  if (!input) return;
  const i = sections.findIndex(section => section.contains(input));
  if (i >= 0 && sections[i].hidden) stepTo(Math.floor(i / 2), false, false);
  if (input.closest('details')) input.closest('details').open = true;
  input.focus();
}

// An answer that is not on a list, because it was typed into the file by hand, is added to it and not lost.
function pick(select, value) {
  if (![...select.options].some(o => o.value === value)) select.append(new Option(value, value));
  select.value = value;
}
const as_text = (field, value) => String(value) === field.dataset.none ? '' : String(value);

function fill(me) {
  for (const box of lists) {
    $$('.chip', box).forEach(chip => chip.remove());
    for (const title of me.work[box.dataset.f.split('.')[1]]) chip_in(box, title);
  }
  for (const field of form.elements) {
    if (!field.name) continue;
    const [part, name] = field.name.split('.'), is = name ? me[part][name] : me[part], grid = choices.grids[part];
    if (grid) {   // the last column of a grid means nothing was chosen
      const set = part === 'kinds' ? Object.keys(is ?? me[part]).find(list => me[part][list].includes(name)) : is;
      field.checked = field.value === (set ?? grid.columns.at(-1)[0]);
    } else if (field.type === 'radio') field.checked = field.value === is;
    else if (field.type === 'checkbox') field.checked = 'yes' in field.dataset ? is : is.includes(field.value);
    else if (field.tagName === 'SELECT') pick(field, is);
    else field.value = as_text(field, is);
  }
  $('#follows').replaceChildren(...me.employers.map(address => row(known.get(address))));
  suggest();
  arrange(me);
  fold(me.search.mind);
}

function answers() {   // the ticks of the Job board are not among them, and the desk keeps those
  const all = {
    name: '', work: {}, place: { ways: [], also: [] }, pay: {}, kinds: { goal: [], for_now: [] }, deal_breakers: {}, reader: {}, search: {},
    employers: $$('#follows li').map(one => one.dataset.address),
  };
  for (const box of lists) all.work[box.dataset.f.split('.')[1]] = titles(box);
  for (const field of form.elements) {
    const [part, name] = field.name ? field.name.split('.') : [];
    if (!part || (field.type === 'radio' && !field.checked)) continue;
    if (part === 'kinds') all.kinds[field.value]?.push(name);
    else if (field.type === 'checkbox' && !('yes' in field.dataset)) { if (field.checked) all[part][name].push(field.value); }
    else if (name) all[part][name] = field.type === 'checkbox' ? field.checked : field.value;
    else all[part] = field.value;
  }
  return all;
}

// What to show depends on two answers: some questions are only for one reader, and there is no home country among the others.
function arrange(me, problems = {}) {
  const home = form.elements['place.country'].value;
  for (const [where, readers] of Object.entries(choices.only_for)) {
    $(`[data-f="${where}"]`).hidden = !readers.includes(form.elements['reader.model'].value) && !problems[where];
  }
  $('#takes').textContent = demo ? demoPrice : choices.takes[form.elements['reader.model'].value] ?? '';
  for (const [where, words] of Object.entries(choices.hints_with_an_ai)) $(`[data-hint="${where}"]`, form).textContent = words[form.elements['reader.model'].value] ?? choices.hints[where];
  for (const other of form.elements['place.also']) other.parentElement.hidden = other.value === home;
  for (const field of $$('input[type=text][name]', form)) {   // an empty field shows the answer the desk uses for it
    const [part, name] = field.name.split('.');
    if (me) field.placeholder = as_text(field, name ? me[part][name] : me[part]);
  }
}

// A part that has nothing to do for this answer is folded away, and can be opened.
function fold(mind) {
  for (const [part, words] of Object.entries(choices.folded)) {
    const box = $(`[data-folds="${part}"]`), head = $('summary', box);
    head.textContent = words[mind] ?? '';
    head.hidden = box.open = !words[mind];
  }
}

// ------------------------------------------------------------ job titles, as a row of words to add and remove
const titles = box => $$('.chip', box).map(chip => chip.dataset.title);

function chip_in(box, title) {
  const chip = make('span', { className: 'chip' }, make('span', { textContent: title, dir: 'auto' }),
    make('button', { type: 'button', textContent: '\u00d7', ariaLabel: `Remove ${title}` }));
  chip.dataset.title = title;
  $('.chips', box).insertBefore(chip, $('input', box));
}

function add(box, typed) {
  $('input', box).value = '';
  let new_ones = 0;
  for (const title of typed.split(',').map(one => one.trim().replace(/\s+/g, ' ')).filter(Boolean)) {
    const there = $$('.chip', box).find(chip => chip.dataset.title.toLowerCase() === title.toLowerCase());
    if (there) glow(there);
    else { chip_in(box, title); new_ones++; }
  }
  if (new_ones) { suggest(); changed(); }
}
const add_typed = () => { for (const box of lists) if ($('input', box).value.trim()) add(box, $('input', box).value); };

function suggest() {
  for (const box of lists) {
    const all = choices.titles[form.elements['work.industry'].value]?.[box.dataset.f.split('.')[1]] ?? [];
    const have = titles(box).map(title => title.toLowerCase()), left = all.filter(title => !have.includes(title.toLowerCase()));
    const row = $('.sug', box), had_focus = row.contains(document.activeElement);
    const offer = title => make('button', { type: 'button', className: 'link', textContent: title });
    row.replaceChildren('Common ones:', ...left.map(offer));
    row.hidden = !left.length;
    $('input', box).placeholder = have.length ? 'Add another' : 'Type one and press Enter';
    if (had_focus) (left.length ? $('button', row) : $('input', box)).focus();
  }
}

// ------------------------------------------------------------ the employers a person follows
const known = new Map();   // what the desk knows about each one: its name, and how many open jobs it has
let looking = '', asked = Promise.resolve(), bad_address = '';
const learn = got => {
  for (const one of got.employers ?? []) known.set(one.address, one);
  for (const one of $$('#follows li')) {   // the name and the count may be newer, and the focus stays where it is
    const { name, words: count } = known.get(one.dataset.address);
    $('strong', one).textContent = name;
    $('.count', one).textContent = count;
    $('button', one).ariaLabel = `Remove ${name}`;
  }
};
// A link to somewhere else. Only https, always in a new tab, and that tab gets no hold on this page.
function link(address, said, name = said) {   // `name` is for a screen reader, when the words alone could mean two of them
  let safe = false;
  try { safe = new URL(address).protocol === 'https:'; } catch { /* no address at all */ }
  const words = { textContent: said, dir: 'auto' };
  return safe ? make('a', { href: address, target: '_blank', rel: 'noopener noreferrer', ariaLabel: name === said ? null : name, ...words }) : make('span', words);
}

function row({ address, id, name, words: count }) {
  const one = make('li', {}, make('strong', { textContent: name, dir: 'auto' }),
    make('span', { className: 'count', textContent: count }), link(address, address.replace('https://', '')),
    make('button', { type: 'button', textContent: '\u00d7', ariaLabel: `Remove ${name}` }));
  Object.assign(one.dataset, { address, id });
  return one;
}

function follow() {   // asks the desk who is at the address in the field. The promise is kept when the page shows the answer
  const field = $('#employer'), typed = field.value.trim();
  if (!typed || looking) return asked;
  looking = typed;
  field.readOnly = true;
  calm(() => { if (looking) $('#told').textContent = 'Asking how many open jobs there are.'; });
  return asked = ask('employer', { address: typed }).catch(why => ({ problem: gone(why) })).then(got => calmly(() => {
    looking = '';
    field.readOnly = false;
    bad_address = got.problem ?? '';
    tell_address();
    $('#told').textContent = got.problem ? '' : `${got.name}: ${got.words}.`;
    if (got.problem) return;
    field.value = '';
    learn({ employers: [got] });
    const there = $$('#follows li').find(one => one.dataset.id === got.id);
    if (!there) $('#follows').append(row(got));
    glow(there ?? $('#follows').lastChild);
    changed();
  }));
}
// The starter packs. Which ones there are and what they say comes from the desk. Nobody is added before a press, and it saves nothing.
let offered = '';
function show_packs({ about, offers, none }) {
  const now = JSON.stringify([about, offers, none]), box = $('#offers'), at = box.contains(document.activeElement) && document.activeElement.dataset.pack;
  if (now === offered) return;
  offered = now;
  $('#packs-about').textContent = about;
  $('#packs-none').textContent = none;
  box.replaceChildren(...offers.map(({ which, name, words: who, press: say, left }) => {
    const button = make('button', { type: 'button', className: 'btn quiet', textContent: say, ariaLabel: `${say}: ${name}`, ariaDisabled: left ? null : 'true' });
    button.dataset.pack = which;   // it stays when everybody is on the list, so the rest of a double click lands on nothing else
    return make('li', {}, make('p', {}, make('strong', { textContent: name }), who), ...say ? [button] : []);
  }));
  if (at) ($$('button', box).find(one => one.dataset.pack === at) ?? $('#employer')).focus({ preventScroll: true });
}
$('#offers').onclick = e => {
  const button = e.target.closest('button'), box = button?.parentElement;
  if (!button || button.ariaDisabled || looking) return;
  looking = button.dataset.pack;
  $('#told').textContent = 'Asking these job pages, one a second at each job service.';
  asked = count('#told-far', ask('pack', { pack: looking, have: $$('#follows li').map(one => one.dataset.id) })).catch(why => ({ problem: gone(why) })).then(got => calmly(() => {
    looking = '';
    $(':scope > .bad', box)?.remove();
    $('#told').textContent = got.said ?? '';
    if (got.problem) return complain(box, got.problem);
    button.ariaDisabled = 'true';   // until the desk has counted again
    learn(got);
    const have = $$('#follows li').map(one => one.dataset.id);
    for (const one of got.employers) if (!have.includes(one.id)) glow($('#follows').appendChild(row(one)));
    changed();
  }));
};
function tell_address(problem = bad_address) {
  const bad = $('[id="bad-employers"]'), field = $('#employer');
  bad.textContent = problem;
  bad.hidden = !problem;
  if (problem) field.setAttribute('aria-invalid', 'true'); else field.removeAttribute('aria-invalid');
  if (problem) bad.closest('details').open = true;
}

// ------------------------------------------------------------ what the answers change
let turn = 0, timer, patience, country_changed = false;

function changed(wait = 0, told = true) {
  clearTimeout(timer);
  timer = setTimeout(look, wait, told);
  calm(say_state);
}

// `told` is false while someone is still typing. Then a sentence about that answer waits until they pause.
async function look(told) {
  clearTimeout(timer);
  clearTimeout(patience);
  const mine = ++turn, moved = country_changed, sent = answers();
  let got;
  try {
    got = await ask('look', { answers: sent, moved });
  } catch (why) { return calm(() => out_of_date(gone(why))); }
  calm(() => {
    if (mine !== turn) return;   // something newer is on its way
    if (moved) country_changed = false;
    show(got, told, sent);
  });
}
function forget() {   // a reply that is still on its way is about older answers
  clearTimeout(timer);
  clearTimeout(patience);
  turn++;
}

function show(got, told = true, sent = null) {
  for (const [where, value] of Object.entries(got.put ?? {})) {
    const field = form.elements[where], [part, name] = where.split('.');
    if (field.value === value || sent && field.value !== sent[part][name]) continue;   // not over what somebody has typed since then
    if (field.tagName === 'SELECT') pick(field, value); else field.value = value;
    glow(field);
  }
  learn(got);
  const problems = got.problems ?? {}, many = Object.keys(problems).length;
  const typing = document.activeElement?.closest('[data-f]')?.dataset.f;
  if (!told && problems[typing] && $(`[id="bad-${typing}"]`).hidden) {
    patience = setTimeout(() => calm(() => show(got)), 900);
    return;
  }
  tell(problems);
  arrange(got.answers, problems);
  if (got.packs) show_packs(got.packs);
  if (got.try && !trying.reads) trying.show(got.try);
  if (!many) panel(got);
  else out_of_date(many > 1 ? `${many} answers can't be used yet, so this is from before them.`
    : "One answer can't be used yet, so this is from before it.");
}

function tell(problems) {   // each sentence beside its own field
  for (const box of $$('[data-f]', form)) {
    const said = problems[box.dataset.f] ?? '', bad = $('.bad', box);
    bad.textContent = said;
    bad.hidden = !said;
    if (said && box.closest('details')) box.closest('details').open = true;   // nobody looks for it in a part that is folded away
    for (const field of $$('input, select, textarea', box)) {
      if (said) field.setAttribute('aria-invalid', 'true'); else field.removeAttribute('aria-invalid');
    }
  }
  if (!problems.employers) tell_address();   // the address that is still in its field has a sentence of its own
}

function out_of_date(why) {
  $('#fresh').textContent = why;
  $('#lines').className = 'before';
}

function panel({ lines: now, text }) {
  const was = lines, news = [], first = !was.size;
  $('#fresh').textContent = 'It updates as you type.';
  $('#lines').className = '';
  $('#text').textContent = text;
  if (JSON.stringify(now) === JSON.stringify([...was])) return;
  lines = new Map(now);
  $('#lines').replaceChildren(...now.flatMap(([name, said]) => {
    const old = was.get(name), dd = make('dd'), many = Array.isArray(said);
    const fresh = many ? said.filter(one => !old?.includes(one)) : [said];
    const item = one => make('li', { textContent: one, className: !first && fresh.includes(one) ? 'new' : '' });
    dd.append(many ? make('ul', {}, ...said.map(item)) : said);
    if (!first && JSON.stringify(old) !== JSON.stringify(said)) {
      if (!many || !fresh.length) dd.className = 'new';
      const left = many && old ? old.filter(one => !said.includes(one)).map(one => `no longer "${one}"`) : [];
      news.push(`${name}: ${fresh.length ? fresh.join(' ') : left.join(', ')}`);
    }
    return [make('dt', { textContent: name }), dd];
  }));
  for (const name of was.keys()) if (!lines.has(name)) news.push(`${name}: nothing now.`);
  const marked = $$('.new', $('#lines'));
  setTimeout(() => marked.forEach(e => e.classList.remove('new')), 1500);
  if (marked.length) bring_into_view(marked[0]);
  if (news.length) announce(news);
}

function bring_into_view(line) {   // inside the panel only, the page itself stays where it is
  const at = line.getBoundingClientRect(), box = side.getBoundingClientRect();
  if (at.top < box.top + 12) side.scrollTop += at.top - box.top - 48;
  else if (at.bottom > box.bottom - 12) side.scrollTop += at.bottom - box.bottom + 32;
}

let speaking;
function announce(news) {   // for a screen reader, and for a narrow window where the panel is below the form
  $('#latest').textContent = news[0];
  $('#latest').hidden = false;
  clearTimeout(speaking);
  speaking = setTimeout(() => { $('#news').textContent = news.join(' '); }, 700);
}
const glow = e => { e.classList.add('new'); setTimeout(() => e.classList.remove('new'), 1500); };

// ------------------------------------------------------------ an AI at work
// The box in Set up where one can be tried, and the real postings on Today. The desk goes on reading by itself, also when this page is loaded again. The page only asks how far it is, and
// shows what the desk says. `send` hands a press to the desk, and `ended` is for when it has stopped reading.
function at_work(id, level, send, ended) {
  const part = (tag, name, set = {}) => make(tag, { id: `${id}-${name}`, ...set });
  const box = $(`#${id}`), head = part(level, 'name', { tabIndex: -1 }), about = part('div', 'about'), amiss = part('div', 'amiss', { className: 'amiss', hidden: true });
  const far = part('p', 'far', { hidden: true }), share = part('progress', 'share', { max: 1, hidden: true }), result = part('div', 'result', { hidden: true });
  const button = part('button', 'press', { type: 'button', className: 'btn quiet', hidden: true }), says = part('p', 'says', { className: 'unseen', role: 'status' });
  const it = { box, reads: false, turn: 0 };   // `turn` counts what was asked, so that a late answer is not shown
  let timer, last = {};
  share.setAttribute('aria-labelledby', far.id);
  box.append(head, about, amiss, far, share, make('div', { className: 'acts' }, button), result, says);
  const lines = some => some.filter(Boolean).map(words => make('p', { textContent: words, dir: 'auto' }));
  const put = (where, ...inside) => { where.replaceChildren(...inside); where.hidden = !inside.length; };

  it.show = got => {
    clearTimeout(timer);
    const was = it.reads, had_focus = document.activeElement === button;
    last = got ?? {};
    it.reads = Boolean(last.reads);
    box.hidden = !last.title;
    if (id === 'reading') {
      const drawer = $('#review-jobs');
      drawer.hidden = box.hidden;
      if (!last.title) drawer.open = false;
      const count = last.count || 0;
      const ready = count ? ' · ' + count + (count === 1 ? ' posting' : ' postings') : '';
      $('summary', drawer).textContent = it.reads ? 'Reading postings · View progress or stop' :
        last.lacks ? 'AI review unavailable · See why' :
        'AI review' + ready + (demo ? ' · Demo costs $0' : ' · See details and cost');
      if (it.reads || last.problem || last.orders?.length) drawer.open = true;
    }
    if (!last.title) return;
    const { title, about: words, lacks, problem, press: start, stop, ending, far: how_far, share: done, result: came, orders = [] } = last;
    head.textContent = title;
    put(about, ...lines([demo && demoPrice, ...words.map(costCopy)]));
    put(amiss, ...lines([problem, lacks, ...orders]));
    put(far, ...how_far ? [how_far] : []);
    share.hidden = done === null;
    share.value = done ?? 0;
    button.textContent = stop || start;
    button.dataset.do = stop ? 'stop' : 'start';
    button.ariaDisabled = ending ? 'true' : null;
    button.hidden = !button.textContent;
    if (had_focus && button.hidden) head.focus({ preventScroll: true });
    put(result, ...came ? [make('p', { className: 'hint', textContent: came.by }), make('dl', {}, ...came.rows.map(([name, value, more]) =>
      make('div', {}, make('dt', { textContent: name }), make('dd', {}, make('strong', { textContent: value }), ...more ? [make('span', { className: 'hint', textContent: more })] : []))
    )), ...lines([came.note])] : []);
    if (was !== it.reads) says.textContent = it.reads ? how_far : [how_far, problem, lacks, came?.by, came?.rows[0].join(' ')].filter(Boolean).join(' ');
    if (it.reads) timer = setTimeout(it.ask, 600, 'look');
  };
  it.ask = async what => {
    const mine = ++it.turn;
    clearTimeout(timer);
    let got;
    try { got = await send(what, last); } catch (why) {
      return calm(() => {
        if (mine !== it.turn) return;
        it.reads = false;   // whatever comes next from the desk counts again
        put(amiss, ...lines([gone(why)]));
      });
    }
    calm(() => {
      if (mine !== it.turn) return;
      if (it.reads && !got?.reads && ended) ended(got); else it.show(got);
    });
  };
  button.onclick = e => {
    if (e.detail < 2 && !button.ariaDisabled) it.ask(button.dataset.do);   // the rest of a double click would stop what it has just begun
  };
  return it;
}
const trying = at_work('try', 'h3', what => ask('try', { do: what, reader: answers().reader }));
// The yes on Today is to the number that stands there and to the AI that is named there, so both go along.
const read_on = at_work('reading', 'h2', async (what, { count: many, which }) => (await ask('reading', { do: what, many, which })).reading, got => today('today', got));
addEventListener('focus', () => { if (here === 'setup' && choices && !trying.reads && !trying.box.hidden) trying.ask('look'); });   // somebody may have put a key into .env in the meantime

// ------------------------------------------------------------ opening and saving
const unsaved = () => JSON.stringify(answers()) !== kept
  || [...lists.map(box => $('input', box)), $('#employer')].some(field => field.value.trim());
const say_state = () => say(unsaved() ? 'You have changes that are not saved yet.' : words);
function say(what, choose = false) {
  if ($('#state').textContent !== what) $('#state').textContent = what;
  if (!choose && $('#choose').contains(document.activeElement)) $('.bar [type=submit]').focus();   // where it was is about to go
  $('#choose').hidden = !choose;
  $('.bar').classList.toggle('asking', choose);
}

async function open() {
  try {
    const got = await ask('open');
    calm(() => opened(got));
  } catch (why) { opened({ broken: [gone(why)] }); }
}

function opened(got) {
  const was_broken = $('#broken').contains(document.activeElement);
  $('#broken').hidden = !got.broken;
  $('#cols').hidden = Boolean(got.broken);
  if (got.broken) {
    $('#why').replaceChildren(...got.broken.map(one => make('li', { textContent: one })));
    $('#what-now').textContent = got.file ? `Your answers are in ${got.file}, and the desk left that file as it is. `
      + 'Fix it in any text editor, or move it somewhere else to start again. Then come back here.' : '';
    return;
  }
  if (!choices) { choices = got.choices; build(); }
  forget();
  country_changed = false;
  lines = new Map();
  learn(got);
  fill({ ...got.answers, search: { mind: got.mind } });
  show_packs(got.packs);
  trying.show(got.try);
  if (trying.reads && !expanded) stepTo(steps.length - 1, false, false);
  tell({});
  panel(got);
  $('#latest').hidden = true;
  $('#file').textContent = got.file;
  mark = got.mark;
  words = got.words;
  kept = JSON.stringify(answers());
  say(words);
  if (was_broken) showField($('#name'));
}

let queue = Promise.resolve();
const save = last => { queue = queue.then(() => save_now(last)); };   // one at a time, and no press is lost
async function save_now(last = mark) {
  try {
    add_typed();   // a title that was typed and not entered counts too
    while (looking) await asked;   // an address or a starter pack that is still being asked for
    if ($('#employer').value.trim()) await follow();   // and an address that was typed counts too
    if (bad_address) {
      calm(() => { say('Nothing is saved yet. One answer needs another look.'); showField($('#employer')); });
      return;
    }
    if (country_changed) await look(true);
    const sent = answers(), got = await ask('save', { answers: sent, mark: last });
    mark = got.mark ?? mark;
    calm(() => saved(got, JSON.stringify(sent)));
  } catch (why) { calm(() => say(`Nothing is saved. ${gone(why)}`)); }
}

function saved(got, sent) {
  if (got.problems) {
    forget();
    show(got);
    const all = Object.entries(got.problems), homeless = all.find(([where]) => !$(`[data-f="${where}"]`, form));
    const many = all.length > 1 ? `${all.length} answers need another look.` : 'One answer needs another look.';
    say(`Nothing is saved yet. ${homeless ? homeless[1] : many}`);
    showField($('[aria-invalid=true]', form));
  } else if (got.changed) {   // the focus and the button stay where they are, so pressing twice can't write over it unread
    say(got.words, true);
    $('#over').onclick = () => save(got.changed);
  } else if (got.refused) {
    say(got.refused);
  } else {
    forget();
    words = got.words;
    kept = sent;
    learn(got);
    if (JSON.stringify(answers()) === sent) {   // show the answers the way they are in the file now
      fill(got.answers);
      kept = JSON.stringify(answers());
    }
    show(got);
    say_state();
  }
}

// The Job board writes into the same file. The form takes over what changed there, so its next save writes over nothing. A close name that became a
// title is one here too, and gone again when it is taken back.
function from_the_board({ saved: now, refused, employer = null, mind = '' }, name = '', on = true) {
  if (!choices || refused) return;
  mark = now;
  if (employer) {   // one that the scout has found is on the list in Set up now, or it is gone from there again
    const was = JSON.parse(kept), there = $$('#follows li').find(one => one.dataset.id === employer.id), minds = form.elements['search.mind'];
    was.employers = [...was.employers.filter(address => address !== employer.address), ...on ? [employer.address] : []];
    learn({ employers: [employer] });
    if (on && !there) $('#follows').append(row(employer));
    if (!on) there?.remove();
    if (mind && minds.value === was.search.mind) minds.value = mind;
    if (mind) was.search.mind = mind;
    fold(minds.value);
    kept = JSON.stringify(was);
  }
  if (name) {
    const box = $('[data-f="work.titles"]', form), was = JSON.parse(kept), there = $$('.chip', box).find(chip => chip.dataset.title === name);
    was.work.titles = [...was.work.titles.filter(title => title !== name), ...on ? [name] : []];
    kept = JSON.stringify(was);
    if (on && !there) chip_in(box, name);
    if (!on) there?.remove();
    suggest();
  }
  changed();
}

// ------------------------------------------------------------ what the person does
form.addEventListener('input', e => {
  if (e.target.matches('textarea, input[type=text][name]')) changed(150, false);
  else if (e.target.closest('.chips')) say_state();
  else if (e.target.id === 'employer') {
    bad_address = '';
    tell_address();
    say_state();
  }
});
form.addEventListener('change', e => {
  const field = e.target, box = lists.find(one => one.contains(field));
  if (box) return calm(() => add(box, field.value));
  if (field.id === 'employer') return follow();
  if (field.name === 'place.country') country_changed = true;
  if (field.name === 'work.industry') calm(suggest);
  if (field.name === 'search.mind') calm(() => fold(field.value));
  changed();
});
form.addEventListener('keydown', e => {
  const field = e.target, box = lists.find(one => one.contains(field)), typing = field.matches('input[type=text]');
  const takes_out = ['Backspace', 'Delete'].includes(e.key) && !e.repeat;
  if (e.isComposing) return;
  if (box && typing && (e.key === 'Enter' || e.key === ',')) {
    e.preventDefault();
    add(box, field.value);
  } else if (box && typing && e.key === 'Backspace' && !field.value && !e.repeat) {
    $$('.chip button', box).at(-1)?.focus();   // the first press only goes there, the next one takes it out
  } else if (box && field.closest('.chip') && takes_out) {
    e.preventDefault();
    field.click();
  } else if (e.key === 'Enter' && field.id === 'employer') {
    e.preventDefault();
    follow();
  } else if (e.key === 'Enter' && field.tagName === 'INPUT') {   // only the button saves
    e.preventDefault();
    changed();
  }
});
form.addEventListener('click', e => {
  const box = lists.find(one => one.contains(e.target)), chip = e.target.closest('.chip');
  if (!box) return;
  if (chip && e.target.closest('button')) {
    chip.remove();
    suggest();
    changed();
    $('input', box).focus();
  } else if (e.target.matches('.link')) add(box, e.target.textContent);
  else if (e.target.matches('.chips')) $('input', box).focus();
});
$('#follow').onclick = () => { if ($('#employer').value.trim()) follow(); else $('#employer').focus(); };
$('#follows').onclick = e => {
  const one = e.target.closest('button')?.parentElement, next = one && (one.nextElementSibling ?? one.previousElementSibling);
  if (!one) return;
  one.remove();
  $('#told').textContent = '';
  changed();
  (next ? $('button', next) : $('#employer')).focus();
};
form.addEventListener('submit', e => { e.preventDefault(); save(); });
$('#reload').onclick = $('#again').onclick = open;
$('#latest').onclick = () => side.scrollIntoView({ block: 'start' });
addEventListener('beforeunload', e => { if ((choices && unsaved()) || TODAY.soon || BOARD.soon) e.preventDefault(); });

// ------------------------------------------------------------ the jobs on Today and on the Job board
// These two pages show jobs to decide on, and everything that has to do with that is the same code. `last` is the answer a list was made from, `now`
// the same as one word, to leave the list alone when nothing has changed, `turn` counts what was asked for it, so that a late answer is not shown, and
// `open` has what somebody opened in it.
const TODAY = { name: 'today', list: $('#list'), said: $('#went'), state: $('#read-state'), button: $('#read'), show: got => show_day(got), now: '', turn: 0, open: new Set() };
const BOARD = { name: 'board', list: $('#openings'), said: $('#board-went'), state: $('#board-state'), button: $('#look-now'), show: got => show_board(got), now: '', turn: 0, open: new Set() };
let reading = false;                // whether the employers are being asked
let tracked = '', decisions = [];   // which version of the tracker this page last saw, and the buttons every job gets
let ruled = '', reasons = [];       // the same for the rules, with the answers to "What was wrong with it?"
const lead = $('#lead').textContent;

async function today(what, ended) {   // `ended` is what the desk said when an AI stopped reading. Then the list changes without a press
  const mine = ++TODAY.turn, box = ended ? ++read_on.turn : read_on.turn;
  try {
    const got = await (what === 'read' ? count('#read-far', ask(what)) : ask(what));
    await calmly(() => {
      const show = () => {
        if (what === 'read' || box === read_on.turn) read_on.show(got.reading);
        if (what === 'read' || mine === TODAY.turn) show_day(got, what);
      };
      if (ended) in_its_place(show); else show();
    });
    look_at_the_task(TODAY);
  } catch (why) {
    calm(() => {
      if (ended) read_on.show(ended);
      TODAY.state.textContent = `Nothing new was read. ${gone(why, 'and press the button again.')}`;
    });
  }
}
// The list changes by itself. Whoever is somewhere in it keeps the job at the top of the window where it is, and a click that was on its way to something else counts for nothing.
let moved = 0;
function in_its_place(change) {
  const top = e => e.getBoundingClientRect().top, before = TODAY.now;
  const seen = top(TODAY.list) < 0 ? $$('[data-job]', TODAY.list).filter(one => one.getBoundingClientRect().bottom > 100).map(one => [one.dataset.job, top(one)]) : [];
  change();
  if (TODAY.now !== before) moved = performance.now() + 400;
  const still = seen.map(([name, was]) => [of_job(TODAY.list, name), was]).find(([now]) => now.isConnected);   // the first one may be ruled out by now
  if (still) scrollBy({ top: top(still[0]) - still[1], behavior: 'instant' });
}

$('#read').onclick = async () => {
  if (reading) return;   // the first press is still being answered
  reading = true;
  $('#read').setAttribute('aria-disabled', 'true');
  $('#read-state').textContent = TODAY.last?.asking || 'Reading the job pages, one a second at each job service.';
  await today('read');
  reading = false;
  $('#read').removeAttribute('aria-disabled');
};

const not_saved = () => choices && unsaved() ? ['You have changes in Set up that are not saved yet. This list goes by your saved answers.'] : [];
const line = (className, textContent) => make('p', { className, textContent, dir: 'auto' });
function take_over(got) {   // what the buttons on both pages need
  tracked = got.mark ?? tracked;
  ruled = got.ruled ?? ruled;
  decisions = got.decisions ?? [];
  reasons = got.wrong ?? [];
}
const cant_open = got => [line('empty', 'The desk can\'t open your answers, so there is no list.'), ...got.broken.map(one => line('note', one)), way()];

function show_day(got, what = '') {
  const waiting = not_saved(), now = JSON.stringify([{ ...got, state: '', mark: '', ruled: '', itself: null, reading: null }, waiting]);
  show_itself(TODAY, got.itself);
  if (!reading || what === 'read') $('#read-state').textContent = got.state ?? '';   // while the employers are asked, it says so
  take_over(got);
  if (now === TODAY.now) return;
  [TODAY.now, TODAY.last] = [now, got];
  learn(got);
  if (got.broken) {
    $('#beside').hidden = true;
    TODAY.list.replaceChildren(...cant_open(got));
    return;
  }
  $('#lead').textContent = got.lead || lead;
  remake(TODAY, () => [...[...waiting, ...got.notes].map(one => line('note', one)),
    ...got.empty ? [line('empty', got.empty), way(got.way)] : got.done ? [line('empty', got.done)] : [],
    ...got.lists.map(({ name, jobs }) => make('section', { className: 'sec' }, make('h2', { textContent: name }),
      jobs.length ? make('ol', { className: 'jobs' }, ...jobs.map(one => job(one, TODAY))) : line('hint', 'Nothing here today.'))),
    ...got.over ? [folded(got.over, 'over', 'over', 'jobs', one => job(one, TODAY))] : [],
    ...got.board.length ? [make('p', { className: 'elsewhere' }, ...got.board.map(({ words, to }) => to ? make('a', { href: to, textContent: words }) : words))] : [],
    ...got.nobody && !got.empty ? [line('nobody', got.nobody)] : [],
    ...got.elsewhere ? [line('elsewhere', got.elsewhere)] : [],
    ...got.revisit?.length ? [earlierJobs(got.revisit)] : [],
    ...ruled_out(got.out)]);
  $('#sources').replaceChildren(...[...got.employers, ...got.sites].map(one => make('li', {}, link(one.address ?? one.url, one.name),
    make('span', { className: 'count', textContent: one.words }))));
  $('#questions').replaceChildren(...got.check.map(one => make('li', { textContent: one })));
  $('#yours').hidden = !got.check.length || Boolean(got.empty);
  $('#beside').hidden = !$('#sources').children.length;
}

function earlierJobs(items) {
  const box = make('details', { className: 'previous-jobs' }, make('summary', { textContent: 'Review postings linked to earlier decisions' }),
    line('hint', 'An employer may reuse a title for a new opening. Compare the current posting with your earlier decision. Reviewing it leaves your tracker unchanged.'),
    make('ul', {}, ...items.map(item => make('li', {},
      link(item.url, title_at(item.title, item.employer)), line('hint', [item.place, item.pay, item.state].filter(Boolean).join(' · ')),
      ...item.site ? [its_site(item.site, item.title)] : []))),
    make('a', { href: '#tracker', textContent: 'Review decisions in Tracker' }));
  box.dataset.key = 'earlier';
  return box;
}

// The list is made again. What somebody opened in it stays open, also when it was away in between. The keyboard keeps its place or stays with the same job, and that place stays where it is on
// the screen, also when something above it is longer or shorter now.
function remake({ list, button, open }, parts) {
  const had = document.activeElement, at = list.contains(had) && place_of(had), row = had.closest('[data-job]'), job_at = row?.dataset.job;
  const top = e => e.getBoundingClientRect().top, was = at && top(had), row_was = at && row && top(row);
  for (const box of $$('details', list)) if (box.open) open.add(box.dataset.key); else open.delete(box.dataset.key);
  list.replaceChildren(...parts());
  for (const key of open) {   // from the outside in, because what is folded away is only made when it opens
    const box = $$('details', list).find(one => one.dataset.key === key);
    if (box) unfold(box);
  }
  if (!at) return;
  const now = of_job(list, job_at);
  const same = $$('a, summary, button, textarea, h2', list).find(e => place_of(e) === at) ?? $$('details', list).find(box => box.dataset.holds === at)?.firstChild;   // or it is folded away in there
  const to = same ?? $('.wrong button', now) ?? $('button', now) ?? button;
  to.focus({ preventScroll: true });
  if (same) scrollBy({ top: top(to) - was, behavior: 'instant' });
  else if (now.isConnected) scrollBy({ top: top(now) - row_was, behavior: 'instant' });
  to.scrollIntoView({ block: 'nearest', behavior: 'instant' });
}
const place_of = e => e.dataset.key ?? e.href ?? e.parentElement.dataset.key;
const of_job = (list, key) => $$('[data-job]', list).find(one => one.dataset.job === key) ?? make('p');
const way = to => make('p', { className: 'back' }, make('a', { href: to?.to ?? '#setup', textContent: to?.words ?? 'Go to Set up' }));

// The name of the site a job was found on. One of them wants its name to stand out at every job of its own, and then it comes in a frame.
function its_site({ words, url, framed }, which) {
  const its_page = link(url, words, `${words}: ${which}`);
  if (framed) its_page.className = 'framed';
  return its_page;
}
const sites_of = ({ names = [] }, which) => names.flatMap(one => [' ', its_site(one, which)]);

// Two employers can have the same job open, and somebody who hears only the name of a button has to know which one it is.
const title_at = (title, employer) => employer ? `${title} at ${employer}` : title;
function job({ key: name, title, url, employer, why, lines: said, posted, new: fresh, check, also, found, closes, line: at_once, gone: went, back, ask: may_ask, rule, read }, place) {
  const one = make('li', {}), which = title_at(title, employer), short = place === BOARD;   // the board has many jobs, so each one takes less room there
  one.dataset.job = name;
  if (went) {   // it was here today, and this line says where it is now
    one.className = 'went';
    one.append(make('p', { textContent: went }), ...back ? [decision('back', 'Take it back', which, name)] : []);
    if (rule) one.append(make('div', { className: 'ruled' }, make('p', { textContent: `Your rule: ${rule.words}` }), press('unrule', 'Take the rule back'),
      make('p', { className: 'hint', textContent: rule.state })));
    else if (may_ask && reasons.length) one.append(wrong?.key === name && wrong.place === place ? wrong.box : press('open', WHY, 'link', `${WHY} ${which}`));
    return one;
  }
  const who = make('p', { className: 'who', textContent: employer, dir: 'auto' }), facts = make('p', { className: 'facts', textContent: said.join(' '), dir: 'auto' });
  const from = pieces => pieces.map((piece, n) => {
    if (!piece.url) return piece.words;
    const its_page = its_site(piece, which);
    its_page.dataset.key = `place ${n} ${name}`;   // it can have the same address as the title
    return its_page;
  });
  one.append(make('h3', {}, link(url, title, which)), who);
  if (fresh && short) who.append(' ', make('span', { className: 'fresh', textContent: fresh }));
  else if (fresh) one.append(make('p', { className: 'fresh', textContent: fresh }));
  const reason = why ? [make('p', { textContent: why })] : [];
  one.append(...short ? [facts, ...reason] : [...reason, facts]);
  if (!short) one.append(make('p', { className: 'hint' }, posted, ...found.length ? [' ', ...from(found)] : [], closes && ` ${closes}`));
  const notes = check.map(textContent => make('li', { textContent, dir: 'auto' }));
  if (notes.length) one.append(make('ul', { className: 'check' }, ...notes));
  if (read) one.append(make('div', { className: 'quoted' }, ...read.by ? [make('p', { className: 'hint', textContent: read.by })] : [],
    make('ul', {}, ...read.lines.map(textContent => make('li', { textContent, dir: 'auto' })))));
  if (also.length) {
    const times = `Posted ${also.length} more ${also.length > 1 ? 'times' : 'time'}`;
    const more = make('details', {}, make('summary', { textContent: times }),
      make('ul', {}, ...also.map(other => make('li', {}, link(other.url, other.words), ...sites_of(other, which)))));
    more.dataset.key = `also ${name}`;
    one.append(more);
  }
  const buttons = decisions.map(([choice, words]) => decision(choice, words, which, name, short));
  if (short) one.append(make('div', { className: 'foot' }, make('p', { className: 'hint' }, ...from(at_once)), make('div', { className: 'quick' }, ...buttons)));
  else if (buttons.length) one.append(make('div', { className: 'acts' }, ...buttons));
  return one;
}
function decision(choice, words, which, name, quiet = false) {
  const button = make('button', { type: 'button', className: quiet ? 'link' : choice === decisions[0]?.[0] ? 'btn' : 'btn quiet', textContent: words,
    ariaLabel: `${words}: ${which}` });
  Object.assign(button.dataset, { choice, key: `${choice} ${name}` });
  return button;
}

// One change of the tracker at a time, each on top of the one before it, so that no press is lost.
let turns = Promise.resolve(), hush = 0, pressed = mouse;
function in_turn(one, act) {   // the second click of a double click changes nothing
  if (one.dataset.busy) return;
  one.dataset.busy = 'yes';
  pressed = mouse;
  $(':scope > .bad', one)?.remove();   // what went wrong before
  turns = turns.then(act).catch(why => calm(() => complain(one, `Nothing is saved. ${gone(why, 'and press again.')}`)))
    .finally(() => { delete one.dataset.busy; });
}
function complain(one, words) {   // right where the button is
  $(':scope > .bad', one)?.remove();
  one.append(make('p', { className: 'bad', textContent: words, role: 'alert' }));
}
// What was under the mouse is gone after a press, so the rest of a double click would land on the next job. Only a click that comes
// right away and on the same spot is that. Any other one counts.
const doubled = e => e.detail && performance.now() < hush && Math.hypot(e.clientX - pressed[0], e.clientY - pressed[1]) < 8;
for (const part of ['#list', '#openings', '#scout', '#tracker', '#mem']) {
  $(part).addEventListener('click', e => { if (doubled(e) || (e.detail && part === '#list' && performance.now() < moved)) { e.preventDefault(); e.stopPropagation(); } }, true);
  $(part).addEventListener('keydown', e => { if (e.repeat && e.key === 'Enter') e.preventDefault(); });
}

function say_of({ list, said, state }, name, got) {   // what came of a press on this job
  const now = of_job(list, name);
  if (!got.refused) said.textContent = got.said;
  else if (now.isConnected) complain(now, got.refused);
  else state.textContent = got.refused;
}
const jobs_in = got => [...got.lists ?? [], got.over, got.fits, ...got.close?.names ?? []].filter(Boolean).flatMap(some => some.jobs);
for (const place of [TODAY, BOARD]) {
  place.list.addEventListener('click', e => {
    const button = e.target.closest('[data-choice]'), one = e.target.closest('[data-job]');
    if (!button) return;
    const { job: name } = one.dataset, { choice } = button.dataset;
    in_turn(one, async () => {
      place.turn++;
      const got = await ask('decide', { job: name, choice, mark: tracked, ruled, from: place.name });
      await calmly(() => {
        const it = jobs_in(got.page).find(one => one.key === name);
        if (!got.refused && it?.ask && !it.rule) ask_about(place, question(name, place));
        else if (!got.refused && wrong?.key === name) ask_about(place);
        if (place === TODAY && !read_on.reads) read_on.show(got.page.reading);   // there can be another number to read now
        place.show(got.page);
        hush = performance.now() + 400;
        say_of(place, name, got);
      });
    });
  });
}

// What was wrong with it? The job is gone already, so nobody has to answer. An answer gets one rule, and nothing is a rule before the
// person adds it. Only one job is asked about at a time, on the page where the press was, and its box stays the same when the list is made again.
const WHY = 'What was wrong with it?';
let wrong = null, wait_to_check;
function ask_about(place, next = null) {
  if (wrong && wrong.place !== place) {   // the other page makes its list again when somebody goes there
    wrong.box.remove();
    wrong.place.now = '';
  }
  wrong = next;
}
function press(what, textContent, className = 'btn quiet', ariaLabel = textContent) {
  const button = make('button', { type: 'button', className, textContent, ariaLabel });
  button.dataset.wrong = button.dataset.key = what;
  return button;
}
function question(key, place) {
  const says = make('p', { className: 'hint', id: 'says' }), words = make('textarea', { id: 'rule', dir: 'auto', rows: 2, maxLength: 600 });
  const offer = make('div', { className: 'offer', hidden: true }, make('label', { htmlFor: 'rule', textContent: 'It would remember this. Change the words if you like.' }), words);
  const add = make('div', { className: 'acts', hidden: true }, press('agree', 'Add this rule', 'btn'));
  const box = make('div', { className: 'wrong', role: 'group', ariaLabel: WHY }, make('p', { textContent: WHY }),
    make('div', { className: 'acts' }, ...reasons.map(([id, said]) => press(id, said)), press('skip', 'Just skip this job', 'link')), offer, says, add);
  words.dataset.key = 'rule';
  words.setAttribute('aria-describedby', 'says');
  words.oninput = () => {
    clearTimeout(wait_to_check);
    wait_to_check = setTimeout(async () => {   // what the desk makes of these words now
      const typed = words.value, got = await ask('words', { job: key, words: typed, wrong: it.answer }).catch(why => ({ says: gone(why) }));
      calm(() => { if (words.value === typed && !offer.hidden) says.textContent = got.says; });
    }, 250);
  };
  const show = (got, picked) => {
    clearTimeout(wait_to_check);
    it.answer = picked;   // it goes with the words, because what came out of the pay stays private in any words
    for (const button of $$('[data-wrong]', box)) if (button.dataset.wrong === picked) button.ariaPressed = 'true'; else button.ariaPressed = null;
    offer.hidden = add.hidden = !got.words;
    words.value = got.words;
    says.textContent = got.says;
    place.said.textContent = got.words ? `It would remember this: ${got.words} ${got.says}` : got.says;
  };
  const it = { key, place, box, words, show, answer: '' };
  return it;
}
function redraw(place) {   // the same list, with something opened, closed or left out
  place.now = '';
  place.show(place.last);
}

for (const place of [TODAY, BOARD]) {
  place.list.addEventListener('click', e => {
    const button = e.target.closest('[data-wrong]'), one = e.target.closest('[data-job]');
    if (!button) return;
    const { job: name } = one.dataset, what = button.dataset.wrong;
    if (what === 'open' || what === 'skip') {
      ask_about(place, what === 'open' ? question(name, place) : null);
      return redraw(place);
    }
    const changes = ['agree', 'unrule'].includes(what), asked = wrong;
    in_turn(one, async () => {
      if (changes) place.turn++;
      const got = await ask(changes ? what : 'why', { job: name, choice: what, words: changes ? wrong?.words.value : '', wrong: changes ? wrong?.answer : '', ruled, from: place.name });
      await calmly(() => {
        if (!changes) return asked.show(got, what);
        if (!got.refused) ask_about(place);
        place.show(got.page);
        hush = performance.now() + 400;
        say_of(place, name, got);
      });
    });
  });
}
const brief = ({ title, url, employer, why, names }) => make('li', {}, link(url, title, title_at(title, employer)), ' ',
  make('span', { className: 'count', textContent: `${employer}. ${why}`, dir: 'auto' }), ...sites_of({ names }, title_at(title, employer)));
const ruled_out = (groups, sum = '') => groups.length ? [make('section', { className: 'sec' }, make('h2', { textContent: 'Ruled out, and why' }),
  ...sum ? [line('hint sum', sum)] : [], ...groups.map(group => folded(group, `out ${group.because}`, 'out', 'rows', brief)))] : [];

function folded({ name, jobs, more }, key, className, rows, one, before = []) {   // a long list is only made when somebody opens it
  const box = make('details', { className }, make('summary', { textContent: name }));
  box.dataset.key = key;
  box.fill = () => {
    if (!$('ol', box)) box.append(...before, make('ol', { className: rows }, ...jobs.map(one), ...more ? [make('li', { className: 'count', textContent: more })] : []));
  };
  $('summary', box).onclick = box.fill;   // before it opens, so the next press on Tab finds what is inside
  box.ontoggle = box.fill;                // and when something else opens it, like a search in the page
  return box;
}
function unfold(box) {   // at once, and not only when the browser gets to it
  box.fill?.();
  box.open = true;
}

// ------------------------------------------------------------ the job board
let looking_out = false;   // whether the job sites are being asked, by this page or by somebody else
let only = '';             // the employer whose jobs are shown alone
let all_jobs = false, all_names = false;   // whether somebody asked for the ones that are not there at first
const wanted = new Map();  // the ticks that are on their way to the desk
const NO_LOOK = ['off', 'nobody', 'asking'];

async function board() {   // only to show it. Nobody is asked
  const mine = ++BOARD.turn;
  try {
    const got = await ask('board');
    await calmly(() => { if (mine === BOARD.turn) show_board(got); });
    look_at_the_task(BOARD);
    if (got.moment === 'asking') look_out(until_it_is_done);
  } catch (why) { calm(() => { $('#board-go').hidden = false; BOARD.state.textContent = gone(why, 'and open this part again.'); }); }
}
// Somebody else asks the sites: Today, another window, or this page before it was loaded again. This only waits, and never starts a look.
async function until_it_is_done() {
  while ((await ask('far')).looking) await new Promise(done => setTimeout(done, 250));
  return ask('board');
}
async function look_out(work, before) {   // `before` is what the page showed, for when it comes to nothing
  if (looking_out) return;
  looking_out = true;
  const mine = BOARD.turn;
  let got, trouble = '';
  try { got = await count('#board-far', work()); } catch (why) { trouble = `Nothing new was asked. ${gone(why, 'and press the button again.')}`; }
  await calmly(() => {
    looking_out = false;
    if (got && mine === BOARD.turn) show_board(got);
    else if (!got) {
      show_board(before ?? BOARD.last);
      BOARD.state.textContent = trouble;
    }
  });
  if (got && (mine !== BOARD.turn || got.moment === 'asking')) board();   // a tick or a press came in between
}
BOARD.button.onclick = () => {
  if (looking_out || BOARD.button.ariaDisabled) return;   // there is nobody to ask, or the first press is still being answered
  only = '';
  look_out(() => ask('search'), BOARD.last);
  show_board({ ...BOARD.last, ...BOARD.last.asking });
};

function show_board(got) {
  const { list, button, state } = BOARD, off = Boolean(got.broken) || got.moment === 'off', found = got.moment === 'found', waiting = not_saved();
  show_itself(BOARD, got.itself);
  $('#board-go').hidden = $('#where').hidden = $('#who-part').hidden = off;
  show_scout(got.scout);
  show_places(got.places);
  $('#hiring').hidden = off && !got.scout && !got.places;
  $('#hiring').setAttribute('aria-labelledby', off ? 'places-name' : 'who-name');
  if (state.textContent !== (got.state ?? '')) state.textContent = got.state ?? '';
  if (looking_out || NO_LOOK.includes(got.moment)) button.setAttribute('aria-disabled', 'true'); else button.removeAttribute('aria-disabled');
  take_over(got);
  BOARD.last = got;
  const who = found && got.hiring.who.find(one => one.name === only);
  if (!who) only = '';
  if (!off) beside_the_board(got);
  const says = got.reading || [];
  $('#board-reads').hidden = !says.length;
  $('#board-reads').replaceChildren(...says.map(({ words, to }) => to ? make('a', { href: to, textContent: words }) : words));
  const now = JSON.stringify([{ ...got, state: '', mark: '', ruled: '', itself: null, reading: null, scout: null, places: null }, waiting, only, all_jobs]);
  if (now === BOARD.now) return;
  BOARD.now = now;
  if (got.broken) return list.replaceChildren(...cant_open(got));
  remake(BOARD, () => [...[...waiting, ...got.notes].map(one => line('note', one)), ...found ? openings(got, who) : [
    line('empty', got.empty), ...[got.moment === 'before' ? got.ask : got.nobody].filter(Boolean).map(one => line('nobody', one)), ...off ? [way()] : []]]);
}

function openings({ fits, close, hiring, nobody, empty, elsewhere, out, sum }, who) {   // what a look has found, for everybody or only at one employer
  const mine = jobs => who ? jobs.filter(one => who.jobs.includes(one.key)) : jobs, row = one => job(one, BOARD);
  const head = (name, words) => {
    const one = make('h2', { className: 'counted', tabIndex: -1 }, name, ' ', make('span', { className: 'count', textContent: words }));
    one.dataset.key = `part ${name}`;
    return one;
  };
  const fit = mine(fits.jobs), shown = who || all_jobs ? fit : fit.slice(0, fits.first);
  const groups = close.names.map(group => ({ ...group, jobs: mine(group.jobs) })).filter(group => group.jobs.length);
  const added = who ? [] : close.added;
  return [
    ...who ? [make('p', { className: 'only' }, who.only, ' ', does('all', hiring.all))] : nobody ? [line('nobody', nobody)] : [],
    ...empty ? [line('empty', empty)] : [
      make('section', { className: 'sec' }, head(fits.name, who ? who.fits : fits.words), fit.length ? make('ol', { className: 'found' }, ...shown.map(row)) : line('hint', fits.none),
        ...shown.length < fit.length ? [make('div', { className: 'rest' }, does('rest', fits.rest))] : []),
      ...groups.length || added.length ? [make('section', { className: 'sec' }, head(close.name, who ? who.close : close.words), line('hint', close.hint),
        ...added.map(({ name, words }) => make('div', { className: 'went added' }, make('p', { textContent: words }), does('name', 'Take it back', name, false))),
        ...groups.length ? [make('div', { className: 'names' }, ...groups.map(group => {
          const add = does('name', group.add, group.name), name = `${group.name}, ${who ? who.names[group.name] : group.words}`;
          const box = folded({ name, jobs: group.jobs }, `near ${group.name}`, '', 'found', row, [make('div', { className: 'take' }, line('hint', group.hint), add)]);
          box.dataset.holds = add.dataset.key;
          return box;
        }))] : [])] : []],
    ...elsewhere && !who ? [line('elsewhere', elsewhere)] : [],
    ...who ? [] : ruled_out(out, sum)];
}
function does(what, textContent, name = '', on = true) {   // a button on the board that is about no single job
  const button = make('button', { type: 'button', className: what === 'name' ? 'btn quiet' : 'link', textContent, ariaLabel: on ? null : `${textContent}: ${name}` });
  Object.assign(button.dataset, { does: what, name, on, key: `${what} ${name}` });
  return button;
}
BOARD.list.addEventListener('click', e => {
  const button = e.target.closest('[data-does]');
  if (!button) return;
  const { does: what, name } = button.dataset, on = button.dataset.on === 'true';
  if (what === 'all') return only_at('');
  if (what === 'rest') {   // the first of the new ones comes right where the button was
    const next = $$('.found', BOARD.list)[0].children.length;
    all_jobs = true;
    button.blur();
    redraw(BOARD);
    return $('a, button', $$('.found', BOARD.list)[0].children[next]).focus({ preventScroll: true });
  }
  const one = button.parentElement;
  in_turn(one, async () => {
    BOARD.turn++;
    const got = await ask('name', { name, on, saved: mark });
    await calmly(() => {
      show_board(got.page);
      hush = performance.now() + 400;
      if (!got.refused) BOARD.said.textContent = got.said;
      else if (one.isConnected) complain(one, got.refused);
      else BOARD.state.textContent = got.refused;
      from_the_board(got, name, on);
    });
  });
});

// ------------------------------------------------------------ beside the board: the sites with their ticks, and who is hiring
function again(box, ...inside) {   // made again, and the keyboard stays where it was
  const at = box.contains(document.activeElement) && document.activeElement.dataset.key;
  box.replaceChildren(...inside);
  const same = at && $$('[data-key]', box).find(one => one.dataset.key === at);
  if (same) (same.disabled ? $('summary', same.closest('li')) : same).focus({ preventScroll: true });   // a tick that can't be made again leaves the place to the words below it
}
function beside_the_board({ where, sites, left, hiring }) {
  $('#where-says').textContent = where;
  again($('#sites'), ...sites.map(row_of));
  $('#left').hidden = !left.length;
  $('#left div').replaceChildren(...left.map(one => line('hint', one)));
  $('#credits').hidden = !sites.length;
  $('#credits div').replaceChildren(...sites.map(({ name, url, credit }) => make('p', { className: 'hint' }, link(url, name), `: ${credit}`)));
  $('#who-name').textContent = hiring.name;
  $('#who-says').textContent = hiring.hint;
  const some = all_names || hiring.who.findIndex(one => one.name === only) >= hiring.first ? hiring.who : hiring.who.slice(0, hiring.first);
  again($('#who'), ...some.map(({ name, words }) => {
    const button = make('button', { type: 'button', className: 'link', textContent: name, dir: 'auto', ariaPressed: String(name === only) });
    [button.dataset.who, button.dataset.key] = [name, `who ${name}`];
    return make('li', {}, button, make('span', { className: 'count', textContent: words }));
  }), ...some.length < hiring.who.length ? [make('li', {}, does('names', hiring.rest))] : []);
}

const opened_here = new Set();   // the folds in this list that somebody opened, because every row is made again after a tick
function row_of({ id, name, about, on, can, words, key: how }) {   // `can` is false as long as a site has no key, and `how` says how to get one
  const tick = make('input', { type: 'checkbox', checked: wanted.get(id) ?? on, disabled: !can }), says = make('p', { className: 'hint', id: `about-${id}`, textContent: about });
  const li = make('li', {}, make('label', {}, tick, make('span', { textContent: name }), make('span', { className: 'count', textContent: words })), says);
  tick.dataset.key = li.dataset.site = id;
  tick.setAttribute('aria-describedby', says.id);
  tick.onchange = () => tick_site(id, tick.checked);
  if (how) {
    const head = make('summary', { textContent: how.name, ariaLabel: `${how.name}: ${name}` }), box = make('details', { open: opened_here.has(id) }, head,
      ...how.lines.map(pieces => make('p', { className: 'hint' }, ...pieces.map(({ words: said, url }) => url ? link(url, said, `${said}: ${name}`) : said))));
    head.dataset.key = `key ${id}`;
    box.ontoggle = () => { if (box.open) opened_here.add(id); else opened_here.delete(id); };
    li.append(box);
  }
  return li;
}
// A tick is saved at once. Whoever changes their mind before the desk has answered gets the last thing they said, and no press is lost.
function tick_site(id, now) {
  wanted.set(id, now);
  turns = turns.then(async () => {
    if (!wanted.has(id)) return;   // the press before this one has taken it along
    const on = wanted.get(id);
    BOARD.turn++;
    let got, why = '';
    try { got = await ask('tick', { site: id, on, saved: mark }); } catch (problem) { why = `Nothing is saved. ${gone(problem, 'and tick it again.')}`; }
    await calmly(() => {
      if (wanted.get(id) === on) wanted.delete(id);
      show_board(got?.page ?? BOARD.last);
      why ||= got.refused;
      $('#tick-says').textContent = why ? '' : got.said;
      const one = $(`[data-site="${id}"]`, $('#sites'));
      if (why && one) complain(one, why);   // the tick is back where it was, and the reason stands beside it
      else if (why) $('#tick-says').textContent = why;
      if (got) from_the_board(got);
    });
  }).catch(() => calm(() => { $('#tick-says').textContent = 'Something went wrong on this page, so load it again.'; }));   // and the next press still counts
}

$('#who').onclick = e => {
  const button = e.target.closest('button');
  if (!button) return;
  if (button.dataset.who !== undefined) return only_at(button.dataset.who === only ? '' : button.dataset.who, button);
  const next = $('#who').children.length - 1;
  all_names = true;
  beside_the_board(BOARD.last);
  $('button', $('#who').children[next]).focus({ preventScroll: true });
};
// Only the jobs of one employer, or everybody's again. The list may be far away from the name, so it comes into view. When somebody presses the same name again,
// that name stays where it is on the screen.
function only_at(name, button) {
  const top = button?.getBoundingClientRect().top;
  only = name;
  if (!button) document.activeElement.blur();
  redraw(BOARD);
  if (name) {
    BOARD.said.textContent = $('.only', BOARD.list).firstChild.textContent;
    $('.only button', BOARD.list).focus({ preventScroll: true });
    $('.only', BOARD.list).scrollIntoView({ block: 'nearest', behavior: 'instant' });
  } else if (button) scrollBy({ top: document.activeElement.getBoundingClientRect().top - top, behavior: 'instant' });
  else $('h2', BOARD.list).focus({ preventScroll: true });
}

// ------------------------------------------------------------ the AI that looks for employers, and the places to look yourself
// The desk says every word of it. The first press only opens the box that says who gets what. The one in the box is the yes, and it goes along with the mark of
// exactly what stood there. While the AI searches, the page only asks how far it is, also after it was loaded again.
let yes_or_no = false, scouted = '', scout_soon = 0, last_scout = null;
const one_of = (tag, what, set) => { const e = make(tag, set); e.dataset.key = what; return e; };

function show_scout(got) {
  const box = $('#scout');
  clearTimeout(scout_soon);
  last_scout = got;
  box.hidden = !got;
  if (!got) return;
  if (!got.ask) yes_or_no = false;
  if (got.runs) scout_soon = setTimeout(look_at_the_scout, 700);
  const now = JSON.stringify([{ ...got, far: '', share: got.share === null }, yes_or_no]);
  if (now !== scouted) {
    scouted = now;
    again(box, ...scout_parts(got));
  }
  if (!got.runs) return;
  $('.far', box).textContent = got.far;
  if (got.share !== null) $('progress', box).value = got.share;
}
function scout_parts({ press: words, hint, line: missing, ask: asks, runs, about, far, share, stop, ending, problem, found }) {
  const acts = (...some) => make('div', { className: 'acts' }, ...some.map(([what, textContent, className]) => one_of('button', `scout ${what}`, { type: 'button', className, textContent })));
  if (runs) {
    const says = make('p', { className: 'far', id: 'scout-far', textContent: far }), bar = make('progress', { max: 1 }), buttons = acts(['stop', stop, 'btn quiet']);
    bar.setAttribute('aria-labelledby', 'scout-far');
    if (ending) $('button', buttons).ariaDisabled = 'true';
    return [says, ...share === null ? [] : [bar], buttons, line('hint', about)];
  }
  return [
    ...missing.length ? [make('p', { className: 'hint' }, ...missing.map(({ words: said, to }) => to ? make('a', { href: to, textContent: said }) : said))] : [],
    ...words && yes_or_no ? [make('div', { className: 'asks', tabIndex: -1 }, ...demo ? [line('hint', demoPrice)] : [], ...asks.lines.map(one => line('', costCopy(one))), acts(['yes', asks.yes, 'btn'], ['no', asks.no, 'btn quiet']))]
      : words ? [acts(['open', words, 'btn quiet']), line('hint', hint)] : [],
    ...problem ? [line('stopped', problem)] : [],
    ...found ? scout_found(found) : []];
}
function scout_found({ lines: said, reads, fit, rest, used }) {
  const rows = some => make('ul', { className: 'hired' }, ...some.map(({ address, name, words, reason, press: say, state }) => {
    const li = make('li', {}, make('div', {}, make('p', {}, link(address, name)), line('hint', words), ...reason ? [line('hint', reason)] : [], ...state ? [line('hint', state)] : []));
    li.dataset.found = address;
    if (say) li.append(Object.assign(one_of('button', `follow ${address}`, { type: 'button', className: 'btn quiet', textContent: say, ariaLabel: `${say}: ${name}` })));
    return li;
  }));
  const more = rest && make('details', { open: opened_here.has('scout') }, one_of('summary', 'scout rest', { textContent: rest.name }), rows(rest.rows));
  if (more) more.ontoggle = () => { if (more.open) opened_here.add('scout'); else opened_here.delete('scout'); };
  return [...said.map((one, n) => line(n ? 'hint' : '', one)), ...reads ? [line('hint', reads)] : [], ...fit.length ? [rows(fit)] : [], ...more ? [more] : [], line('hint', used)];
}
async function look_at_the_scout(what = 'look', more = {}) {
  let got;
  clearTimeout(scout_soon);
  try { got = await ask('scout', { do: what, ...more }); } catch (why) {
    return calm(() => {
      const says = $('.far', $('#scout')), words = gone(why, 'and open this part again.');
      if (says) says.textContent = words; else complain($('#scout'), words);   // before the first answer there is no line that says how far it is
      scouted = '';   // and whatever comes next from the desk is shown
    });
  }
  await calmly(() => {
    if (what !== 'look') $('#scout-says').textContent = got.scout?.far ?? '';
    if (got.scout) show_scout(got.scout);
  });
  if (got.scout) return;
  await board();   // it is over, or it never began. The board says which
  calm(() => { $('#scout-says').textContent = [last_scout?.problem, last_scout?.found?.lines[0]].filter(Boolean).join(' '); });
}
$('#scout').onclick = e => {
  const button = e.target.closest('button'), [what, ...more] = button?.dataset.key.split(' ') ?? [];
  if (!button || button.ariaDisabled || e.detail > 1) return;   // the rest of a double click is no yes to anything
  if (what === 'follow') return follow_one(more.join(' '), button.closest('li'));
  if (more[0] === 'yes') { button.ariaDisabled = 'true'; yes_or_no = false; return look_at_the_scout('start', { which: last_scout.ask.which, mark: last_scout.ask.mark }); }
  if (more[0] === 'stop') { button.ariaDisabled = 'true'; return look_at_the_scout('stop'); }
  yes_or_no = more[0] === 'open';
  pressed = mouse;
  hush = performance.now() + 400;
  show_scout(last_scout);
  $(yes_or_no ? '.asks' : '[data-key="scout open"]', $('#scout')).focus({ preventScroll: true });   // on the words first, so that a second Enter says yes to nothing
};
function follow_one(address, li) {   // or not any more, when it was followed here
  const on = !last_scout.found.fit.concat(last_scout.found.rest?.rows ?? []).find(one => one.address === address)?.state;
  in_turn(li, async () => {
    BOARD.turn++;
    const got = await ask('follow', { address, on, saved: mark });
    await calmly(() => {
      show_board(got.page);
      hush = performance.now() + 400;
      const now = $$('#scout li').find(one => one.dataset.found === address);
      if (!got.refused) $('#scout-says').textContent = got.said;
      else if (now) complain(now, got.refused);
      from_the_board(got, '', on);
    });
  });
}
function show_places(got) {
  const box = $('#places');
  box.hidden = !got;
  if (!got) return;
  const { name, hint, rows, none, named } = got, list = some => make('ul', {}, ...some.map(({ name: said, url, words, host, reason }) =>
    make('li', {}, link(url, said, host ? `${said}, ${host}` : said), ...words ? [make('span', { className: 'count', textContent: `, ${words}` })] : [], ...host ? [make('span', { className: 'host', textContent: host })] : [],
      ...reason ? [line('hint', reason)] : [])));
  $('h2', box).textContent = name;
  $('div', box).replaceChildren(...[hint, none].filter(Boolean).map(one => line('hint', one)), ...rows.length ? [list(rows)] : [],
    ...named ? [make('h3', { textContent: named.name }), line('hint', named.hint), list(named.rows)] : []);
}

// ------------------------------------------------------------ looking by itself
// The control is on the Job board, and on Today for somebody who names the employers. Either page says how the last look went. What was picked is saved at
// once, like a tick. `about` is what the page shows now, and `wish` what was picked and is still on its way to the desk.
for (const place of [TODAY, BOARD]) {
  const box = place.itself = $(`[data-itself="${place.name}"]`);
  box.append($('#itself').content.cloneNode(true));
  const [often, day] = $$('select', box), [at, read] = $$('input', box);
  Object.assign(place, { often, day, at, read, about: null, wish: null, soon: 0 });
  read.onchange = () => pick_when(place);
  read.onkeydown = e => { if (e.key === 'Enter') read.blur(); };   // which saves it
  often.onchange = day.onchange = () => pick_when(place);
  at.oninput = () => { clearTimeout(place.soon); place.soon = at.value ? setTimeout(pick_when, 1200, place) : 0; };   // somebody who types is not done yet
  at.onkeydown = e => { if (e.key === 'Enter' && at.value) pick_when(place); };
  at.onblur = () => {
    if (!at.value) at.value = place.about?.control?.at ?? '';
    else if (place.soon) pick_when(place);
  };
  box.addEventListener('click', e => {
    const what = e.target.dataset.key;
    if (what === 'yes') pick_when(place, place.about.ask.sites);
    else if (what === 'no') {
      $('.amiss', box).hidden = true;
      place.about = { ...place.about, ask: null };
      often.focus();
      again_at(place);
    }
    else if (what === 'right') set_right(place, e.target.parentElement);
  });
}
const again_at = place => { $('.done', place.itself).textContent = ''; return place === BOARD ? board() : today('today'); };
function fields({ often, day, at, about }) {   // the desk says which answers need a time, and which one a day too
  const [, , a_time, a_day] = about.control.options.find(([value]) => value === often.value);
  at.hidden = !a_time;
  day.hidden = !a_day;
}

function show_itself(place, got) {
  const { itself: box, often, day, at, wish } = place, one = got?.control, before = place.about;
  place.about = got;
  box.hidden = !got;
  if (!got) return;
  $('.when', box).hidden = !one;
  if (one) {
    if (!often.options.length) {
      $('.when span', box).textContent = one.name;
      often.append(...one.options.map(([value, said]) => new Option(said, value)));
      day.append(...one.days.map(name => new Option(name, name)));
      [day.ariaLabel, at.ariaLabel] = [one.day_name, one.at_name];
    }
    often.disabled = !one.can;
    if (!wish) {
      [often.value, day.value] = [one.often, one.day];
      if (!place.soon) at.value = one.at;   // and not while somebody types
      fields(place);
    }
  }
  const put = (what, words) => { if (what.textContent !== words) what.textContent = words; };
  put($('.hint', box), one?.says ?? '');
  const reads = one?.reads;   // the number of postings an AI may read with nobody there. It has a line of its own, and only for somebody who picked one
  $('.reads', box).hidden = !reads;
  if (reads) {
    put($('.reads span', box), reads.name);
    put($('.reads .hint', box), demo ? 'Demo only. No real task is scheduled and readings cost $0.' : reads.says);
    if (!wish && document.activeElement !== place.read) place.read.value = reads.value;
  }
  $('.how', box).replaceChildren(got.went, ...got.way ? [got.went && ' ', make('a', { href: got.way.to, textContent: got.way.words })] : []);
  const amiss = $('.amiss', box), words = [got.wrong, got.ask?.words].filter(Boolean), had = amiss.contains(document.activeElement);
  if (JSON.stringify([before?.wrong, before?.press, before?.ask]) !== JSON.stringify([got.wrong, got.press, got.ask])) {
    const button = (key, said, className) => { const b = make('button', { type: 'button', className, textContent: said }); b.dataset.key = key; return b; };
    amiss.replaceChildren(...words.map(textContent => make('p', { textContent })), make('div', { className: 'acts' },
      ...got.press ? [button('right', got.press, 'btn')] : [], ...got.ask ? [button('yes', got.ask.yes, 'btn')] : [], ...got.ask?.no ? [button('no', got.ask.no, 'btn quiet')] : []));
    if (had) (one ? often : $('h1', box.parentElement)).focus({ preventScroll: true });
  }
  amiss.hidden = !words.length;
}

function pick_when(place, sites = []) {
  const { often, day, at, about } = place, done = $('.done', place.itself);
  clearTimeout(place.soon);
  place.soon = 0;
  fields(place);
  const { reads } = about.control;   // the number goes along with the AI whose name stands beside it, because it is a yes for that one
  const wish = place.wish = { often: often.value, day: day.value, at: at.value || about.control.at, read: reads ? place.read.value : '', by: reads?.by ?? '' };
  turns = turns.then(async () => {
    if (place.wish !== wish) return;   // a newer one is on its way
    place.turn++;
    let got, why = '';
    try { got = await ask('when', { ...wish, sites, from: place.name, saved: mark }); } catch (problem) { why = `Nothing is saved. ${gone(problem, 'and pick it again.')}`; }
    await calmly(() => {
      if (place.wish === wish) place.wish = null;
      if (got) place.show(got.page); else show_itself(place, place.about);
      why ||= got.refused;
      done.textContent = why ? '' : got.said;
      $(':scope > .bad', place.itself)?.remove();
      if (why) complain(place.itself, why);
      if (got) from_the_board(got);
    });
  }).catch(() => calm(() => { done.textContent = 'Something went wrong on this page, so load it again.'; }));
}

// The computer is asked about its task after the page is there, so that nobody waits for it.
async function look_at_the_task(place) {
  if (!place.about?.check) return;
  const got = await ask('task', { from: place.name }).catch(() => null);
  if (got) calm(() => { if (!place.wish && !place.about?.ask?.no) show_itself(place, got.itself); });
}
function set_right(place, box) {
  in_turn(box, async () => {
    const got = await ask('task', { from: place.name, right: true });
    await calmly(() => {
      show_itself(place, got.itself);
      $('.done', place.itself).textContent = got.said;
      $(':scope > .bad', place.itself)?.remove();
      if (got.refused) complain(place.itself, got.refused);
    });
  });
}

// Somebody comes back to this window. The desk may have looked by itself meanwhile, so the page is asked for again. A question that is open there waits, and so
// does what is typed.
let came_back = 0;
function come_back() {
  const place = [TODAY, BOARD].find(one => one.name === here), now = performance.now();
  if (document.hidden || !place || now - came_back < 300 || reading || looking_out || wrong?.place === place || place.wish || place.soon || place.about?.ask?.no) return;
  came_back = now;
  again_at(place);
}
addEventListener('focus', come_back);
document.addEventListener('visibilitychange', come_back);

// ------------------------------------------------------------ the tracker
let cards = new Map();   // the cards on the page, by what is on them. One that did not change stays, with what was typed on it

async function tracker() {
  try {
    const got = await ask('tracker');
    await calmly(() => show_tracker(got));
  } catch (why) { calm(() => tell_last(gone(why, 'and open this part again.'), false)); }
}
function tell_last(words, back) {
  if ($('#last-words').textContent !== words) $('#last-words').textContent = words;
  $('#undo').hidden = !back;
  $('#last').hidden = !words;
}

function show_tracker(got) {
  const box = $('#tracker');
  const was = cards, had = document.activeElement, at = had.closest('#tracker [data-row]');
  tracked = got.mark ?? tracked;
  cards = new Map();
  if (got.broken) {
    box.replaceChildren(line('empty', 'The desk can\'t use your tracker now.'), ...got.broken.map(one => line('note', one)),
      line('hint', `It is in ${got.file}, and the desk left that file as it is. Fix it or move it away, then open this part again.`));
    tell_last('', false);
    return;
  }
  const show = one => {   // two cards that say the same are still two
    const { row: number, ...rest } = one, words = JSON.stringify([rest, got.moves]);
    let name = words;
    while (cards.has(name)) name += '+';
    const li = was.get(name) ?? card(one, got.moves);
    li.dataset.row = number;
    cards.set(name, li);
    return li;
  };
  const due = got.due.map(({ row: number, day: when, late, what, job: which }) => {
    const button = make('button', { type: 'button', className: 'link', textContent: which });
    button.dataset.to = number;
    return make('li', { className: late ? 'late' : '' }, make('b', { textContent: when }), make('span', {}, `${what}, for `, button));
  });
  box.replaceChildren(...got.notes.map(one => line('note', one)),
    ...got.empty ? [line('empty', got.empty), make('p', { className: 'back' }, make('a', { href: '#today', textContent: 'Go to Today' }))] : [
      make('section', { className: 'sec' }, make('h2', { textContent: 'What needs you' }),
        due.length ? make('ul', { className: 'due' }, ...due) : line('hint', 'Nothing needs you right now.')),
      make('div', { className: 'board' }, ...got.states.map(({ name, jobs }) => make('section', { className: jobs.length ? 'col' : 'col none' },
        make('h2', {}, name, make('span', { className: 'count', textContent: jobs.length || '' })),
        jobs.length ? make('ul', {}, ...jobs.map(show)) : line('hint', 'None'))))],
    ...got.no ? [turned_down(got.no, show, $('.no', box)?.open)] : [],
    line('hint file', `All of this is in ${got.file}. You can open it in a spreadsheet and change it there too.`));
  tell_last(got.undo ? `Last change: ${got.undo}` : '', Boolean(got.undo));
  if (at && had.isConnected) had.focus({ preventScroll: true });   // a card that is put back loses the keyboard otherwise
  else if (at) ($('summary, button', $(`[data-row="${at.dataset.row}"]`, box) ?? make('p')) ?? $('#undo')).focus();
}
function turned_down({ name, jobs }, show, open) {
  return make('details', { className: 'no', open: Boolean(open) }, make('summary', { textContent: name }), make('ul', {}, ...jobs.map(show)));
}

function card(one, moves) {
  const li = make('li', { className: 'card' }, make('strong', { textContent: one.employer, dir: 'auto' }), link(one.link, one.title));
  if (one.site) li.append(make('p', {}, its_site(one.site, one.job)));
  li.append(...one.lines.map(textContent => make('p', { textContent, dir: 'auto' })));
  if (one.proof) li.append(make('p', { className: 'proof', textContent: one.proof, dir: 'auto' }));
  if (one.due) li.append(make('p', { className: 'next', textContent: one.due }));
  if (one.notes.length) li.append(make('ul', { className: 'check' }, ...one.notes.map(textContent => make('li', { textContent, dir: 'auto' }))));
  const off = make('button', { type: 'button', className: 'link', textContent: 'Back to Today', ariaLabel: `Back to Today: ${one.job}` });
  off.onclick = () => act(li, 'off');
  if (moves.some(move => move.state === one.state)) li.append(editor(li, one, moves, one.off ? [off] : []));
  else li.append(off);
  return li;
}

// The form on a card. Nothing is saved before its button is pressed, so going through the list of states with the keys moves nothing.
function editor(li, one, moves, more) {
  const field = (said, input) => make('label', {}, make('span', { textContent: said }), input);
  const state = make('select', {}, ...moves.map(move => new Option(move.state, move.state, false, move.state === one.state)));
  const free = () => make('input', { type: 'text', dir: 'auto', maxLength: 300 });   // as much as the desk keeps
  const words = free(), next = free(), date = make('input', { type: 'date' });
  const asks = field('', words), what = field('What is due', next), when = field('On which day', date), button = make('button', { className: 'btn' });
  const typed = { ...one.answers };
  let before = one.state;
  const put = (input, value) => { if (input.value === (input.usual ?? '')) input.value = value; input.usual = value; };   // not over what was typed
  const follow = () => {
    const to = moves.find(move => move.state === state.value), same = to.state === one.state;
    typed[before] = words.value;
    before = to.state;
    words.value = typed[to.state] ?? '';
    asks.hidden = !to.ask;
    $('span', asks).textContent = to.ask;
    put(next, same ? one.next : to.next);
    put(date, same ? one.date : to.date);
    what.hidden = when.hidden = to.over;
    button.textContent = same ? 'Save' : to.button;
  };
  words.value = typed[before] ?? '';
  follow();
  state.onchange = follow;
  const form = make('form', { autocomplete: 'off' }, field('Where it stands', state), asks, what, when, button, ...more);
  form.onsubmit = e => {
    e.preventDefault();
    act(li, 'change', { state: state.value, words: words.value, next: next.value, due: date.value });
  };
  return make('details', {}, make('summary', { textContent: 'Move or change', ariaLabel: `Move or change ${one.job}` }), form);
}

function act(li, what, more = {}) {
  in_turn(li, async () => {
    const got = await ask(what, { row: Number(li.dataset.row), mark: tracked, ...more });
    await calmly(() => {
      show_tracker(got.page);
      hush = performance.now() + 400;
      if (got.refused && li.isConnected) complain(li, got.refused);
      else if (got.refused) tell_last(got.refused, false);
      else if (what === 'change') {
        const now = $(`#tracker [data-row="${li.dataset.row}"]`);
        glow(now);
        now.scrollIntoView({ block: 'nearest' });
        if (got.said !== got.page.undo) tell_last(got.said, false);
      }
    });
  });
}
$('#undo').onclick = () => in_turn($('#last'), async () => {
  const got = await ask('undo', { mark: tracked });
  await calmly(() => {
    show_tracker(got.page);
    if (got.refused || !got.page.undo) tell_last(got.refused || got.said, false);
    if ($('#undo').hidden) $('[data-view=tracker] h1').focus({ preventScroll: true });
  });
});
$('#tracker').addEventListener('click', e => {
  const to = e.target.closest('[data-to]')?.dataset.to, box = to && $(`#tracker [data-row="${to}"] details`);
  if (!box) return;
  box.open = true;
  $('select', box).focus();
  box.closest('.card').scrollIntoView({ block: 'center' });
});

// ------------------------------------------------------------ the memory
let remembered, page = 'about', on_page = '', asking = 0, wait_to_ask;   // what the desk remembers, and which page of it is open
const drafts = new Map();   // what was typed about an employer and not added yet

async function memory() {
  try {
    const got = await ask('memory');
    await calmly(() => show_memory(got));
  } catch (why) { calm(() => tell_kept(gone(why, 'and open this part again.'), false)); }
}
function tell_kept(words, back) {
  if ($('#kept-words').textContent !== words) $('#kept-words').textContent = words;
  $('#restore').hidden = !back;
  $('#kept').hidden = !words;
}

function show_memory(got) {
  if (got.broken) {
    [remembered, on_page] = [null, ''];
    $('#pages').replaceChildren();
    $('#page').replaceChildren(line('empty', 'The desk can\'t open your answers, so there is no memory to show.'), ...got.broken.map(one => line('note', one)), way());
    return tell_kept('', false);
  }
  remembered = got;
  ruled = got.mark;
  if (!$('#pages').children.length) {
    $('#pages').append(...got.pages.map(([id, name]) => {
      const button = make('button', { type: 'button' }, name, make('span', { className: 'count' }));
      button.dataset.page = id;
      return button;
    }));
  }
  for (const [id, , count] of got.pages) $(`[data-page="${id}"] .count`).textContent = count;
  show_page();
  tell_kept(got.undo ? `Last change: ${got.undo}` : '', Boolean(got.undo));
  if ($('#asked').value) look_up();
}

function show_page() {
  const box = $('#page'), got = remembered[page], now = JSON.stringify([page, got]);
  for (const button of $$('#pages button')) if (button.dataset.page === page) button.ariaCurrent = 'true'; else button.ariaCurrent = null;
  if (now === on_page) return;
  const had = document.activeElement, at = box.contains(had) && had.dataset.key, among = $$('[data-key]', box).indexOf(had);
  const open = $$('details[open]', box).map(one => one.dataset.key);
  const hits = some => some.map(one => line('hit', one));
  const part = (name, rules, empty = '') => [make('h3', { textContent: name }), rules.length ? make('ul', { className: 'rules' }, ...rules.map(rule)) : line('hint', empty)];
  const inside = {
    about: () => [...hits(got.lines), ...got.yours.length ? [make('h3', { textContent: 'What you wrote there yourself' }), ...hits(got.yours)] : []],
    rules: () => [...got.distance ? [line('limit', got.distance)] : [],
      make('ul', { className: 'rules' }, ...got.follows.map(rule)), ...got.kept.length ? part('Kept, and not followed now', got.kept) : []],
    employers: () => got.list.map(employer),
    log: () => hits(got.lines),
  };
  on_page = now;
  box.replaceChildren(make('h2', { textContent: got.title, dir: 'auto' }), line('hint', got.hint), ...got.notes.map(one => line('note', one)), ...inside[page](),
    ...got.empty ? [line('hint none-yet', got.empty)] : [], line('hint file', `This is in ${got.file}. You can change it there too.`));
  for (const one of $$('details', box)) one.open = open.includes(one.dataset.key);
  const all = $$('[data-key]', box).filter(one => !one.disabled && one.checkVisibility());
  if (at) (all.find(one => one.dataset.key === at) ?? all[Math.min(among, all.length - 1)] ?? $(`[data-page="${page}"]`)).focus({ preventScroll: true });
}

function rule({ n, words, on, state, came, fixed }) {
  const tick = make('input', { type: 'checkbox', checked: on, disabled: fixed });
  const li = make('li', { className: on ? 'rule' : 'rule off' }, make('label', {}, tick, make('span', { textContent: words, dir: 'auto' })), make('p', { className: 'hint', textContent: state }));
  if (came) li.append(make('p', { className: 'hint', textContent: came }));
  if (fixed) return li;
  const away = make('button', { type: 'button', className: 'link', textContent: 'Take this rule away', ariaLabel: `Take this rule away: ${words}` });
  tick.dataset.key = `tick ${words}`;
  away.dataset.key = `away ${words}`;
  tick.onchange = () => keep(li, 'switch', { rule: n, on: tick.checked }, () => { tick.checked = on; });
  away.onclick = () => keep(li, 'drop', { rule: n });
  li.append(away);
  return li;
}

function employer({ page: file, name, lines: said }) {
  const field = make('input', { type: 'text', dir: 'auto', maxLength: 600, autocomplete: 'off', ariaLabel: `A line of your own about ${name}`, value: drafts.get(file) ?? '' });
  const form = make('form', { className: 'with-button' }, field, make('button', { className: 'btn quiet', textContent: 'Add' }));
  const more = make('details', {}, make('summary', { textContent: 'Add a line', ariaLabel: `Add a line about ${name}` }), form);
  const box = make('section', { className: 'emp' }, make('h3', { textContent: name, dir: 'auto' }),
    make('ul', {}, ...said.map(textContent => make('li', { textContent, dir: 'auto' }))), more);
  [field.dataset.key, more.dataset.key] = [file, `more ${file}`];
  $('summary', more).dataset.key = `open ${file}`;
  form.onsubmit = e => {
    e.preventDefault();
    keep(box, 'note', { page: file, words: field.value }, undefined, () => drafts.set(file, ''));
  };
  field.oninput = () => drafts.set(file, field.value);
  return box;
}

// One change of the memory, in the same queue as the ones of the tracker.
function keep(one, what, body, failed = () => {}, worked = () => {}) {
  in_turn(one, async () => {
    let got;
    try { got = await ask(what, { ...body, ruled }); } catch (why) { failed(); throw why; }
    await calmly(() => {
      if (got.refused) failed(); else worked();
      show_memory(got.page);
      hush = performance.now() + 400;
      if (got.refused && one.isConnected) complain(one, got.refused);
      else if (got.refused || (got.said && !got.page.undo)) tell_kept(got.refused || got.said, false);
      if (what === 'restore' && $('#restore').hidden) $('[data-view=memory] h1').focus({ preventScroll: true });
    });
  });
}
$('#restore').onclick = () => keep($('#kept'), 'restore', {});
$('#pages').onclick = e => {
  const to = e.target.closest('button')?.dataset.page;
  if (!to) return;
  page = to;
  show_page();
  memory();   // somebody may have changed the file in the meantime
};

// Ask your notes. While there is an answer, it takes the place of the pages.
async function look_up() {
  const mine = ++asking, got = await ask('find', { words: $('#asked').value }).catch(why => ({ said: gone(why), hits: [] }));
  calm(() => {
    if (mine !== asking) return;   // somebody typed on
    $('#found').textContent = got.said;
    $('#mem').hidden = Boolean(got.said);
    $('#hits').hidden = !got.hits.length;
    $('#hits').replaceChildren(...got.hits.map(({ where, pieces }) => make('li', { className: 'hit' },
      make('span', { dir: 'auto' }, ...pieces.map((piece, n) => n % 2 ? make('mark', { textContent: piece }) : piece)), ' ', make('span', { className: 'hint', textContent: where }))));
  });
}
$('#asked').oninput = () => {
  clearTimeout(wait_to_ask);
  wait_to_ask = setTimeout(look_up, 150);
};

// ------------------------------------------------------------ the parts of the desk
const places = {};
let here = 'setup';
function go() {
  const views = $$('[data-view]'), to = views.find(view => `#${view.dataset.view}` === location.hash) ?? views[0];
  const moved = to.dataset.view !== here;
  places[here] = scrollY;
  hush = 0;
  here = to.dataset.view;
  for (const view of views) view.hidden = view !== to;
  for (const link of $$('.top a')) {
    if (link.hash === `#${here}`) { link.setAttribute('aria-current', 'page'); document.title = `${link.textContent}, Job desk`; }
    else link.removeAttribute('aria-current');
  }
  if (here === 'today' && !reading) today('today');
  if (here === 'board' && !looking_out) board();
  if (here === 'tracker') tracker();
  if (here === 'memory') memory();
  if (!moved) return;
  $('h1', to).focus({ preventScroll: true });
  scrollTo(0, places[here] ?? 0);
}
addEventListener('hashchange', go);
go();
open();
