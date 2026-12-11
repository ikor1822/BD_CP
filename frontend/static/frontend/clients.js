let clientsPage = 1;
const clientsPageSize = 10;

let clientsData = [];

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
        const message = error.detail || error.message || JSON.stringify(error);
        throw new Error(message);
    }

    return response.status === 204 ? null : response.json();
}

async function loadClients() {
    const search = document.getElementById("client-search").value;
    const body = document.getElementById("clients-table-body");
    const message = document.getElementById("clients-message");

    try {
        const params = new URLSearchParams({ page: clientsPage, page_size: clientsPageSize });
        if (search) params.set("search", search);

        const data = await api(`/api/clients/?${params}`);
        clientsData = data.results ?? data;

        body.innerHTML = clientsData.length
            ? clientsData.map(client => `
                <tr>
                    <td>${client.id}</td>
                    <td>${client.full_name}</td>
                    <td>${client.phone}</td>
                    <td>${client.email || "—"}</td>
                    <td>${client.created_at
                        ? new Date(client.created_at).toLocaleDateString("ru-RU")
                        : "—"}</td>
                    <td>
                        <button class="btn btn-sm btn-outline-primary"
                            onclick="editClient(${client.id})">Изменить</button>
                        <button class="btn btn-sm btn-outline-danger"
                            onclick="deleteClient(${client.id})">Удалить</button>
                    </td>
                </tr>
            `).join("")
            : '<tr><td colspan="6">Клиенты не найдены</td></tr>';

        message.textContent =
            `Найдено клиентов: ${data.count ?? clientsData.length}`;
        window.tablePagination("clients-pagination", {...data, page: clientsPage, page_size: clientsPageSize}, value => { clientsPage = value; loadClients(); });
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить клиентов.";
    }
}

function showForm(client = null) {
    const form = document.getElementById("client-form");
    form.hidden = false;

    document.getElementById("client-id").value = client?.id || "";
    document.getElementById("client-name").value = client?.full_name || "";
    document.getElementById("client-phone").value = client?.phone || "";
    document.getElementById("client-email").value = client?.email || "";
}

function editClient(id) {
    const client = clientsData.find(item => item.id === id);
    if (client) showForm(client);
}

async function deleteClient(id) {
    if (!(await window.showAppConfirm("Удалить клиента?"))) return;

    try {
        await api(`/api/clients/${id}/`, "DELETE");
        await loadClients();
        document.getElementById("clients-message").textContent =
            "Клиент удалён.";
    } catch (error) {
        window.showAppMessage(error.message || "Не удалось удалить клиента.");
        console.error(error);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("client-form");

    document.getElementById("client-search")
        .addEventListener("input", () => { clientsPage = 1; loadClients(); });

    document.getElementById("add-client")
        .addEventListener("click", () => showForm());

    document.getElementById("cancel-client")
        .addEventListener("click", () => {
            form.hidden = true;
            form.reset();
        });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const id = document.getElementById("client-id").value;
        const data = {
            full_name: document.getElementById("client-name").value,
            phone: document.getElementById("client-phone").value,
            email: document.getElementById("client-email").value || null
        };

        try {
            await api(
                id ? `/api/clients/${id}/` : "/api/clients/",
                id ? "PUT" : "POST",
                data
            );

            form.hidden = true;
            form.reset();
            await loadClients();

            document.getElementById("clients-message").textContent =
                id ? "Данные клиента обновлены." : "Клиент добавлен.";
        } catch (error) {
            window.showAppMessage("Не удалось сохранить клиента. Проверьте введённые данные.");
            console.error(error);
        }
    });

    loadClients();
});
