import { api } from './api.js';

const $ = (id) => document.getElementById(id);

const el = {
    health: $('healthBadge'),
    dropzone: $('dropzone'),
    fileInput: $('fileInput'),
    selectedList: $('selectedList'),
    clearBtn: $('clearBtn'),
    uploadBtn: $('uploadBtn'),
    uploadStatus: $('uploadStatus'),
    uploadResults: $('uploadResults'),
    rawJson: $('rawJson'),
    rawJsonPre: $('rawJsonPre'),
    refreshBtn: $('refreshBtn'),
    docsBody: $('docsBody'),
    docsEmpty: $('docsEmpty'),
    chunksCard: $('chunksCard'),
    chunksTitle: $('chunksTitle'),
    chunksList: $('chunksList'),
    closeChunksBtn: $('closeChunksBtn'),
    searchForm: $('searchForm'),
    searchInput: $('searchInput'),
    searchK: $('searchK'),
    searchVectors: $('searchVectors'),
    searchBtn: $('searchBtn'),
    searchStatus: $('searchStatus'),
    queryVector: $('queryVector'),
    searchResults: $('searchResults'),
};

let selected = []; // File[]
let busy = false;

// ---------- utilidades ----------
function make(tag, { className, text, attrs } = {}, children = []) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (attrs) for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    for (const child of children) node.append(child);
    return node;
}

function formatBytes(bytes) {
    if (bytes == null) return '—';
    const units = ['B', 'KB', 'MB', 'GB'];
    let i = 0;
    let n = bytes;
    while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
    return `${n.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

function formatDate(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('es');
}

const isPdf = (f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf');
const fileKey = (f) => `${f.name}|${f.size}|${f.lastModified}`;

// ---------- estado del backend ----------
async function checkHealth() {
    try {
        const h = await api.healthDb();
        const ok = h.tables_ready && h.embedding_model_ready;
        el.health.className = `badge ${ok ? 'badge--ok' : 'badge--warn'}`;
        el.health.textContent = ok
            ? `Listo · ${h.dimensions} dims · sqlite-vec ${h.vec_version}`
            : (h.embedding_model_ready ? 'Tablas no creadas' : 'Modelo no descargado');
        el.health.title = `${h.embedding_model} · ${h.database_path}`;
    } catch (err) {
        el.health.className = 'badge badge--error';
        el.health.textContent = 'Backend no disponible';
        el.health.title = err.message;
    }
}

// ---------- selección de archivos ----------
function addFiles(fileList) {
    const known = new Set(selected.map(fileKey));
    const rejected = [];
    for (const f of fileList) {
        if (!isPdf(f)) { rejected.push(f.name); continue; }
        if (!known.has(fileKey(f))) { selected.push(f); known.add(fileKey(f)); }
    }
    el.uploadStatus.className = 'status';
    el.uploadStatus.textContent = rejected.length ? `Ignorados (no son PDF): ${rejected.join(', ')}` : '';
    renderSelected();
}

function renderSelected() {
    el.selectedList.replaceChildren(
        ...selected.map((f, i) => {
            const remove = make('button', {
                className: 'icon-btn', text: '×',
                attrs: { type: 'button', 'aria-label': `Quitar ${f.name}` },
            });
            remove.addEventListener('click', () => { selected.splice(i, 1); renderSelected(); });
            remove.disabled = busy;
            return make('li', { className: 'file-list__item' }, [
                make('span', { className: 'file-list__name', text: f.name }),
                make('span', { className: 'muted', text: formatBytes(f.size) }),
                remove,
            ]);
        })
    );
    el.uploadBtn.disabled = busy || selected.length === 0;
    el.clearBtn.disabled = busy || selected.length === 0;
    el.uploadBtn.textContent = selected.length > 1 ? `Vectorizar ${selected.length} archivos` : 'Vectorizar';
}

el.fileInput.addEventListener('change', (e) => {
    addFiles(e.target.files);
    e.target.value = ''; // permite volver a elegir el mismo archivo
});

['dragenter', 'dragover'].forEach((type) =>
    el.dropzone.addEventListener(type, (e) => {
        e.preventDefault();
        if (!busy) el.dropzone.classList.add('dropzone--active');
    })
);
['dragleave', 'drop'].forEach((type) =>
    el.dropzone.addEventListener(type, (e) => {
        e.preventDefault();
        el.dropzone.classList.remove('dropzone--active');
    })
);
el.dropzone.addEventListener('drop', (e) => { if (!busy) addFiles(e.dataTransfer.files); });

el.clearBtn.addEventListener('click', () => {
    selected = [];
    el.uploadStatus.textContent = '';
    renderSelected();
});

// ---------- carga y vectorización ----------
const STATUS_LABEL = { processed: 'Vectorizado', duplicate: 'Duplicado', error: 'Error' };

function renderResults(results) {
    el.uploadResults.replaceChildren(
        ...results.map((r) => {
            const params = r.status === 'error' ? [] : [
                ['Archivo', r.filename],
                ['Versión', r.version],
                ['Páginas', r.pages],
                ['Fragmentos', r.num_chunks],
                ['Dimensiones', r.dimensions],
                ['Modelo', r.embedding_model],
                ['Chunk / solape', `${r.chunk_size} / ${r.chunk_overlap}`],
                ['Tiempo', `${r.processing_ms} ms`],
            ];
            return make('article', { className: `result result--${r.status}` }, [
                make('div', { className: 'result__head' }, [
                    make('strong', { text: r.original_filename }),
                    make('span', { className: `badge badge--${r.status}`, text: STATUS_LABEL[r.status] }),
                ]),
                ...(r.detail ? [make('p', { className: 'muted', text: r.detail })] : []),
                ...(params.length ? [make('dl', { className: 'params' },
                    params.flatMap(([k, v]) => [make('dt', { text: k }), make('dd', { text: v })]))] : []),
            ]);
        })
    );
    el.rawJsonPre.textContent = JSON.stringify(results, null, 2);
    el.rawJson.hidden = false;
}

el.uploadBtn.addEventListener('click', async () => {
    if (!selected.length || busy) return;
    busy = true;
    renderSelected();
    const started = performance.now();
    el.uploadStatus.className = 'status status--busy';
    el.uploadStatus.textContent = `Procesando ${selected.length} archivo(s)… esto puede tardar según el tamaño.`;

    try {
        const results = await api.uploadDocuments(selected);
        const ok = results.filter((r) => r.status === 'processed').length;
        const secs = ((performance.now() - started) / 1000).toFixed(1);
        el.uploadStatus.className = 'status';
        el.uploadStatus.textContent = `${ok} de ${results.length} vectorizado(s) en ${secs} s.`;
        renderResults(results);
        selected = [];
        await loadDocuments();
    } catch (err) {
        el.uploadStatus.className = 'status status--error';
        el.uploadStatus.textContent = `Error: ${err.message}`;
    } finally {
        busy = false;
        renderSelected();
    }
});

// ---------- listado ----------
async function loadDocuments() {
    try {
        const docs = await api.listDocuments();
        el.docsEmpty.hidden = docs.length > 0;
        el.docsBody.replaceChildren(
            ...docs.map((d) => {
                const view = make('button', { className: 'btn btn--small', text: 'Fragmentos', attrs: { type: 'button' } });
                view.addEventListener('click', () => showChunks(d));
                return make('tr', {}, [
                    make('td', {}, [
                        make('div', { className: 'doc-name', text: d.name }),
                        make('div', { className: 'muted small', text: d.filename }),
                    ]),
                    make('td', { text: `v${d.version}` }),
                    make('td', { text: d.pages }),
                    make('td', { text: d.num_chunks }),
                    make('td', { text: d.dimensions }),
                    make('td', { text: formatBytes(d.size_bytes) }),
                    make('td', { className: 'nowrap', text: formatDate(d.created_at) }),
                    make('td', {}, [view]),
                ]);
            })
        );
    } catch (err) {
        el.docsEmpty.hidden = false;
        el.docsEmpty.textContent = `No se pudo cargar la lista: ${err.message}`;
    }
}

async function showChunks(doc) {
    el.chunksCard.hidden = false;
    el.chunksTitle.textContent = `Fragmentos · ${doc.filename}`;
    el.chunksList.replaceChildren(make('li', { className: 'muted', text: 'Cargando…' }));
    el.chunksCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
    try {
        const chunks = await api.getChunks(doc.id);
        el.chunksList.replaceChildren(
            ...chunks.map((c) =>
                make('li', { className: 'chunk' }, [
                    make('div', { className: 'chunk__meta muted small', text: `#${c.chunk_index} · página ${c.page} · ${c.char_count} caracteres` }),
                    make('p', { text: c.text }),
                ])
            )
        );
    } catch (err) {
        el.chunksList.replaceChildren(make('li', { className: 'status--error', text: err.message }));
    }
}

el.closeChunksBtn.addEventListener('click', () => { el.chunksCard.hidden = true; });

// ---------- búsqueda semántica ----------
function vectorDetails(label, vector) {
    const preview = vector.slice(0, 6).map((v) => v.toFixed(4)).join(', ');
    return make('details', { className: 'vector' }, [
        make('summary', { text: `${label} · ${vector.length} dims · [${preview}, …]` }),
        make('pre', { text: JSON.stringify(vector.map((v) => Number(v.toFixed(6)))) }),
    ]);
}

function renderHits(data) {
    el.queryVector.replaceChildren(
        ...(data.query_embedding ? [vectorDetails('Vector de la pregunta', data.query_embedding)] : [])
    );
    el.searchResults.replaceChildren(
        ...data.results.map((hit) => {
            const pct = Math.max(0, Math.min(1, hit.similarity)) * 100;
            return make('li', { className: 'hit' }, [
                make('div', { className: 'hit__head' }, [
                    make('span', { className: 'hit__rank', text: `#${hit.rank}` }),
                    make('span', { className: 'hit__source', text: `${hit.filename} · página ${hit.page} · fragmento ${hit.chunk_index}` }),
                    make('span', { className: 'hit__score', text: hit.similarity.toFixed(3), attrs: { title: `Similitud coseno (distancia ${hit.distance.toFixed(3)})` } }),
                ]),
                make('div', { className: 'meter', attrs: { 'aria-hidden': 'true' } }, [
                    make('div', { className: 'meter__fill', attrs: { style: `width:${pct.toFixed(1)}%` } }),
                ]),
                make('p', { text: hit.text }),
                ...(hit.embedding ? [vectorDetails('Vector del fragmento', hit.embedding)] : []),
            ]);
        })
    );
}

el.searchForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = el.searchInput.value.trim();
    if (!q) return;
    el.searchBtn.disabled = true;
    el.searchStatus.className = 'status status--busy';
    el.searchStatus.textContent = 'Vectorizando la pregunta y buscando…';
    try {
        const data = await api.search(q, Number(el.searchK.value), el.searchVectors.checked);
        el.searchStatus.className = 'status';
        el.searchStatus.textContent = data.results.length
            ? `${data.results.length} fragmento(s) más similares · vectorizar ${Math.round(data.embed_ms)} ms · total ${Math.round(data.total_ms)} ms`
            : 'No hay fragmentos vectorizados todavía: carga algún PDF primero.';
        renderHits(data);
    } catch (err) {
        el.searchStatus.className = 'status status--error';
        el.searchStatus.textContent = `Error: ${err.message}`;
        el.queryVector.replaceChildren();
        el.searchResults.replaceChildren();
    } finally {
        el.searchBtn.disabled = false;
    }
});

// Enter busca; Shift+Enter hace salto de línea
el.searchInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        el.searchForm.requestSubmit();
    }
});
el.refreshBtn.addEventListener('click', () => { loadDocuments(); checkHealth(); });

// ---------- inicio ----------
renderSelected();
checkHealth();
loadDocuments();
