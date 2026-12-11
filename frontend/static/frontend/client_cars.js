let clientCarsPage = 1;
const clientCarsPageSize = 10;
let editingCarId = null;

async function api(url, method = "GET", data = null) {
    const options = {
        method,
        headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": document.cookie.match(/csrftoken=([^;]+)/)?.[1] || ""
        }
    };
    if (data) options.body = JSON.stringify(data);
    const response = await fetch(url, options);
    if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || Object.values(error).flat().join(" ") || `Ошибка HTTP ${response.status}`);
    }
    return response.status === 204 ? null : response.json();
}

function carFormData() {
    return {
        brand: document.getElementById("car-brand").value.trim(),
        model: document.getElementById("car-model").value.trim(),
        license_plate: document.getElementById("car-plate").value.trim(),
        vin: document.getElementById("car-vin").value.trim(),
        year: Number(document.getElementById("car-year").value),
        mileage: Number(document.getElementById("car-mileage").value)
    };
}

function resetCarForm() {
    const form = document.getElementById("car-form");
    editingCarId = null;
    form.reset();
    form.hidden = true;
    form.querySelector('[type="submit"]').textContent = "Сохранить";
}

async function loadCars() {
    const body = document.getElementById("cars-table-body");
    const message = document.getElementById("cars-message");
    try {
        const data = await api(`/api/cars/?page=${clientCarsPage}&page_size=${clientCarsPageSize}`);
        const cars = data.results ?? data;
        body.innerHTML = cars.length ? cars.map(car => `
            <tr>
                <td>${car.brand} ${car.model}</td>
                <td>${car.license_plate}</td>
                <td>${car.vin}</td>
                <td>${car.year}</td>
                <td>${Number(car.mileage).toLocaleString("ru-RU")} км</td>
                <td class="text-nowrap">
                    <button class="btn btn-secondary btn-sm me-1" type="button" data-edit-car="${car.id}">Изменить</button>
                    <button class="btn btn-danger btn-sm" type="button" data-delete-car="${car.id}">Удалить</button>
                </td>
            </tr>
        `).join("") : '<tr><td colspan="6">У вас пока нет автомобилей</td></tr>';

        body.querySelectorAll("[data-edit-car]").forEach(button => {
            button.addEventListener("click", () => {
                const car = cars.find(item => String(item.id) === button.dataset.editCar);
                if (!car) return;
                editingCarId = car.id;
                document.getElementById("car-brand").value = car.brand;
                document.getElementById("car-model").value = car.model;
                document.getElementById("car-plate").value = car.license_plate;
                document.getElementById("car-vin").value = car.vin;
                document.getElementById("car-year").value = car.year;
                document.getElementById("car-mileage").value = car.mileage;
                document.getElementById("car-form").hidden = false;
                document.querySelector('#car-form [type="submit"]').textContent = "Сохранить изменения";
                document.getElementById("car-form").scrollIntoView({behavior: "smooth", block: "center"});
            });
        });

        body.querySelectorAll("[data-delete-car]").forEach(button => {
            button.addEventListener("click", async () => {
                if (!await window.showAppConfirm("Удалить этот автомобиль? Автомобиль, связанный хотя бы с одним заказом, удалить нельзя.")) return;
                try {
                    await api(`/api/cars/${button.dataset.deleteCar}/`, "DELETE");
                    await loadCars();
                    message.textContent = "Автомобиль удалён.";
                } catch (error) {
                    window.showAppMessage(error.message || "Не удалось удалить автомобиль.");
                }
            });
        });

        message.textContent = `Всего автомобилей: ${data.count ?? cars.length}`;
        window.tablePagination("cars-pagination", {...data, page: clientCarsPage, page_size: clientCarsPageSize}, value => { clientCarsPage = value; loadCars(); });
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить автомобили.";
    }
}

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("car-form");
    document.getElementById("add-car").addEventListener("click", () => {
        editingCarId = null;
        form.reset();
        form.querySelector('[type="submit"]').textContent = "Сохранить";
        form.hidden = false;
    });
    document.getElementById("cancel-car").addEventListener("click", resetCarForm);

    form.addEventListener("submit", async event => {
        event.preventDefault();
        const isEditing = editingCarId !== null;
        try {
            await api(isEditing ? `/api/cars/${editingCarId}/` : "/api/cars/", isEditing ? "PATCH" : "POST", carFormData());
            resetCarForm();
            await loadCars();
            document.getElementById("cars-message").textContent = isEditing ? "Данные автомобиля обновлены." : "Автомобиль успешно добавлен.";
        } catch (error) {
            console.error(error);
            window.showAppMessage(error.message || "Не удалось сохранить автомобиль. Проверьте введённые данные.");
        }
    });
    loadCars();
});
