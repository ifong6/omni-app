/**
 * validate_jsx.js — Parse JSX with sucrase to check for syntax errors.
 *
 * Usage: node validate_jsx.js <jsx_file>
 * Exit 0 = valid, Exit 1 = invalid (error message on stderr)
 */
const fs = require('fs');
const { transform } = require('sucrase');

const inputFile = process.argv[2];
if (!inputFile) {
  console.error('Usage: node validate_jsx.js <jsx_file>');
  process.exit(2);
}

const jsx = fs.readFileSync(inputFile, 'utf-8');

try {
  transform(jsx, {
    transforms: ['jsx'],
    jsxRuntime: 'classic',
    production: true,
  });
  process.exit(0);
} catch (err) {
  // Output a clean, actionable error message
  console.error(err.message);
  process.exit(1);
}
