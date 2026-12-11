
async function getApiData(url) {
    const response = await fetch(url);

    if (!response.ok) {
        throw new Error(`Ошибка API: ${response.status}`);
    }

    return await response.json();
}

async function loadCount(url) {
    const data = await getApiData(url);

    // Учитываем пагинацию DRF
    if (data.count !== undefined) {
        return data.count;
    }

    return Array.isArray(data) ? data.length : 0;
}

async function loadRevenue() {
    const payments = await getApiData("/api/payments/");

    const paymentList = Array.isArray(payments)
        ? payments
        : payments.results || [];

    const total = paymentList
        .filter(payment => payment.status === "paid")
        .reduce(
            (sum, payment) => sum + Number(payment.amount),
            0
        );

    return total.toLocaleString("ru-RU") + " ₽";
}

async function updateCard(elementId, request) {
    const element = document.getElementById(elementId);

    try {
        element.textContent = await request();
    } catch (error) {
        console.error(error);
        element.textContent = "Ошибка";
    }
}

async function loadDashboard() {
    await Promise.all([
        updateCard(
            "orders-count",
            () => loadCount("/api/orders/")
        ),

        updateCard(
            "clients-count",
            () => loadCount("/api/clients/")
        ),

        updateCard(
            "cars-count",
            () => loadCount("/api/cars/")
        ),

        updateCard(
            "revenue-total",
            loadRevenue
        )
    ]);
}

document.addEventListener("DOMContentLoaded", loadDashboard);
