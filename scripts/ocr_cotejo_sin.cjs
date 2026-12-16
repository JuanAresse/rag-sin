const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { createWorker, OEM, PSM } = require(path.resolve('tmp/pdfs/sin-benchmark-full/node/node_modules/tesseract.js'));

const [file, concurrency] = process.argv.slice(2);
const jobs = JSON.parse(fs.readFileSync(file, 'utf8'));
const missing = jobs.filter(({ output, image }) => !fs.existsSync(output) || !fs.existsSync(image));
let next = 0;
let failures = 0;
let finished = 0;

async function work() {
  const worker = await createWorker('spa', OEM.LSTM_ONLY, {
    langPath: path.resolve('tmp/pdfs/sin-benchmark-full'), gzip: false, cacheMethod: 'none',
  });
  try {
    while (next < missing.length) {
      const { pdf, page, image, output } = missing[next++];
      try {
        if (pdf && !fs.existsSync(image)) {
          execFileSync('pdftoppm', ['-r', '220', '-gray', '-f', String(page), '-l', String(page),
            '-png', '-singlefile', pdf, image.slice(0, -4)], { timeout: 60000 });
        }
        await worker.setParameters({ tessedit_pageseg_mode: pdf ? PSM.AUTO : PSM.SINGLE_LINE, user_defined_dpi: '220' });
        const { data } = await worker.recognize(image, {}, { tsv: Boolean(pdf) });
        fs.writeFileSync(output + '.tmp', pdf ? data.tsv : data.text, 'utf8');
        fs.renameSync(output + '.tmp', output);
      } catch (error) {
        failures++;
        console.error(`${path.basename(image)}: ${error.message}`);
      }
      finished++;
      if (finished % 50 === 0 || finished === missing.length) console.log(`${finished}/${missing.length}`);
    }
  } finally {
    await worker.terminate();
  }
}

Promise.all(Array.from({ length: Math.min(Number(concurrency), missing.length) }, work)).then(() => {
  if (failures) process.exitCode = 1;
}).catch((error) => { console.error(error); process.exitCode = 1; });
