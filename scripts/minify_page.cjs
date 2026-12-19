const {minify} = require('../tests/node_modules/terser');
const source = require('node:fs').readFileSync(0);

async function render() {
  if (process.argv[2] === '--gzip') {
    const {gzipAsync} = require('../tests/node_modules/@gfx/zopfli');
    process.stdout.write(await gzipAsync(source, {numiterations: 30}));
    return;
  }
  let page = source.toString('utf8').trim().replace(/<style>([\s\S]*?)<\/style>/g,
    (_, css) => '<style>' + css.trim().replace(/}\s+/g, '}') + '</style>');
  for (const [tag, js] of page.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
    // Preserve globals referenced by inline handlers and the second script.
    const {code} = await minify(js, {compress: {passes: 2}, mangle: true});
    page = page.replace(tag, () => '<script>' + code + '</script>');
  }
  process.stdout.write(page.replace(/>\n\s*</g, '><'));
}
render().catch(error => { console.error(error); process.exitCode = 1; });
