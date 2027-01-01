import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptsDir = path.dirname(fileURLToPath(import.meta.url));
const python = process.platform === 'win32' ? 'python' : 'python3';
const result = spawnSync(python, [path.join(scriptsDir, 'run_unit_tests.py')], {
  cwd: path.resolve(scriptsDir, '../..'),
  stdio: 'inherit',
});

if (result.error) {
  console.error(`Could not start ${python}: ${result.error.message}`);
  process.exit(1);
}

process.exit(result.status ?? 1);
