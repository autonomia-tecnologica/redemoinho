import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { validate } from '../core/validate.js';

for (const name of ['table', 'hand']) {
  test(`receita ${name} passa em validate()`, () => {
    const r = validate(JSON.parse(readFileSync(new URL(`../scenes/${name}.json`, import.meta.url), 'utf8')));
    assert.equal(r.ok, true, JSON.stringify(r.errors));
    assert.equal(r.warnings.length, 0, JSON.stringify(r.warnings));
  });
}

test('runner (se beats.js existir) amostra uma pose por slot', async (t) => {
  let mod;
  try { mod = await import('../core/beats.js'); } catch { return t.skip('beats.js ausente'); }
  for (const name of ['table', 'hand']) {
    const { recipe } = validate(JSON.parse(readFileSync(new URL(`../scenes/${name}.json`, import.meta.url), 'utf8')));
    const run = mod.createRunner(recipe);
    for (const loc of [0, recipe.cycle / 2, recipe.cycle - 0.01]) {
      const s = run.sample(loc, 0);
      assert.equal(s.length, run.count);
      assert.ok(s.every((p) => [p.x, p.y, p.z, p.rotY].every(Number.isFinite)));
    }
    assert.equal(run.home().length, run.count);
  }
});
