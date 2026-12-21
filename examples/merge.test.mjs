import assert from "node:assert/strict";
import test from "node:test";
import {applySettings, unsafeMerge} from "./merge.mjs";

test("a member named __proto__ reaches every object", t => {
  t.after(() => { delete Object.prototype.isAdmin; });
  const input = JSON.parse('{"dark":true,"__proto__":{"isAdmin":true}}');
  const settings = applySettings({dark: false}, input);
  assert.deepEqual(settings, {dark: true});
  assert.equal({}.isAdmin, undefined);
  unsafeMerge({dark: false}, input);
  assert.equal({}.isAdmin, true);
});
