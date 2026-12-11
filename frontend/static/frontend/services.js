let servicesPage = 1;
const servicesPageSize = 10;

let servicesData = [];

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

async function loadServices() {
    const search = document.getElementById("service-search").value;
    const body = document.getElementById("services-table-body");
    const message = document.getElementById("services-message");

    try {
        const params = new URLSearchParams({ page: servicesPage, page_size: servicesPageSize });
        if (search) params.set("search", search);

        const data = await api(`/api/services/?${params}`);
        servicesData = data.results ?? data;

        body.innerHTML = servicesData.length
            ? servicesData.map(service => `
                <tr>
                    <td>${service.id}</td>
                    <td>${service.name}</td>
                    <td>${service.category}</td>
                    <td>${Number(service.base_price).toLocaleString("ru-RU")} ₽</td>
                    <td>
                        <button class="btn btn-sm btn-outline-primary"
                            onclick="editService(${service.id})">Изменить</button>
                        <button class="btn btn-sm btn-outline-danger"
                            onclick="deleteService(${service.id})">Удалить</button>
                    </td>
                </tr>
            `).join("")
            : '<tr><td colspan="5">Услуги не найдены</td></tr>';

        message.textContent =
            `Найдено услуг: ${data.count ?? servicesData.length}`;
        window.tablePagination("services-pagination", {...data, page: servicesPage, page_size: servicesPageSize}, value => { servicesPage = value; loadServices(); });
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить услуги.";
        body.innerHTML =
            '<tr><td colspan="6">Ошибка загрузки данных</td></tr>';
    }
}

function showForm(service = null) {
    document.getElementById("service-form").hidden = false;
    document.getElementById("service-id").value = service?.id || "";
    document.getElementById("service-name").value = service?.name || "";
    document.getElementById("service-category").value = service?.category || "";
    document.getElementById("service-price").value = service?.base_price || "";
}

function editService(id) {
    const service = servicesData.find(item => item.id === id);
    if (service) showForm(service);
}

async function deleteService(id) {
    if (!(await window.showAppConfirm("Удалить услугу?"))) return;

    try {
        await api(`/api/services/${id}/`, "DELETE");
        await loadServices();
        document.getElementById("services-message").textContent =
            "Услуга удалена.";
    } catch (error) {
        window.showAppMessage("Не удалось удалить услугу. Возможно, она используется в заказах.");
        console.error(error);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("service-form");

    document.getElementById("service-search")
        .addEventListener("input", () => { servicesPage = 1; loadServices(); });

    document.getElementById("add-service")
        .addEventListener("click", () => showForm());

    document.getElementById("cancel-service")
        .addEventListener("click", () => {
            form.hidden = true;
            form.reset();
        });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const id = document.getElementById("service-id").value;

        const data = {
            name: document.getElementById("service-name").value,
            category: document.getElementById("service-category").value,
            base_price: Number(document.getElementById("service-price").value)
        };

        try {
            await api(
                id ? `/api/services/${id}/` : "/api/services/",
                id ? "PUT" : "POST",
                data
            );

            form.hidden = true;
            form.reset();

            await loadServices();

            document.getElementById("services-message").textContent =
                id ? "Услуга обновлена." : "Услуга добавлена.";
        } catch (error) {
            window.showAppMessage("Не удалось сохранить услугу. Проверьте введённые данные.");
            console.error(error);
        }
    });

    loadServices();
});
