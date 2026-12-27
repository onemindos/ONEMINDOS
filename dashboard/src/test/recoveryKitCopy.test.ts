// SPDX-License-Identifier: Apache-2.0
// @vitest-environment node
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { expect, it } from 'vitest';

const root = fileURLToPath(new URL('../../../', import.meta.url));

it('uses Recovery kit in dashboard and shared UI copy', () => {
  const matches: string[] = [];

  for (const dir of ['dashboard/src', 'ui/src']) {
    for (const file of readdirSync(join(root, dir), { recursive: true })) {
      if (!/\.[jt]sx?$/.test(file) || /\.(?:test|spec)\.[jt]sx?$/.test(file)) continue;

      const path = join(dir, file);
      const source = ts.createSourceFile(path, readFileSync(join(root, path), 'utf8'), ts.ScriptTarget.Latest);

      function visit(node: ts.Node) {
        // Settings search keywords can include legacy aliases that are never rendered.
        if (ts.isPropertyAssignment(node) && node.name.getText(source) === 'keywords') return;

        // AST text nodes cover JSX, quoted strings and template strings without matching comments.
        if ((ts.isJsxText(node) || ts.isStringLiteralLike(node) || ts.isTemplateLiteralToken(node)) &&
            /\bemergency\s+kit\b/i.test(node.text)) {
          const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
          matches.push(`${path}:${line + 1}`);
        }
        ts.forEachChild(node, visit);
      }

      visit(source);
    }
  }

  expect(matches).toEqual([]);
});
