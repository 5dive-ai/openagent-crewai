#!/usr/bin/env node
// Parity bridge: exercises the REAL @5dive/openagent JS lib so the Python
// package can prove byte-for-byte compatibility (DIVE-921 hard CI gate).
//
// Resolve the lib from OPENAGENT_PKG_DIR (a checkout / installed package root);
// in CI this is `npm i @5dive/openagent` then node_modules/@5dive/openagent.
//
// Modes (all read a JSON file arg, write JSON to stdout):
//   verify   <file>  {receipt,sigs}          -> {ok, signers|reason}; exit 1 if !ok
//   cosign   <file>  {receipt, privs:[pem]}   -> {receipt, sigs}  (real lib signing)
//   canonical<file>  <any doc>                -> {canonical: "<utf8>"}
const fs = require("fs");
const path = require("path");

const pkgDir = process.env.OPENAGENT_PKG_DIR || "@5dive/openagent";
function lib(name) {
  const base = pkgDir.startsWith("@") ? pkgDir : path.resolve(pkgDir);
  return require(path.join(base, "lib", name));
}

const [mode, file] = process.argv.slice(2);
const input = JSON.parse(fs.readFileSync(file, "utf8"));

if (mode === "verify") {
  const r = lib("receipts");
  const res = r.verify(input, { requireBoth: true });
  process.stdout.write(JSON.stringify(res));
  process.exit(res.ok ? 0 : 1);
} else if (mode === "cosign") {
  const r = lib("receipts");
  const sigs = input.privs.map((p) => r.sign(input.receipt, p));
  process.stdout.write(JSON.stringify({ receipt: input.receipt, sigs }));
} else if (mode === "canonical") {
  const { canonicalBytes } = lib("provenance");
  process.stdout.write(JSON.stringify({ canonical: canonicalBytes(input).toString("utf8") }));
} else {
  process.stderr.write("unknown mode: " + mode + "\n");
  process.exit(2);
}
