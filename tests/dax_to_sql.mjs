// Reads the Power BI model (TMDL files) and turns DAX queries into DuckDB SQL.
// Usage: node dax_to_sql.mjs <definition folder>  < queries.json  > sql.json
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { createCompiler } from "dax-sql";
import { tmdlToModel } from "dax-sql/formats/tmdl.js";

const root = process.argv[2];
const files = {};
const walk = (dir) =>
  readdirSync(dir).forEach((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (name.endsWith(".tmdl")) files[relative(root, path)] = readFileSync(path, "utf8");
  });
walk(root);

const model = tmdlToModel(files);
// Every key exists in its lookup table (see test_model.py), so there is no blank row.
model.relationships.forEach((r) => (r.assumeIntegrity = true));
const dax = createCompiler(model, { tableSource: (t) => `"${t.name}"` });
const queries = JSON.parse(readFileSync(0, "utf8"));
const result = Object.fromEntries(Object.entries(queries).map(([name, query]) => [name, dax.compile(query).sql]));
console.log(JSON.stringify(result));
