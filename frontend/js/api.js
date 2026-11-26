// La dirección del backend la escribe start.ps1 en js/config.js
export const API_BASE = (window.APP_CONFIG && window.APP_CONFIG.apiBase) || 'http://127.0.0.1:8000/api';

async function request(path, options = {}) {
    const res = await fetch(`${API_BASE}${path}`, options);
    const body = await res.json().catch(() => null);
    if (!res.ok) {
        const detail = body && body.detail ? body.detail : `HTTP ${res.status}`;
        throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    }
    return body;
}

export const api = {
    healthDb: () => request('/health/db'),

    uploadDocuments(files) {
        const form = new FormData();
        for (const f of files) form.append('files', f, f.name);
        return request('/documents/upload', { method: 'POST', body: form });
    },

    listDocuments: () => request('/documents'),

    search: (q, k = 5, includeEmbeddings = false) =>
        request(`/search?${new URLSearchParams({ q, k, include_embeddings: includeEmbeddings })}`),

    getChunks: (id, includeEmbeddings = false) =>
        request(`/documents/${id}/chunks?include_embeddings=${includeEmbeddings}`),
};
