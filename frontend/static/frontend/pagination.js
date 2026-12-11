(function () {
    const PAGE_SIZE = 10;
    window.tablePagination = function (containerId, data, onPage) {
        const container = document.getElementById(containerId);
        if (!container) return;
        const count = Number(data?.count ?? 0);
        const page = Number(data?.page ?? new URL(data?.next || data?.previous || window.location.href).searchParams.get('page') ?? 1) || 1;
        const size = Number(data?.page_size ?? PAGE_SIZE) || PAGE_SIZE;
        const pages = Math.max(1, Math.ceil(count / size));
        if (count === 0) { container.innerHTML = ''; return; }
        const start = (page - 1) * size + 1;
        const end = Math.min(page * size, count);
        const button = (label, target, disabled, active = false) => `<button type="button" class="pagination-button ${active ? 'active' : ''}" data-page="${target}" ${disabled ? 'disabled' : ''}>${label}</button>`;
        let html = `<div class="pagination-info">Показано ${start}–${end} из ${count}</div><div class="pagination-controls">`;
        html += button('‹', page - 1, page <= 1);
        const from = Math.max(1, page - 2), to = Math.min(pages, page + 2);
        if (from > 1) html += button('1', 1, false, page === 1) + (from > 2 ? '<span>…</span>' : '');
        for (let p = from; p <= to; p++) html += button(String(p), p, false, p === page);
        if (to < pages) html += (to < pages - 1 ? '<span>…</span>' : '') + button(String(pages), pages, false, page === pages);
        html += button('›', page + 1, page >= pages) + '</div>';
        container.innerHTML = html;
        container.querySelectorAll('button[data-page]').forEach(btn => btn.addEventListener('click', () => onPage(Number(btn.dataset.page))));
    };
})();

window.paginateArray = function (containerId, items, page, onPage, pageSize = 10) {
    const count = items.length;
    const pages = Math.max(1, Math.ceil(count / pageSize));
    const safePage = Math.min(Math.max(page, 1), pages);
    const start = (safePage - 1) * pageSize;
    window.tablePagination(containerId, {count, page: safePage, page_size: pageSize}, onPage);
    return items.slice(start, start + pageSize);
};
