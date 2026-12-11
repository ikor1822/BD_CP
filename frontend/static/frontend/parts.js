let partsPage = 1;
const partsPageSize = 10;

let partsData = [];

function csrfToken() {
    return document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "";
}

async function api(url, method = "GET", data = null) {
    const options = {
        method,
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken()
        }
    };

    if (data) options.body = JSON.stringify(data);

    const response = await fetch(url, options);

    if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(JSON.stringify(error));
    }

    return response.status === 204 ? null : response.json();
}

async function loadParts() {
    const search = document.getElementById("part-search").value;
    const body = document.getElementById("parts-table-body");
    const message = document.getElementById("parts-message");

    try {
        const params = new URLSearchParams({ page: partsPage, page_size: partsPageSize });
        if (search) params.set("search", search);

        const data = await api(`/api/parts/?${params}`);
        partsData = data.results ?? data;

        body.innerHTML = partsData.length
            ? partsData.map(part => `
                <tr style="${part.stock_qty <= part.min_stock_qty
                    ? "background-color: #fff0f0;" : ""}">
                    <td>${part.id}</td>
                    <td>${part.sku}</td>
                    <td>${part.name}</td>
                    <td>${part.manufacturer}</td>
                    <td>${Number(part.purchase_price).toLocaleString("ru-RU")} ₽</td>
                    <td>${Number(part.sale_price).toLocaleString("ru-RU")} ₽</td>
                    <td>
                        ${part.stock_qty}
                        ${part.stock_qty <= part.min_stock_qty
                            ? '<span style="color:#dc3545">Мало!</span>' : ""}
                    </td>
                    <td>${part.min_stock_qty}</td>
                    <td>
                        <button class="btn btn-sm btn-outline-primary"
                            onclick="editPart(${part.id})">Изменить</button>
                        <button class="btn btn-sm btn-outline-danger"
                            onclick="deletePart(${part.id})">Удалить</button>
                    </td>
                </tr>
            `).join("")
            : '<tr><td colspan="9">Запчасти не найдены</td></tr>';

        message.textContent =
            `Найдено запчастей: ${data.count ?? partsData.length}`;
        window.tablePagination("parts-pagination", {...data, page: partsPage, page_size: partsPageSize}, value => { partsPage = value; loadParts(); });
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить запчасти.";
        body.innerHTML =
            '<tr><td colspan="9">Ошибка загрузки данных</td></tr>';
    }
}

function showForm(part = null) {
    document.getElementById("part-form").hidden = false;
    document.getElementById("part-id").value = part?.id || "";
    document.getElementById("part-sku").value = part?.sku || "";
    document.getElementById("part-name").value = part?.name || "";
    document.getElementById("part-manufacturer").value =
        part?.manufacturer || "";
    document.getElementById("part-purchase").value =
        part?.purchase_price ?? "";
    document.getElementById("part-sale").value =
        part?.sale_price ?? "";
    document.getElementById("part-stock").value =
        part?.stock_qty ?? "";
    document.getElementById("part-min-stock").value =
        part?.min_stock_qty ?? "";
}

function editPart(id) {
    const part = partsData.find(item => item.id === id);
    if (part) showForm(part);
}

async function deletePart(id) {
    if (!(await window.showAppConfirm("Удалить запчасть?"))) return;

    try {
        await api(`/api/parts/${id}/`, "DELETE");
        await loadParts();
        document.getElementById("parts-message").textContent =
            "Запчасть удалена.";
    } catch (error) {
        window.showAppMessage("Не удалось удалить запчасть. Возможно, она используется в заказах.");
        console.error(error);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("part-form");

    document.getElementById("part-search")
        .addEventListener("input", () => { partsPage = 1; loadParts(); });

    document.getElementById("add-part")
        .addEventListener("click", () => showForm());

    document.getElementById("cancel-part")
        .addEventListener("click", () => {
            form.hidden = true;
            form.reset();
        });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const id = document.getElementById("part-id").value;

        const data = {
            sku: document.getElementById("part-sku").value,
            name: document.getElementById("part-name").value,
            manufacturer: document.getElementById("part-manufacturer").value,
            purchase_price: Number(document.getElementById("part-purchase").value),
            sale_price: Number(document.getElementById("part-sale").value),
            stock_qty: Number(document.getElementById("part-stock").value),
            min_stock_qty: Number(document.getElementById("part-min-stock").value)
        };

        try {
            await api(
                id ? `/api/parts/${id}/` : "/api/parts/",
                id ? "PUT" : "POST",
                data
            );

            form.hidden = true;
            form.reset();

            await loadParts();

            document.getElementById("parts-message").textContent =
                id ? "Запчасть обновлена." : "Запчасть добавлена.";
        } catch (error) {
            window.showAppMessage("Не удалось сохранить запчасть. Проверьте артикул, цены и количество.");
            console.error(error);
        }
    });

    loadParts();
});
