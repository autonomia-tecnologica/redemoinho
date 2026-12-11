import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { validate } from '../core/validate.js';

const fx = (n) => JSON.parse(readFileSync(new URL(`./fixtures/${n}.json`, import.meta.url), 'utf8'));
const rejects = (name, path, re) => test(`rejeita ${name}`, () => {
  const r = validate(fx(name));
  assert.equal(r.ok, false);
  const e = r.errors.find((x) => x.path === path);
  assert.ok(e, `esperava erro em ${path}; veio ${JSON.stringify(r.errors)}`);
  assert.match(e.msg, re);
});

test('receita válida passa e é normalizada', () => {
  const r = validate(fx('valid'));
  assert.equal(r.ok, true, JSON.stringify(r.errors));
  assert.equal(r.warnings.length, 0);
  assert.equal(r.recipe.beats[0].ease, 'inOut');
  assert.deepEqual(r.recipe.beats[2].to, { formation: 'home' });
});

rejects('bad-name', 'beats[0].do', /fora do vocabulário/);
rejects('bad-dur', 'beats[1].dur', /fora da faixa 0\.3\.\.10/);
rejects('bad-sum', 'beats', /soma das dur/);
rejects('bad-shot', 'camera.shot', /shot nomeado/);
rejects('bad-count', 'actors.deck.count', /fora da faixa 1\.\.104/);

test('loop perfect sem terminar em home anexa settle e avisa', () => {
  const r = validate(fx('open-loop'));
  assert.equal(r.ok, true);
  assert.equal(r.warnings.length, 1);
  assert.equal(r.recipe.beats.at(-1).do, 'settle');
  assert.equal(r.recipe.cycle, 12.3);
});

test('campo de coordenada é rejeitado', () => {
  const x = fx('valid'); x.beats[0].y = 3;
  const r = validate(x);
  assert.ok(r.errors.some((e) => e.path === 'beats[0].y'));
});

test('clusters fora da faixa', () => {
  const x = fx('valid'); x.beats[0].to.clusters = 12;
  assert.ok(validate(x).errors.some((e) => e.path === 'beats[0].to.clusters'));
});
