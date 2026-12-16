const fs = require('node:fs');
const path = require('node:path');
const { createHash, randomUUID } = require('node:crypto');
const { execFileSync } = require('node:child_process');

const [manifest, benchmark = 'tmp/pdfs/sin-benchmark-full'] = process.argv.slice(2);
if (!manifest) throw new Error('Indicar la ruta del manifiesto de planillas');
const { createWorker, OEM, PSM } = require(path.resolve(benchmark, 'node/node_modules/tesseract.js'));
const profile = 'tesseract-spa-220';
const output = path.resolve('.data/sin-extracciones');
const stem = path.basename(manifest, '.json');
const rasters = path.resolve('.data', stem, 'imagenes');
const documents = JSON.parse(fs.readFileSync(manifest, 'utf8')).documents;
const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const cachePath = (doc, page) => path.join(output, doc.sha256, profile, String(page).padStart(4, '0') + '.json');

function cached(doc, page) {
  try {
    const row = JSON.parse(fs.readFileSync(cachePath(doc, page), 'utf8'));
    return row.page === page && row.pdf_sha256 === doc.sha256 && row.model === profile
      && typeof row.transcription === 'string' && !!row.transcription.trim() && Array.isArray(row.tables_html);
  } catch (error) {
    if (error.code !== 'ENOENT' && !(error instanceof SyntaxError)) throw error;
    return false;
  }
}

async function main() {
  const jobs = [];
  let reused = 0;
  for (const doc of documents.filter((item) => item.ocr_profile === profile)) {
    if (sha256(fs.readFileSync(doc.local_pdf)) !== doc.sha256) {
      throw new Error(`El PDF de ${doc.id} no coincide con el manifiesto`);
    }
    const dir = path.join(rasters, doc.id);
    fs.mkdirSync(dir, { recursive: true });
    const [first, last] = doc.pdf_page_range;
    for (let page = first; page <= last; page++) {
      if (cached(doc, page)) {
        reused++;
        continue;
      }
      jobs.push({ doc, page, dir });
    }
  }
  console.log(`Páginas en caché: ${reused}. Páginas por extraer: ${jobs.length}.`);
  let next = 0;
  async function recognize() {
    const worker = await createWorker('spa', OEM.LSTM_ONLY, {
      langPath: path.resolve(benchmark), gzip: false, cacheMethod: 'none',
    });
    try {
      await worker.setParameters({ tessedit_pageseg_mode: PSM.AUTO, user_defined_dpi: '220' });
      for (let i = next++; i < jobs.length; i = next++) {
        const { doc, page, dir } = jobs[i];
        let image = path.join(dir, 'p-' + String(page).padStart(String(doc.pdf_pages).length, '0') + '.png');
        if (!fs.existsSync(image)) {
          const prefix = path.join(dir, 'individual-' + page);
          execFileSync('pdftoppm', ['-f', String(page), '-l', String(page), '-r', '220',
            '-gray', '-png', '-singlefile', doc.local_pdf, prefix], { timeout: 60000 });
          image = prefix + '.png';
        }
        const { data } = await worker.recognize(image, {}, { tsv: true });
        if (!data.text.trim()) throw new Error(`OCR vacío de ${doc.id}, página ${page}`);
        const target = cachePath(doc, page);
        fs.mkdirSync(path.dirname(target), { recursive: true });
        const temporary = target + '.' + randomUUID() + '.tmp';
        fs.writeFileSync(temporary, JSON.stringify({
          page, pdf_sha256: doc.sha256, model: profile, transcription: data.text,
          tables_html: [], confidence: data.confidence, tsv: data.tsv,
        }));
        fs.renameSync(temporary, target);
        console.log(doc.id, page, data.confidence.toFixed(1));
      }
    } finally {
      await worker.terminate();
    }
  }
  const outcomes = await Promise.allSettled(Array.from({ length: Math.min(6, jobs.length) }, recognize));
  const failures = outcomes.filter((outcome) => outcome.status === 'rejected');
  if (failures.length) throw new AggregateError(failures.map((outcome) => outcome.reason), 'OCR incompleto');
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
