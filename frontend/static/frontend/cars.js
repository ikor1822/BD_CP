let carsPage = 1;
const carsPageSize = 10;

let carsData = [];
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
        throw new Error(JSON.stringify(error));
    }

    return response.status === 204 ? null : response.json();
}

async function loadClients() {
    const data = await api("/api/clients/?page_size=100");
    clientsData = data.results ?? data;

    document.getElementById("car-client").innerHTML =
        '<option value="">Выберите владельца</option>' +
        clientsData.map(client => `
            <option value="${client.id}">
                ${client.full_name}
            </option>
        `).join("");
}

async function loadCars() {
    const search = document.getElementById("car-search").value;
    const body = document.getElementById("cars-table-body");
    const message = document.getElementById("cars-message");

    try {
        const params = new URLSearchParams({ page: carsPage, page_size: carsPageSize });
        if (search) params.set("search", search);

        const data = await api(`/api/cars/?${params}`);
        carsData = data.results ?? data;

        body.innerHTML = carsData.length
            ? carsData.map(car => {
                const clientId = car.client?.id ?? car.client;
                const client = clientsData.find(c => c.id === clientId);

                return `
                    <tr>
                        <td>${car.id}</td>
                        <td>${client?.full_name || "Неизвестно"}</td>
                        <td>${car.brand} ${car.model}</td>
                        <td>${car.license_plate}</td>
                        <td>${car.vin}</td>
                        <td>${car.year}</td>
                        <td>${Number(car.mileage).toLocaleString("ru-RU")} км</td>
                        <td>
                            <button class="btn btn-sm btn-outline-primary"
                                onclick="editCar(${car.id})">Изменить</button>
                            <button class="btn btn-sm btn-outline-danger"
                                onclick="deleteCar(${car.id})">Удалить</button>
                        </td>
                    </tr>
                `;
            }).join("")
            : '<tr><td colspan="8">Автомобили не найдены</td></tr>';

        message.textContent =
            `Найдено автомобилей: ${data.count ?? carsData.length}`;
        window.tablePagination("cars-pagination", {...data, page: carsPage, page_size: carsPageSize}, value => { carsPage = value; loadCars(); });
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить автомобили.";
        body.innerHTML =
            '<tr><td colspan="8">Ошибка загрузки данных</td></tr>';
    }
}

function showForm(car = null) {
    document.getElementById("car-form").hidden = false;

    document.getElementById("car-id").value = car?.id || "";
    document.getElementById("car-client").value =
        car ? (car.client?.id ?? car.client) : "";
    document.getElementById("car-brand").value = car?.brand || "";
    document.getElementById("car-model").value = car?.model || "";
    document.getElementById("car-plate").value = car?.license_plate || "";
    document.getElementById("car-vin").value = car?.vin || "";
    document.getElementById("car-year").value = car?.year || "";
    document.getElementById("car-mileage").value = car?.mileage ?? "";
}

function editCar(id) {
    const car = carsData.find(item => item.id === id);
    if (car) showForm(car);
}

async function deleteCar(id) {
    if (!(await window.showAppConfirm("Удалить автомобиль?"))) return;

    try {
        await api(`/api/cars/${id}/`, "DELETE");
        await loadCars();

        document.getElementById("cars-message").textContent =
            "Автомобиль удалён.";
    } catch (error) {
        window.showAppMessage("Не удалось удалить автомобиль. Возможно, с ним связаны заказы.");
        console.error(error);
    }
}

document.addEventListener("DOMContentLoaded", async () => {
    const form = document.getElementById("car-form");

    document.getElementById("car-search")
        .addEventListener("input", () => { carsPage = 1; loadCars(); });

    document.getElementById("add-car")
        .addEventListener("click", () => showForm());

    document.getElementById("cancel-car")
        .addEventListener("click", () => {
            form.hidden = true;
            form.reset();
        });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const id = document.getElementById("car-id").value;

        const data = {
            client: Number(document.getElementById("car-client").value),
            brand: document.getElementById("car-brand").value,
            model: document.getElementById("car-model").value,
            license_plate: document.getElementById("car-plate").value,
            vin: document.getElementById("car-vin").value,
            year: Number(document.getElementById("car-year").value),
            mileage: Number(document.getElementById("car-mileage").value)
        };

        try {
            await api(
                id ? `/api/cars/${id}/` : "/api/cars/",
                id ? "PUT" : "POST",
                data
            );

            form.hidden = true;
            form.reset();

            await loadCars();

            document.getElementById("cars-message").textContent =
                id ? "Автомобиль обновлён." : "Автомобиль добавлен.";
        } catch (error) {
            window.showAppMessage("Не удалось сохранить автомобиль. Проверьте VIN, госномер и данные владельца.");
            console.error(error);
        }
    });

    try {
        await loadClients();
        await loadCars();
    } catch (error) {
        console.error(error);
        document.getElementById("cars-message").textContent =
            "Не удалось загрузить данные.";
    }
});
