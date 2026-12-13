const analyticsPages = {};
function analyticsPage(key, items) {
 const page = analyticsPages[key] || 1;
 return window.paginateArray(`${key}-analytics-pagination`, items, page, value => {
     analyticsPages[key] = value;
     renderAnalyticsTable(key, items);
 }, 5);
}
function renderAnalyticsTable(key, items) {
 const renderers = {clients: renderClients, categories: renderCategories, orders: renderOrders, daily: renderDaily, monthly: renderMonthlyRevenue, abc: renderABC, mechanics: renderMechanics, unused_parts: renderUnusedParts, orders_with_debt: renderOrdersWithDebt, parts_above_average: renderPartsAboveAverage};
 renderers[key](items);
}

async function loadAnalytics() {
    const message = document.getElementById("analytics-message");

    try {
        const response = await fetch("/api/analytics/overview/");

        if (!response.ok) {
            throw new Error(`Ошибка API: ${response.status}`);
        }

        const data = await response.json();

        renderClients(data.clients);
        renderCategories(data.categories);
        renderOrders(data.orders);
        renderDaily(data.daily);
        renderMonthlyRevenue(data.monthly_revenue);
        renderABC(data.abc_clients);
        renderUnusedParts(data.unused_parts || []);
        renderOrdersWithDebt(data.orders_with_debt || []);
        renderPartsAboveAverage(data.parts_above_average || []);

        message.textContent = "Аналитические данные успешно загружены.";
    } catch (error) {
        console.error(error);
        message.textContent = "Не удалось загрузить аналитику.";
    }
}

function formatMoney(value) {
    return Number(value || 0).toLocaleString("ru-RU", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }) + " ₽";
}

function formatDate(value) {
    if (!value) return "—";

    return new Date(value).toLocaleDateString("ru-RU");
}

function renderClients(clients, alreadyPaged = false) {
    if (!alreadyPaged) clients = analyticsPage("clients", clients);
    const body = document.getElementById("clients-analytics");

    if (!clients.length) {
        body.innerHTML = '<tr><td colspan="6">Нет данных</td></tr>';
        return;
    }

    body.innerHTML = clients.map(client => `
        <tr>
            <td>${client.full_name}</td>
            <td>${client.phone}</td>
            <td>${client.cars_count}</td>
            <td>${client.orders_count}</td>
            <td>${formatMoney(client.total_spent)}</td>
            <td>${formatMoney(client.total_debt)}</td>
        </tr>
    `).join("");
}

function renderCategories(categories, alreadyPaged = false) {
    if (!alreadyPaged) categories = analyticsPage("categories", categories);
    const body = document.getElementById("categories-analytics");

    if (!categories.length) {
        body.innerHTML = '<tr><td colspan="4">Нет данных</td></tr>';
        return;
    }

    body.innerHTML = categories.map(category => `
        <tr>
            <td>${category.category}</td>
            <td>${category.positions_count}</td>
            <td>${category.total_units}</td>
            <td>${formatMoney(category.category_revenue)}</td>
        </tr>
    `).join("");
}

function renderOrders(orders, alreadyPaged = false) {
    if (!alreadyPaged) orders = analyticsPage("orders", orders);
    const body = document.getElementById("orders-analytics");

    const statuses = {
        new: "Новый",
        diagnostics: "Диагностика",
        in_progress: "В работе",
        ready: "Готов",
        closed: "Закрыт",
        cancelled: "Отменён"
    };

    if (!orders.length) {
        body.innerHTML = '<tr><td colspan="5">Нет данных</td></tr>';
        return;
    }

    body.innerHTML = orders.map(order => `
        <tr>
            <td>${order.cost_rank}</td>
            <td>№ ${order.order_id}</td>
            <td>${statuses[order.order_status] || order.order_status}</td>
            <td>${formatMoney(order.order_total)}</td>
            <td>${Number(order.share_pct).toLocaleString("ru-RU")} %</td>
        </tr>
    `).join("");
}

function renderDaily(daily, alreadyPaged = false) {
    if (!alreadyPaged) daily = analyticsPage("daily", daily);
    const body = document.getElementById("daily-analytics");

    if (!daily.length) {
        body.innerHTML = '<tr><td colspan="7">Нет данных</td></tr>';
        return;
    }

    body.innerHTML = daily.map(day => `
        <tr>
            <td>${formatDate(day.report_date)}</td>
            <td>${day.orders_created}</td>
            <td>${formatMoney(day.billed_amount)}</td>
            <td>${formatMoney(day.collected_amount)}</td>
            <td>${formatMoney(day.day_gap)}</td>
            <td>${formatMoney(day.delta_vs_prev_day)}</td>
            <td>${formatMoney(day.running_collected_total)}</td>
        </tr>
    `).join("");
}

function renderMonthlyRevenue(items, alreadyPaged = false) {
    if (!alreadyPaged) items = analyticsPage("monthly", items || []);
    const body = document.getElementById("monthly-revenue-analytics");
    if (!items || !items.length) {
        body.innerHTML = '<tr><td colspan="4">Нет данных</td></tr>';
        return;
    }
    body.innerHTML = items.map(item => `
        <tr>
            <td>${new Date(`${item.revenue_month}T00:00:00`).toLocaleDateString("ru-RU", {month: "long", year: "numeric"})}</td>
            <td>${item.payments_count}</td>
            <td>${item.orders_count}</td>
            <td>${formatMoney(item.monthly_revenue)}</td>
        </tr>
    `).join("");
}

function renderABC(clients, alreadyPaged = false) {
    if (!alreadyPaged) clients = analyticsPage("abc", clients);
    const body = document.getElementById("abc-analytics");

    if (!clients.length) {
        body.innerHTML = '<tr><td colspan="7">Нет данных</td></tr>';
        return;
    }

    body.innerHTML = clients.map(client => `
        <tr>
            <td>${client.full_name}</td>
            <td>${client.orders_count}</td>
            <td>${formatMoney(client.total_billed)}</td>
            <td>${formatMoney(client.total_paid)}</td>
            <td>${formatMoney(client.total_due)}</td>
            <td>${client.spend_rank}</td>
            <td>${client.client_segment}</td>
        </tr>
    `).join("");
}

document.addEventListener("DOMContentLoaded", () => {
    loadAnalytics();
    loadMechanics();

    document.getElementById("refresh-analytics")
        .addEventListener("click", refreshAnalytics);
});

let mechanicsAnalyticsData = [];


function renderUnusedParts(items, alreadyPaged = false) {
    if (!alreadyPaged) items = analyticsPage("unused_parts", items);
    const body = document.getElementById("unused-parts-analytics");
    if (!items.length) { body.innerHTML = '<tr><td colspan="5">Нет данных</td></tr>'; return; }
    body.innerHTML = items.map(item => `<tr><td>${item.sku}</td><td>${item.name}</td><td>${item.manufacturer}</td><td>${item.stock_qty}</td><td>${formatMoney(item.sale_price)}</td></tr>`).join("");
}

function renderOrdersWithDebt(items, alreadyPaged = false) {
    if (!alreadyPaged) items = analyticsPage("orders_with_debt", items);
    const body = document.getElementById("orders-with-debt-analytics");
    if (!items.length) { body.innerHTML = '<tr><td colspan="5">Нет данных</td></tr>'; return; }
    body.innerHTML = items.map(item => `<tr><td>№ ${item.order_id}</td><td>${item.order_status}</td><td>${formatMoney(item.order_total)}</td><td>${formatMoney(item.paid_total)}</td><td>${formatMoney(item.balance_due)}</td></tr>`).join("");
}

function renderPartsAboveAverage(items, alreadyPaged = false) {
    if (!alreadyPaged) items = analyticsPage("parts_above_average", items);
    const body = document.getElementById("parts-above-average-analytics");
    if (!items.length) { body.innerHTML = '<tr><td colspan="5">Нет данных</td></tr>'; return; }
    body.innerHTML = items.map(item => `<tr><td>${item.sku}</td><td>${item.name}</td><td>${item.manufacturer}</td><td>${formatMoney(item.sale_price)}</td><td>${item.stock_qty}</td></tr>`).join("");
}

function renderMechanics(items, alreadyPaged = false) {
    if (!alreadyPaged) items = analyticsPage("mechanics", items);
    const body = document.getElementById("mechanics-analytics");
    if (!items.length) {
        body.innerHTML = '<tr><td colspan="6">Нет данных</td></tr>';
        return;
    }
    body.innerHTML = items.map(item => `
        <tr>
            <td>${item.mechanic_name}</td>
            <td>${item.mechanic_role}</td>
            <td>${item.orders_count}</td>
            <td>${formatMoney(item.service_revenue)}</td>
            <td>${item.revenue_rank}</td>
        </tr>
    `).join("");
}

async function loadMechanics() {
    const body = document.getElementById("mechanics-analytics");
    try {
        const response = await fetch("/api/analytics/mechanics/");
        if (!response.ok) throw new Error(`Ошибка API: ${response.status}`);
        mechanicsAnalyticsData = await response.json();
        renderMechanics(mechanicsAnalyticsData);
    } catch (error) {
        console.error(error);
        body.innerHTML = '<tr><td colspan="6">Ошибка загрузки данных</td></tr>';
    }
}

async function refreshAnalytics() {
    const button = document.getElementById("refresh-analytics");
    const message = document.getElementById("analytics-message");

    button.disabled = true;
    button.textContent = "Обновление...";

    try {
        const response = await fetch("/api/analytics/refresh/", {
            method: "POST",
            headers: {
                "X-CSRFToken": getCookie("csrftoken")
            }
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Ошибка обновления");
        }

        await loadAnalytics();
        await loadMechanics();

        message.textContent = data.message;
    } catch (error) {
        console.error(error);
        message.textContent = error.message;
    } finally {
        button.disabled = false;
        button.textContent = "Обновить аналитику";
    }
}

function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    return parts.length === 2
        ? parts.pop().split(";").shift()
        : "";
}