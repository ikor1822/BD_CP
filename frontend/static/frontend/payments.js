let paymentsPage = 1;
const paymentsPageSize = 10;

let paymentsData = [];
let ordersData = [];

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

function methodName(method) {
    return {
        cash: "Наличные",
        card: "Карта",
        transfer: "Перевод"
    }[method] || method;
}

function statusName(status) {
    return {
        paid: "Оплачено",
        pending: "Ожидает оплаты",
        refunded: "Возвращено"
    }[status] || status;
}

async function loadOrders() {
    const data = await api("/api/orders/?page_size=100");
    ordersData = data.results ?? data;

    document.getElementById("payment-order").innerHTML =
        '<option value="">Выберите заказ</option>' +
        ordersData
            .filter(order => !["closed", "cancelled"].includes(order.status))
            .map(order => `
                <option value="${order.id}">Заказ №${order.id}</option>
            `).join("");
}

async function loadPayments() {
    const search = document.getElementById("payment-search").value
        .trim();
    const status = document.getElementById("payment-status").value;
    const body = document.getElementById("payments-table-body");
    const message = document.getElementById("payments-message");

    try {
        const params = new URLSearchParams({page: paymentsPage, page_size: paymentsPageSize});
        if (search) params.set("search", search);
        if (status) params.set("status", status);
        const data = await api(`/api/payments/?${params}`);
        paymentsData = data.results ?? data;
        const filtered = paymentsData;

        body.innerHTML = filtered.length
            ? filtered.map(payment => {
                const orderId = payment.order?.id ?? payment.order;

                return `
                    <tr>
                        <td>${payment.id}</td>
                        <td>№${orderId}</td>
                        <td>${Number(payment.amount).toLocaleString("ru-RU")} ₽</td>
                        <td>${methodName(payment.method)}</td>
                        <td>${statusName(payment.status)}</td>
                        <td>${payment.paid_at
                            ? new Date(payment.paid_at).toLocaleString("ru-RU")
                            : "—"}</td>
                    </tr>
                `;
            }).join("")
            : '<tr><td colspan="6">Платежи не найдены</td></tr>';

        message.textContent = `Найдено платежей: ${data.count ?? filtered.length}`;
        window.tablePagination("payments-pagination", {...data, page: paymentsPage, page_size: paymentsPageSize}, value => { paymentsPage=value; loadPayments(); });
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить платежи.";
        body.innerHTML =
            '<tr><td colspan="6">Ошибка загрузки данных</td></tr>';
    }
}

document.addEventListener("DOMContentLoaded", async () => {
    const form = document.getElementById("payment-form");

    document.getElementById("payment-search")
        .addEventListener("input", () => { paymentsPage=1; loadPayments(); });

    document.getElementById("payment-status")
        .addEventListener("change", () => { paymentsPage=1; loadPayments(); });

    document.getElementById("add-payment")
        .addEventListener("click", () => {
            form.hidden = false;
        });

    document.getElementById("cancel-payment")
        .addEventListener("click", () => {
            form.hidden = true;
            form.reset();
        });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const data = {
            order: Number(document.getElementById("payment-order").value),
            amount: Number(document.getElementById("payment-amount").value),
            method: document.getElementById("payment-method").value
        };

        try {
            await api("/api/payments/", "POST", data);

            form.hidden = true;
            form.reset();

            await loadPayments();

            document.getElementById("payments-message").textContent =
                "Оплата успешно зарегистрирована.";
        } catch (error) {
            window.showAppMessage(
                "Не удалось провести оплату. Возможно, сумма превышает остаток долга."
            );
            console.error(error);
        }
    });

    try {
        await loadOrders();
        await loadPayments();
    } catch (error) {
        console.error(error);
        document.getElementById("payments-message").textContent =
            "Не удалось загрузить данные.";
    }
});
