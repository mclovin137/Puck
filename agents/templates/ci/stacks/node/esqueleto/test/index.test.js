import { test } from "node:test";
import assert from "node:assert/strict";
import { somar } from "../src/index.js";

test("somar", () => {
  assert.equal(somar(2, 3), 5);
});
