let myOrdersPage = 1;
const myOrdersPageSize = 10;

async function loadMyOrders() {
    const container = document.getElementById("my-orders");

    try {
        const response = await fetch(`/api/my-orders/?page=${myOrdersPage}&page_size=${myOrdersPageSize}`);

        if (!response.ok) {
            throw new Error("Не удалось загрузить заказы");
        }

        const data = await response.json();
        const orders = data.results ?? data;

        if (orders.length === 0) {
            container.textContent = "У вас пока нет заказов.";
            return;
        }

        const statuses = {
            new: "Новый",
            diagnostics: "Диагностика",
            in_progress: "В работе",
            ready: "Готов к выдаче",
            closed: "Закрыт",
            cancelled: "Отменён"
        };

        container.innerHTML = orders.map(order => `
            <div class="card p-3 mb-3">
                <h5>Заказ №${order.id}</h5>
                <p>Автомобиль: ${order.car} (${order.license_plate})</p>
                <p>Дата: ${new Date(order.scheduled_start).toLocaleString("ru-RU")}</p>
                <p>Услуги: ${order.services.map(s => s.name).join(", ")}</p>
                <p>Стоимость: ${order.total} ₽</p>
                <p>Оплачено: ${order.paid_total} ₽</p>
                <p>К оплате: ${order.debt} ₽</p>
                <strong>Статус: ${statuses[order.status] || order.status}</strong>

                ${order.status === "new" ? `
                    <button
                        class="btn btn-danger btn-sm mt-3"
                        onclick="cancelOrder(${order.id})">
                        Отменить заказ
                    </button>
                ` : ""}
            </div>
        `).join("");
        window.tablePagination("my-orders-pagination", {...data, page: myOrdersPage, page_size: myOrdersPageSize}, value => { myOrdersPage=value; loadMyOrders(); });

    } catch (error) {
        container.textContent = error.message;
    }
}

async function cancelOrder(orderId) {
    if (!(await window.showAppConfirm("Вы действительно хотите отменить заказ?"))) { return; }

    try {
        const response = await fetch(
            `/api/orders/${orderId}/cancel/`,
            {
                method: "POST",
                headers: {
                    "X-CSRFToken": getCookie("csrftoken")
                }
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || data.order || "Не удалось отменить заказ"
            );
        }

        window.showAppMessage("Заказ успешно отменён.");
        await loadMyOrders();

    } catch (error) {
        window.showAppMessage(error.message);
    }
}

function getCookie(name) {
    const cookies = document.cookie.split(";");

    for (const cookie of cookies) {
        const [key, value] = cookie.trim().split("=");

        if (key === name) {
            return decodeURIComponent(value);
        }
    }

    return null;
}

document.addEventListener("DOMContentLoaded", loadMyOrders);
