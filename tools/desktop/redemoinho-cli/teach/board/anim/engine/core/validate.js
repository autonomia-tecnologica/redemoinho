// Validador puro de receitas declarativas (sem DOM, sem three).
// validate(recipe) -> {ok, errors:[{path,msg}], warnings:[{path,msg}], recipe}

export const VOCAB = Object.freeze({
  kind: ['deck'],
  formation: ['home', 'packets', 'scatter', 'fan', 'row', 'grid', 'spread'],
  do: ['deal', 'swirl', 'gather', 'cut', 'riffle', 'settle', 'wait'],
  stagger: ['none', 'random', 'rank'],
  ease: ['linear', 'in', 'out', 'inOut'],
  shot: ['table-top', 'table-34', 'hand-side', 'deck-close'],
  loop: ['perfect', 'continue'],
});
export const RANGES = Object.freeze({
  count: [1, 104], dur: [0.3, 10], clusters: [3, 9],
});
const EPS = 1e-6;
const TOP = ['v', 'stage', 'seed', 'cycle', 'actors', 'home', 'loop', 'beats', 'camera'];
const ACTOR = ['kind', 'count', 'tones', 'split'];
const BEAT = ['do', 'to', 'dur', 'stagger', 'ease', 'passes'];
const TO = ['formation', 'clusters'];
const HOME = ['formation', 'anchor', 'rotY'];
const CAM = ['shot', 'drift'];

const isNum = (x) => typeof x === 'number' && Number.isFinite(x);
const isObj = (x) => x && typeof x === 'object' && !Array.isArray(x);
const list = (a) => a.join(', ');

export function validate(input) {
  const errors = [], warnings = [];
  const err = (path, msg) => errors.push({ path, msg });
  const warn = (path, msg) => warnings.push({ path, msg });
  const unknownKeys = (o, allowed, path) => {
    for (const k of Object.keys(o)) {
      if (!allowed.includes(k)) {
        err(path ? `${path}.${k}` : k,
          `campo "${k}" não existe no vocabulário (permitidos: ${list(allowed)}). Não use coordenadas, alturas, z-order nem fade.`);
      }
    }
  };
  const oneOf = (v, set, path, what) => {
    if (typeof v !== 'string' || !set.includes(v)) {
      err(path, `${what} "${v}" fora do vocabulário (use: ${list(set)}).`);
      return false;
    }
    return true;
  };
  const range = (v, [lo, hi], path, what) => {
    if (!isNum(v)) { err(path, `${what} deve ser um número (recebido ${JSON.stringify(v)}).`); return false; }
    if (v < lo || v > hi) { err(path, `${what} ${v} fora da faixa ${lo}..${hi}.`); return false; }
    return true;
  };

  if (!isObj(input)) {
    err('', 'a receita deve ser um objeto JSON.');
    return { ok: false, errors, warnings, recipe: null };
  }
  const r = JSON.parse(JSON.stringify(input));
  unknownKeys(r, TOP, '');

  if (r.v !== 1) err('v', `versão do contrato deve ser 1 (recebido ${JSON.stringify(r.v)}).`);
  if (r.stage === undefined) r.stage = 'table';
  else if (r.stage !== 'table') err('stage', `stage "${r.stage}" fora do vocabulário (use: table).`);
  if (r.seed === undefined) r.seed = 1;
  else if (!Number.isInteger(r.seed)) err('seed', 'seed deve ser um inteiro.');

  // cycle
  if (!isNum(r.cycle) || r.cycle <= 0) err('cycle', 'cycle (duração do ciclo em segundos) deve ser um número positivo.');

  // actors
  if (!isObj(r.actors) || !Object.keys(r.actors).length) {
    err('actors', 'actors deve ter ao menos um ator (ex.: {"deck":{"kind":"deck","count":52}}).');
  } else {
    for (const [name, a] of Object.entries(r.actors)) {
      const p = `actors.${name}`;
      if (!isObj(a)) { err(p, 'ator deve ser um objeto.'); continue; }
      unknownKeys(a, ACTOR, p);
      oneOf(a.kind, VOCAB.kind, `${p}.kind`, 'kind');
      range(a.count, RANGES.count, `${p}.count`, 'count');
      if (a.tones !== undefined &&
          (!Array.isArray(a.tones) || a.tones.some((t) => typeof t !== 'string'))) {
        err(`${p}.tones`, 'tones deve ser uma lista de nomes de tom (texto).');
      }
      if (a.split !== undefined) {
        if (!Number.isInteger(a.split) || a.split < 1 || (isNum(a.count) && a.split >= a.count)) {
          err(`${p}.split`, 'split deve ser inteiro entre 1 e count-1.');
        }
      }
    }
  }

  // home
  if (r.home === undefined) r.home = { formation: 'home' };
  if (!isObj(r.home)) err('home', 'home deve ser um objeto.');
  else {
    unknownKeys(r.home, HOME, 'home');
    if (r.home.formation === undefined) r.home.formation = 'home';
    oneOf(r.home.formation, VOCAB.formation, 'home.formation', 'formation');
    if (r.home.anchor !== undefined &&
        !(Array.isArray(r.home.anchor) && r.home.anchor.length === 2 && r.home.anchor.every(isNum))) {
      err('home.anchor', 'anchor deve ser [x, y] numérico (posição relativa da mesa, não coordenada de cena).');
    }
    if (r.home.rotY !== undefined && !isNum(r.home.rotY)) err('home.rotY', 'rotY deve ser um número (radianos).');
  }

  // loop
  if (r.loop === undefined) r.loop = 'perfect';
  else oneOf(r.loop, VOCAB.loop, 'loop', 'loop');

  // beats
  let sum = 0, sumOk = true, atHome = true;
  if (!Array.isArray(r.beats) || !r.beats.length) {
    err('beats', 'beats deve ser uma lista com ao menos um beat.');
    sumOk = false;
  } else {
    r.beats.forEach((b, i) => {
      const p = `beats[${i}]`;
      if (!isObj(b)) { err(p, 'beat deve ser um objeto.'); sumOk = false; return; }
      unknownKeys(b, BEAT, p);
      const okDo = oneOf(b.do, VOCAB.do, `${p}.do`, 'ação');
      if (range(b.dur, RANGES.dur, `${p}.dur`, 'dur')) sum += b.dur; else sumOk = false;
      if (b.stagger === undefined) b.stagger = 'none';
      else oneOf(b.stagger, VOCAB.stagger, `${p}.stagger`, 'stagger');
      if (b.ease === undefined) b.ease = 'inOut';
      else oneOf(b.ease, VOCAB.ease, `${p}.ease`, 'ease');
      if (b.passes !== undefined) {
        if (b.do !== 'swirl') err(`${p}.passes`, 'passes só vale para a ação swirl.');
        else if (!Number.isInteger(b.passes) || b.passes < 1 || b.passes > 8) err(`${p}.passes`, 'passes deve ser inteiro entre 1 e 8.');
      }
      if (b.to !== undefined) {
        if (typeof b.to === 'string') b.to = { formation: b.to };
        if (!isObj(b.to)) err(`${p}.to`, 'to deve ser um nome de formação ou {formation, clusters}.');
        else {
          unknownKeys(b.to, TO, `${p}.to`);
          oneOf(b.to.formation, VOCAB.formation, `${p}.to.formation`, 'formation');
          if (b.to.clusters !== undefined) {
            if (b.to.formation !== 'scatter') err(`${p}.to.clusters`, 'clusters só vale para a formação scatter.');
            else range(b.to.clusters, RANGES.clusters, `${p}.to.clusters`, 'clusters');
          }
        }
      }
      if (okDo) {
        if ((b.do === 'deal' || b.do === 'gather') && b.to === undefined) {
          err(`${p}.to`, `a ação ${b.do} exige "to" (formação de destino).`);
        }
        if (b.do === 'gather' && isObj(b.to) && b.to.formation !== 'home') {
          err(`${p}.to`, 'gather só pode juntar em "home".');
        }
        if (['swirl', 'cut', 'riffle', 'settle', 'wait'].includes(b.do) && b.to !== undefined) {
          err(`${p}.to`, `a ação ${b.do} não aceita "to".`);
        }
        // estado final (para loop perfect)
        if (b.do === 'wait') { /* mantém */ }
        else if (b.do === 'settle') atHome = true;
        else if (b.do === 'gather') atHome = isObj(b.to) && b.to.formation === 'home';
        else if (b.do === 'deal') atHome = isObj(b.to) && b.to.formation === 'home';
        else atHome = false; // swirl, cut, riffle deixam o baralho fora de home
      }
    });
  }

  if (sumOk && isNum(r.cycle) && Math.abs(sum - r.cycle) > EPS) {
    err('beats', `a soma das dur dos beats (${+sum.toFixed(6)}) deve ser igual a cycle (${r.cycle}).`);
  }

  // camera
  if (r.camera === undefined) r.camera = { shot: 'table-34', drift: 'off' };
  if (!isObj(r.camera)) err('camera', 'camera deve ser {shot, drift}. Câmera só por shot nomeado, nunca coordenadas.');
  else {
    unknownKeys(r.camera, CAM, 'camera');
    if (r.camera.shot === undefined) r.camera.shot = 'table-34';
    if (typeof r.camera.shot !== 'string' || !VOCAB.shot.includes(r.camera.shot)) {
      err('camera.shot', `shot "${JSON.stringify(r.camera.shot)}" inválido: câmera só por shot nomeado (${list(VOCAB.shot)}), nunca coordenadas.`);
    }
    if (r.camera.drift === undefined) r.camera.drift = 'off';
    else if (!['on', 'off'].includes(r.camera.drift)) err('camera.drift', 'drift deve ser "on" ou "off".');
  }

  // loop perfect: termina em home
  if (!errors.length && r.loop === 'perfect' && !atHome) {
    const dur = RANGES.dur[0];
    r.beats.push({ do: 'settle', dur, stagger: 'none', ease: 'inOut' });
    r.cycle = +(r.cycle + dur).toFixed(6);
    warn(`beats[${r.beats.length - 1}]`,
      `loop "perfect" exige terminar em home: anexei um beat settle de ${dur}s (cycle passou a ${r.cycle}). Termine com gather para home ou settle para evitar isto.`);
  }

  return { ok: errors.length === 0, errors, warnings, recipe: errors.length ? null : r };
}
