// The Set up page, Today, the Tracker and the Memory. It sends what was typed to the desk, and shows what the desk says about it. Every list, default,
// check and rule comes from Python, so there is none in here. It never asks anybody but the desk.

const $ = (what, at = document) => at.querySelector(what), $$ = (what, at = document) => [...at.querySelectorAll(what)];
function make(tag, set = {}, ...inside) {
  const e = Object.assign(document.createElement(tag), set);
  e.append(...inside);
  return e;
}
const form = $('#form'), side = $('#side'), lists = $$('.f:has(.chips)', form);
let key = $('meta[name=desk-key]').content;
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
    key = $('meta[name=desk-key]', new DOMParser().parseFromString(page, 'text/html')).content;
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
const calmly = act => new Promise(done => calm(() => done(act())));   // for what has to wait until it has happened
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
    } else if (field.type === 'checkbox') field.checked = 'yes' in field.dataset ? is : is.includes(field.value);
    else if (field.tagName === 'SELECT') pick(field, is);
    else field.value = as_text(field, is);
  }
  $('#follows').replaceChildren(...me.employers.map(address => row(known.get(address))));
  suggest();
  arrange(me);
}

function answers() {
  const all = {
    name: '', work: {}, place: { ways: [], also: [] }, pay: {}, kinds: { goal: [], for_now: [] }, deal_breakers: {}, reader: {},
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
  for (const other of form.elements['place.also']) other.parentElement.hidden = other.value === home;
  for (const field of $$('input[type=text][name]', form)) {   // an empty field shows the answer the desk uses for it
    const [part, name] = field.name.split('.');
    if (me) field.placeholder = as_text(field, name ? me[part][name] : me[part]);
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
  const mine = ++turn, moved = country_changed;
  let got;
  try {
    got = await ask('look', { answers: answers(), moved });
  } catch (why) { return calm(() => out_of_date(gone(why))); }
  calm(() => {
    if (mine !== turn) return;   // something newer is on its way
    if (moved) country_changed = false;
    show(got, told);
  });
}
function forget() {   // a reply that is still on its way is about older answers
  clearTimeout(timer);
  clearTimeout(patience);
  turn++;
}

function show(got, told = true) {
  for (const [where, value] of Object.entries(got.put ?? {})) {
    const field = form.elements[where];
    if (field.value === value) continue;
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
  if (!many) panel(got);
  else out_of_date(many > 1 ? `${many} answers can't be used yet, so this is from before them.`
    : "One answer can't be used yet, so this is from before it.");
}

function tell(problems) {   // each sentence beside its own field
  for (const box of $$('[data-f]', form)) {
    const said = problems[box.dataset.f] ?? '', bad = $('.bad', box);
    bad.textContent = said;
    bad.hidden = !said;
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
  fill(got.answers);
  show_packs(got.packs);
  tell({});
  panel(got);
  $('#latest').hidden = true;
  $('#file').textContent = got.file;
  mark = got.mark;
  words = got.words;
  kept = JSON.stringify(answers());
  say(words);
  if (was_broken) $('#name').focus();
}

let queue = Promise.resolve();
const save = last => { queue = queue.then(() => save_now(last)); };   // one at a time, and no press is lost
async function save_now(last = mark) {
  try {
    add_typed();   // a title that was typed and not entered counts too
    while (looking) await asked;   // an address or a starter pack that is still being asked for
    if ($('#employer').value.trim()) await follow();   // and an address that was typed counts too
    if (bad_address) {
      calm(() => { say('Nothing is saved yet. One answer needs another look.'); $('#employer').focus(); });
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
    $('[aria-invalid=true]', form)?.focus();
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
addEventListener('beforeunload', e => { if (choices && unsaved()) e.preventDefault(); });

// ------------------------------------------------------------ today's list
let day = '', reading = false;   // what is on the page now, and whether the employers are being asked
let tracked = '', decisions = [];   // which version of the tracker this page last saw, and the buttons every job gets
let ruled = '', reasons = [], last_day;   // the same for the rules, with the answers to "What was wrong with it?", and the list as it came

async function today(what) {
  const state = $('#read-state');
  try {
    const got = await (what === 'read' ? count('#read-far', ask(what)) : ask(what));
    await calmly(() => show_day(got, what));
  } catch (why) { calm(() => { state.textContent = `Nothing new was read. ${gone(why, 'and press the button again.')}`; }); }
}

$('#read').onclick = async () => {
  if (reading) return;   // the first press is still being answered
  reading = true;
  $('#read').setAttribute('aria-disabled', 'true');
  $('#read-state').textContent = 'Reading the job pages, one a second at each job service.';
  await today('read');
  reading = false;
  $('#read').removeAttribute('aria-disabled');
};

function show_day(got, what = '') {
  const waiting = choices && unsaved() ? ['You have changes in Set up that are not saved yet. This list goes by your saved answers.'] : [];
  const now = JSON.stringify([{ ...got, state: '', mark: '', ruled: '' }, waiting]);
  if (!reading || what === 'read') $('#read-state').textContent = got.state ?? '';   // while the employers are asked, it says so
  tracked = got.mark ?? tracked;
  ruled = got.ruled ?? ruled;
  if (now === day) return;
  [day, last_day] = [now, got];
  decisions = got.decisions ?? [];
  reasons = got.wrong ?? [];
  learn(got);
  const list = $('#list'), open = $$('details[open]', list).map(box => box.dataset.key);   // what somebody opened stays open
  const at = list.contains(document.activeElement) && place_of(document.activeElement);    // and the keyboard keeps its place
  const job_at = document.activeElement.closest('[data-job]')?.dataset.job;                // or stays with the same job
  const line = (className, textContent) => make('p', { className, textContent, dir: 'auto' });
  if (got.broken) {
    $('#beside').hidden = true;
    list.replaceChildren(line('empty', 'The desk can\'t open your answers, so there is no list.'),
      ...got.broken.map(one => line('note', one)), to_setup());
    return;
  }
  list.replaceChildren(...[...waiting, ...got.notes].map(one => line('note', one)),
    ...got.empty ? [line('empty', got.empty), to_setup()] : [got.done, got.nobody].filter(Boolean).map((one, n) =>
      line(got.done && !n ? 'empty' : 'nobody', one)),
    ...got.lists.map(({ name, jobs }) => make('section', { className: 'sec' }, make('h2', { textContent: name }),
      jobs.length ? make('ol', { className: 'jobs' }, ...jobs.map(job)) : line('hint', 'Nothing here today.'))),
    ...got.over ? [folded(got.over, job)] : [],
    ...got.elsewhere ? [line('elsewhere', got.elsewhere)] : [],
    ...got.out.length ? [make('section', { className: 'sec' }, make('h2', { textContent: 'Ruled out, and why' }),
      ...got.out.map(one => folded(one, short)))] : []);
  for (const box of $$('details', list)) if (open.includes(box.dataset.key)) unfold(box);
  if (at) ($$('a, summary, button, textarea', list).find(e => place_of(e) === at) ?? $('.wrong button', of_job(job_at))
    ?? $('button', of_job(job_at)) ?? $('#read')).focus();
  $('#sources').replaceChildren(...got.employers.map(one => make('li', {}, link(one.address, one.name),
    make('span', { className: 'count', textContent: one.words }))));
  $('#questions').replaceChildren(...got.check.map(one => make('li', { textContent: one })));
  $('#yours').hidden = !got.check.length || Boolean(got.empty);
  $('#beside').hidden = !got.employers.length;
}
const place_of = e => e.dataset.key ?? e.href ?? e.parentElement.dataset.key;
const of_job = key => $$('#list [data-job]').find(one => one.dataset.job === key) ?? make('p');
const to_setup = () => make('p', { className: 'back' }, make('a', { href: '#setup', textContent: 'Go to Set up' }));

// Two employers can have the same job open, and somebody who hears only the name of a button has to know which one it is.
const title_at = (title, employer) => employer ? `${title} at ${employer}` : title;
function job({ key: name, title, url, employer, why, lines: said, posted, new: fresh, check, also, gone: went, back, ask: may_ask, rule }) {
  const one = make('li', {});
  one.dataset.job = name;
  if (went) {   // it was here today, and this line says where it is now
    one.className = 'went';
    one.append(make('p', { textContent: went }), ...back ? [decision('back', 'Take it back', title_at(title, employer), name)] : []);
    if (rule) one.append(make('div', { className: 'ruled' }, make('p', { textContent: `Your rule: ${rule.words}` }), press('unrule', 'Take the rule back'),
      make('p', { className: 'hint', textContent: rule.state })));
    else if (may_ask && reasons.length) one.append(wrong?.key === name ? wrong.box : press('open', WHY, 'link', `${WHY} ${title_at(title, employer)}`));
    return one;
  }
  one.append(make('h3', {}, link(url, title, title_at(title, employer))), make('p', { className: 'who', textContent: employer, dir: 'auto' }));
  if (fresh) one.append(make('p', { className: 'fresh', textContent: fresh }));
  if (why) one.append(make('p', { textContent: why }));
  one.append(make('p', { textContent: said.join(' '), dir: 'auto' }), make('p', { className: 'hint', textContent: posted }));
  const notes = check.map(textContent => make('li', { textContent, dir: 'auto' }));
  if (notes.length) one.append(make('ul', { className: 'check' }, ...notes));
  if (also.length) {
    const times = `Posted ${also.length} more ${also.length > 1 ? 'times' : 'time'}`;
    const more = make('details', {}, make('summary', { textContent: times }),
      make('ul', {}, ...also.map(other => make('li', {}, link(other.url, other.words)))));
    more.dataset.key = `${employer}: ${title}`;
    one.append(more);
  }
  if (decisions.length) one.append(make('div', { className: 'acts' }, ...decisions.map(([choice, words]) => decision(choice, words, title_at(title, employer), name))));
  return one;
}
function decision(choice, words, which, name) {
  const button = make('button', { type: 'button', className: choice === decisions[0]?.[0] ? 'btn' : 'btn quiet', textContent: words,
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
for (const part of ['#list', '#tracker', '#mem']) {
  $(part).addEventListener('click', e => { if (doubled(e)) { e.preventDefault(); e.stopPropagation(); } }, true);
  $(part).addEventListener('keydown', e => { if (e.repeat && e.key === 'Enter') e.preventDefault(); });
}

function say_of(name, got) {   // what came of a press on this job
  const now = of_job(name);
  if (!got.refused) $('#went').textContent = got.said;
  else if (now.isConnected) complain(now, got.refused);
  else $('#read-state').textContent = got.refused;
}
$('#list').addEventListener('click', e => {
  const button = e.target.closest('[data-choice]'), one = e.target.closest('[data-job]');
  if (!button) return;
  const { job: name } = one.dataset, { choice } = button.dataset;
  in_turn(one, async () => {
    const got = await ask('decide', { job: name, choice, mark: tracked, ruled });
    await calmly(() => {
      const it = [...got.page.lists ?? [], ...got.page.over ? [got.page.over] : []].flatMap(some => some.jobs).find(one => one.key === name);
      if (!got.refused && it?.ask && !it.rule) wrong = question(name);
      else if (!got.refused && wrong?.key === name) wrong = null;
      show_day(got.page);
      hush = performance.now() + 400;
      say_of(name, got);
    });
  });
});

// What was wrong with it? The job is gone already, so nobody has to answer. An answer gets one rule, and nothing is a rule before the
// person adds it. Only one job is asked about at a time, and its box stays the same when the list is made again.
const WHY = 'What was wrong with it?';
let wrong = null, wait_to_check;
function press(what, textContent, className = 'btn quiet', ariaLabel = textContent) {
  const button = make('button', { type: 'button', className, textContent, ariaLabel });
  button.dataset.wrong = button.dataset.key = what;
  return button;
}
function question(key) {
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
    $('#went').textContent = got.words ? `It would remember this: ${got.words} ${got.says}` : got.says;
  };
  const it = { key, box, words, show, answer: '' };
  return it;
}
function redraw() {   // the same list, with the question opened or closed
  day = '';
  show_day(last_day);
}

$('#list').addEventListener('click', e => {
  const button = e.target.closest('[data-wrong]'), one = e.target.closest('[data-job]');
  if (!button) return;
  const { job: name } = one.dataset, what = button.dataset.wrong;
  if (what === 'open' || what === 'skip') {
    wrong = what === 'open' ? question(name) : null;
    return redraw();
  }
  const changes = ['agree', 'unrule'].includes(what), asked = wrong;
  in_turn(one, async () => {
    const got = await ask(changes ? what : 'why', { job: name, choice: what, words: changes ? wrong?.words.value : '', wrong: changes ? wrong?.answer : '', ruled });
    await calmly(() => {
      if (!changes) return asked.show(got, what);
      if (!got.refused) wrong = null;
      show_day(got.page);
      hush = performance.now() + 400;
      say_of(name, got);
    });
  });
});
const short = ({ title, url, employer, why }) => make('li', {}, link(url, title, title_at(title, employer)), ' ',
  make('span', { className: 'count', textContent: `${employer}. ${why}`, dir: 'auto' }));

function folded({ name, jobs }, one) {   // a long list is only made when somebody opens it
  const box = make('details', { className: one === short ? 'out' : 'over' }, make('summary', { textContent: name }));
  box.dataset.key = one === short ? name.split(':')[0] : 'over';
  box.fill = () => {
    if (!$('ol', box)) box.append(make('ol', { className: one === short ? 'rows' : 'jobs' }, ...jobs.map(one)));
  };
  $('summary', box).onclick = box.fill;   // before it opens, so the next press on Tab finds what is inside
  box.ontoggle = box.fill;                // and when something else opens it, like a search in the page
  return box;
}
function unfold(box) {   // at once, and not only when the browser gets to it
  box.fill?.();
  box.open = true;
}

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
  const box = $('#tracker'), line = (className, textContent) => make('p', { className, textContent, dir: 'auto' });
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
  const line = (className, textContent) => make('p', { className, textContent, dir: 'auto' });
  if (got.broken) {
    [remembered, on_page] = [null, ''];
    $('#pages').replaceChildren();
    $('#page').replaceChildren(line('empty', 'The desk can\'t open your answers, so there is no memory to show.'), ...got.broken.map(one => line('note', one)), to_setup());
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
  const line = (className, textContent) => make('p', { className, textContent, dir: 'auto' }), hits = some => some.map(one => line('hit', one));
  const part = (name, rules, empty = '') => [make('h3', { textContent: name }), rules.length ? make('ul', { className: 'rules' }, ...rules.map(rule)) : line('hint', empty)];
  const inside = {
    about: () => [...hits(got.lines), ...got.yours.length ? [make('h3', { textContent: 'What you wrote there yourself' }), ...hits(got.yours)] : []],
    rules: () => [make('ul', { className: 'rules' }, ...got.follows.map(rule)), ...got.kept.length ? part('Kept, and not followed now', got.kept) : []],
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
  if (here === 'tracker') tracker();
  if (here === 'memory') memory();
  if (!moved) return;
  $('h1', to).focus({ preventScroll: true });
  scrollTo(0, places[here] ?? 0);
}
addEventListener('hashchange', go);
go();
open();
