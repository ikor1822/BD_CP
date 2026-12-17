let ordersPage = 1;
const ordersPageSize = 10;
let currentOrderId = null;
let modalMode = "view";
let currentOrderTotals = {total:0, paid:0, balance:0};

async function apiRequest(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(readApiError(data, response.status));
    return data;
}
function readApiError(data, status) {
    if (typeof data === "string") return data;
    if (data.detail) return data.detail;
    const parts=[];
    for (const [key,value] of Object.entries(data||{})) {
        const vals=Array.isArray(value)?value:[value];
        vals.forEach(v=>parts.push(typeof v==="string"?v:(v&&typeof v==="object"?JSON.stringify(v):String(v))));
    }
    return parts.join("; ") || `Ошибка запроса (${status})`;
}
function csrf(){return document.cookie.match(/csrftoken=([^;]+)/)?.[1]||"";}
function escapeHtml(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function formatDate(v){if(!v)return "—";return new Date(v).toLocaleString("ru-RU",{dateStyle:"short",timeStyle:"short"});}
function formatMoney(v){return Number(v||0).toLocaleString("ru-RU",{minimumFractionDigits:2,maximumFractionDigits:2})+" ₽";}
const statuses={new:"Новый",confirmed:"Подтверждён",accepted:"Принят",waiting_parts:"Ожидание запчастей",diagnostics:"Диагностика",in_progress:"В работе",ready:"Готов",closed:"Закрыт",cancelled:"Отменён"};

async function loadOrders(){
 const search=document.getElementById("order-search").value,status=document.getElementById("status-filter").value;
 const body=document.getElementById("orders-table-body"),message=document.getElementById("orders-message");
 const params=new URLSearchParams({page:ordersPage,page_size:ordersPageSize});if(search)params.set("search",search);if(status)params.set("status",status);
 try{const data=await apiRequest(`/api/order-history/?${params}`);const rows=data.results||[];
 body.innerHTML=rows.length?rows.map(o=>`<tr><td>${o.order_id}</td><td>${escapeHtml(o.brand)} ${escapeHtml(o.model)}</td><td>${escapeHtml(o.license_plate)}</td><td>${escapeHtml(o.client_name)}</td><td>${formatDate(o.scheduled_start)}</td><td><span class="status status-${o.order_status}">${statuses[o.order_status]||o.order_status}</span></td><td>${formatMoney(o.order_total)}</td><td>${formatMoney(o.paid_total)}</td><td>${formatMoney(o.balance_due)}</td><td>${actionButtons(o)}</td></tr>`).join(""):'<tr><td colspan="10">Заказы не найдены</td></tr>';
 message.textContent=`Найдено заказов: ${data.count??rows.length}`;
 window.tablePagination("orders-pagination", {...data, page: ordersPage, page_size: ordersPageSize}, value => { ordersPage=value; loadOrders(); });
 }catch(e){message.textContent=`Не удалось загрузить заказы: ${e.message}`;body.innerHTML='<tr><td colspan="10">Ошибка загрузки данных</td></tr>';}
}
function actionButtons(o){
 if(o.order_status==="new")return `<button class="btn btn-sm btn-primary" onclick="openOrderCard(${o.order_id})">Открыть заявку</button>`;
 if(!["closed","cancelled"].includes(o.order_status))return `<button class="btn btn-sm btn-outline-primary" onclick="openOrderCard(${o.order_id})">Карточка / оплата</button>`;
 return `<button class="btn btn-sm btn-outline-secondary" onclick="openOrderCard(${o.order_id})">Просмотр</button>`;
}
async function postOrderAction(id,action,data={}){return apiRequest(`/api/orders/${id}/${action}/`,{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf()},body:JSON.stringify(data)});}
function setError(message){const el=document.getElementById("order-modal-error");el.textContent=message;el.hidden=!message;}
function detailItem(label,value,wide=false){return `<div class="detail-item ${wide?"detail-item-wide":""}"><span class="detail-label">${label}</span><div class="detail-value">${escapeHtml(value||"Не указано")}</div></div>`;}
function closeOrderCard(){document.getElementById("order-modal").hidden=true;currentOrderId=null;}

async function openOrderCard(id){
 currentOrderId=id;modalMode="view";setError("");
 const modal=document.getElementById("order-modal");modal.hidden=false;
 document.getElementById("order-modal-title").textContent=`Заказ №${id}`;
 document.getElementById("order-modal-content").innerHTML="<p>Загрузка...</p>";
 document.getElementById("order-confirm-fields").hidden=true;document.getElementById("reject-reason-wrap").hidden=true;document.getElementById("order-payment-panel").hidden=true;document.getElementById("order-parts-panel").hidden=true;document.getElementById("order-services-panel").hidden=true;
 document.getElementById("order-modal-actions").hidden=false;document.getElementById("modal-reject").hidden=true;
 try{
  const order=await apiRequest(`/api/orders/${id}/`),car=await apiRequest(`/api/cars/${order.car}/`),client=await apiRequest(`/api/clients/${car.client}/`);
  const history=await apiRequest(`/api/order-history/?page=1&page_size=100&search=${encodeURIComponent(car.license_plate)}`);
  const row=(history.results||[]).find(x=>Number(x.order_id)===Number(id))||{};
  currentOrderTotals={total:Number(row.order_total||0),paid:Number(row.paid_total||0),balance:Number(row.balance_due||0)};
  document.getElementById("order-modal-content").innerHTML=[detailItem("Клиент",client.full_name),detailItem("Телефон",client.phone),detailItem("Электронная почта",client.email),detailItem("Автомобиль",`${car.brand} ${car.model}, ${car.year}`),detailItem("Государственный номер",car.license_plate),detailItem("VIN",car.vin),detailItem("Дата приезда",formatDate(order.scheduled_start)),detailItem("Ожидаемая дата выдачи",formatDate(order.scheduled_end)),detailItem("Проблема клиента",order.problem_description||"Клиент не указал описание неисправности.",true)].join("");
  document.getElementById("confirm-end").value=(order.scheduled_end||"").slice(0,10);
  const partsPanel=document.getElementById("order-parts-panel");
  const servicesPanel=document.getElementById("order-services-panel");
  if(!["new","closed","cancelled"].includes(order.status)){
    partsPanel.hidden=false;
    servicesPanel.hidden=false;
    await Promise.all([loadOrderParts(id), loadOrderServices(id)]);
  }
  const payPanel=document.getElementById("order-payment-panel");
  if(!["new","closed","cancelled"].includes(order.status)){
    payPanel.hidden=false;
    document.getElementById("order-payment-summary").innerHTML=`Стоимость: <b>${formatMoney(currentOrderTotals.total)}</b> · Оплачено: <b>${formatMoney(currentOrderTotals.paid)}</b> · Остаток: <b>${formatMoney(currentOrderTotals.balance)}</b>`;
    document.getElementById("order-payment-amount").max=Math.max(0,currentOrderTotals.balance).toFixed(2);
    document.getElementById("order-payment-amount").value=currentOrderTotals.balance>0?currentOrderTotals.balance.toFixed(2):"";
    document.getElementById("order-payment-form").hidden=currentOrderTotals.balance<=0;
    if(currentOrderTotals.balance<=0) document.getElementById("order-payment-summary").innerHTML += " · <b>Заказ полностью оплачен</b>";
    const payments=await apiRequest(`/api/payments/?page_size=100`);const all=payments.results||payments;
    const own=all.filter(p=>Number(p.order?.id??p.order)===Number(id));
    document.getElementById("order-payment-history").innerHTML=own.length?`<h4>История платежей</h4><ul>${own.map(p=>`<li>${formatMoney(p.amount)} — ${({cash:"Наличные",card:"Карта",transfer:"Перевод"})[p.method]||p.method} · ${formatDate(p.paid_at)}</li>`).join("")}</ul>`:"<p>Платежей пока нет.</p>";
  }
  document.getElementById("modal-confirm").hidden=order.status!=="new";
  document.getElementById("modal-confirm").textContent="Перейти к подтверждению";
  document.getElementById("modal-reject").hidden=order.status!=="new";
  document.getElementById("modal-close-order").hidden=!(order.status==="ready" && currentOrderTotals.balance<=0);
  const nextStage={confirmed:"accepted",accepted:"diagnostics",diagnostics:"in_progress",waiting_parts:"in_progress",in_progress:"ready"}[order.status];
  const nextButton=document.getElementById("modal-next-stage");
  nextButton.hidden=!nextStage;
  nextButton.textContent=nextStage?`Перевести: ${statuses[nextStage]}`:"Следующий этап";
  nextButton.dataset.status=nextStage||"";
  const waitingPartsButton=document.getElementById("modal-waiting-parts");
  waitingPartsButton.hidden=!(order.status==="diagnostics" || order.status==="in_progress");
  document.getElementById("modal-cancel").textContent="Закрыть карточку";
 }catch(e){document.getElementById("order-modal-content").innerHTML="";setError(`Не удалось загрузить карточку: ${e.message}`);}
}
async function loadOrderServices(orderId){
 const list=document.getElementById("order-services-list"),select=document.getElementById("order-service-select");
 list.innerHTML="<p>Загрузка услуг...</p>";
 try{
  const [usedResponse,catalogResponse]=await Promise.all([apiRequest("/api/order-services/?page_size=100"),apiRequest("/api/services/?page_size=100")]);
  const used=usedResponse.results||usedResponse;const catalog=catalogResponse.results||catalogResponse;
  const rows=used.filter(x=>Number(x.order)===Number(orderId));
  list.innerHTML=rows.length?`<div class="table-container"><table class="orders-table"><thead><tr><th>Услуга</th><th>Количество</th><th>Цена</th><th>Сумма</th><th></th></tr></thead><tbody>${rows.map(x=>{const service=catalog.find(y=>Number(y.id)===Number(x.service));return `<tr><td>${escapeHtml(service?.name||`Услуга №${x.service}`)}</td><td>${x.quantity}</td><td>${formatMoney(x.price_at_order)}</td><td>${formatMoney(Number(x.price_at_order)*Number(x.quantity))}</td><td><button class="btn btn-sm btn-outline-danger" type="button" onclick="removeOrderService(${x.id})">Убрать</button></td></tr>`}).join("")}</tbody></table></div>`:"<p>Услуги пока не добавлены.</p>";
  select.innerHTML=catalog.map(x=>`<option value="${x.id}" data-price="${x.base_price}">${escapeHtml(x.name)} · ${formatMoney(x.base_price)}</option>`).join("");
  const submit=document.querySelector("#order-services-form button[type=submit]");
  if(!select.options.length){select.innerHTML='<option value="">В каталоге пока нет услуг</option>';submit.disabled=true;}else{submit.disabled=false;}
  updateServicePriceHint();
 }catch(e){list.innerHTML=`<p class="modal-error">Не удалось загрузить услуги: ${escapeHtml(e.message)}</p>`;}
}
function updateServicePriceHint(){const select=document.getElementById("order-service-select"),option=select.selectedOptions[0],hint=document.getElementById("order-service-price-hint");hint.textContent=option&&option.value?`Цена за одну услугу: ${formatMoney(option.dataset.price)}. Итоговая стоимость будет пересчитана автоматически.`:"В каталоге нет доступных услуг.";}
async function removeOrderService(id){try{await apiRequest(`/api/order-services/${id}/`,{method:"DELETE",headers:{"X-CSRFToken":csrf()}});await loadOrders();await openOrderCard(currentOrderId);setError("Услуга удалена из заказа.");}catch(e){setError(`Не удалось удалить услугу: ${e.message}`);}}

async function loadOrderParts(orderId){
 const list=document.getElementById("order-parts-list"),select=document.getElementById("order-part-select"),hint=document.getElementById("order-part-stock-hint");
 list.innerHTML="<p>Загрузка запчастей...</p>";
 try{
  const [usedResponse,stockResponse]=await Promise.all([apiRequest("/api/order-parts/?page_size=100"),apiRequest("/api/parts/?page_size=100")]);
  const used=usedResponse.results||usedResponse;const stock=stockResponse.results||stockResponse;
  const rows=used.filter(x=>Number(x.order)===Number(orderId));
  list.innerHTML=rows.length?`<div class="table-container"><table class="orders-table"><thead><tr><th>Запчасть</th><th>Количество</th><th>Цена</th><th>Сумма</th><th></th></tr></thead><tbody>${rows.map(x=>{const p=stock.find(y=>Number(y.id)===Number(x.part));return `<tr><td>${escapeHtml(p?.name||`Запчасть №${x.part}`)}</td><td>${x.quantity}</td><td>${formatMoney(x.price_at_order)}</td><td>${formatMoney(Number(x.price_at_order)*Number(x.quantity))}</td><td><button class="btn btn-sm btn-outline-danger" type="button" onclick="removeOrderPart(${x.id})">Вернуть на склад</button></td></tr>`}).join("")}</tbody></table></div>`:"<p>Запчасти пока не добавлены.</p>";
  select.innerHTML=stock.filter(p=>Number(p.stock_qty)>0).map(p=>`<option value="${p.id}" data-stock="${p.stock_qty}" data-price="${p.sale_price}">${escapeHtml(p.name)} (${escapeHtml(p.sku)}) — ${p.stock_qty} шт. · ${formatMoney(p.sale_price)}</option>`).join("");
  if(!select.options.length){select.innerHTML='<option value="">Нет доступных запчастей на складе</option>';document.getElementById("order-parts-form").querySelector("button[type=submit]").disabled=true;}else{document.getElementById("order-parts-form").querySelector("button[type=submit]").disabled=false;}
  updatePartStockHint();
 }catch(e){list.innerHTML=`<p class="modal-error">Не удалось загрузить запчасти: ${escapeHtml(e.message)}</p>`;}
}
function updatePartStockHint(){const select=document.getElementById("order-part-select"),option=select.selectedOptions[0],hint=document.getElementById("order-part-stock-hint");if(!option||!option.value){hint.textContent="Нет доступных запчастей.";return;}hint.textContent=`Доступно на складе: ${option.dataset.stock} шт. Цена продажи: ${formatMoney(option.dataset.price)}.`;document.getElementById("order-part-quantity").max=option.dataset.stock;}
async function removeOrderPart(id){try{await apiRequest(`/api/order-parts/${id}/`,{method:"DELETE",headers:{"X-CSRFToken":csrf()}});await loadOrders();await openOrderCard(currentOrderId);setError("Запчасть удалена из заказа, количество возвращено на склад.");}catch(e){setError(`Не удалось вернуть запчасть на склад: ${e.message}`);}}

function enterConfirmMode(){modalMode="confirm";setError("");document.getElementById("order-confirm-fields").hidden=false;document.getElementById("order-payment-panel").hidden=true;document.getElementById("modal-confirm").textContent="Подтвердить запись";document.getElementById("modal-reject").hidden=true;document.getElementById("modal-cancel").textContent="Назад";}
function enterRejectMode(){modalMode="reject";setError("");document.getElementById("order-confirm-fields").hidden=true;document.getElementById("order-payment-panel").hidden=true;document.getElementById("reject-reason-wrap").hidden=false;document.getElementById("reject-reason").value="";document.getElementById("modal-confirm").textContent="Отклонить заявку";document.getElementById("modal-reject").hidden=true;document.getElementById("modal-cancel").textContent="Назад";}
function returnToCard(){if(modalMode!=="view"){openOrderCard(currentOrderId);}else closeOrderCard();}
async function submitModalAction(){if(!currentOrderId)return;try{if(modalMode==="view"){enterConfirmMode();return;}
 if(modalMode==="confirm"){const end=document.getElementById("confirm-end").value;if(!end)return setError("Укажите ожидаемую дату выдачи.");await postOrderAction(currentOrderId,"confirm",{scheduled_end:`${end}T18:00:00`});await loadOrders();closeOrderCard();return;}
 if(modalMode==="reject"){const reason=document.getElementById("reject-reason").value.trim();if(reason.length<5)return setError("Укажите причину отклонения (не менее 5 символов).");await postOrderAction(currentOrderId,"reject",{reason});await loadOrders();closeOrderCard();}
 }catch(e){setError(e.message);}}
async function changeStatus(id,status){try{await postOrderAction(id,"transition",{status});await loadOrders();}catch(e){window.showAppMessage(`Не удалось изменить этап: ${e.message}`);}}
async function closeOrder(id){try{await postOrderAction(id,"close",{});await loadOrders();window.showAppMessage("Заказ закрыт.");}catch(e){window.showAppMessage(e.message);}}

document.addEventListener("DOMContentLoaded",()=>{
 document.getElementById("order-search").addEventListener("input",()=>{ordersPage=1;loadOrders();});document.getElementById("status-filter").addEventListener("change",()=>{ordersPage=1;loadOrders();});
 document.getElementById("order-modal-close").addEventListener("click",closeOrderCard);document.getElementById("modal-cancel").addEventListener("click",returnToCard);
 document.getElementById("modal-confirm").addEventListener("click",submitModalAction);document.getElementById("modal-reject").addEventListener("click",enterRejectMode);
 document.getElementById("modal-close-order").addEventListener("click",async()=>{try{await postOrderAction(currentOrderId,"close",{});await loadOrders();closeOrderCard();window.showAppMessage("Заказ успешно закрыт.");}catch(e){setError(e.message);}});
 document.getElementById("modal-next-stage").addEventListener("click",async()=>{const status=document.getElementById("modal-next-stage").dataset.status;if(!status)return;try{await postOrderAction(currentOrderId,"transition",{status});await loadOrders();await openOrderCard(currentOrderId);}catch(e){setError(e.message);}});
 document.getElementById("modal-waiting-parts").addEventListener("click",async()=>{try{await postOrderAction(currentOrderId,"transition",{status:"waiting_parts"});await loadOrders();await openOrderCard(currentOrderId);}catch(e){setError(e.message);}});
 document.getElementById("order-modal").addEventListener("click",e=>{if(e.target.id==="order-modal")closeOrderCard();});
 document.getElementById("order-payment-form").addEventListener("submit",async e=>{e.preventDefault();setError("");const amount=Number(document.getElementById("order-payment-amount").value);if(amount<=0||amount>currentOrderTotals.balance)return setError("Сумма должна быть больше нуля и не превышать остаток долга.");try{await apiRequest("/api/payments/",{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf()},body:JSON.stringify({order:currentOrderId,amount,method:document.getElementById("order-payment-method").value})});await loadOrders();await openOrderCard(currentOrderId);setError("Оплата успешно зарегистрирована.");}catch(err){setError(`Не удалось провести оплату: ${err.message}`);}});
 document.getElementById("order-service-select").addEventListener("change",updateServicePriceHint);
 document.getElementById("order-services-form").addEventListener("submit",async e=>{e.preventDefault();setError("");const service=Number(document.getElementById("order-service-select").value),quantity=Number(document.getElementById("order-service-quantity").value);if(!service||quantity<1)return setError("Выберите услугу и укажите положительное количество.");try{await apiRequest("/api/order-services/",{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf()},body:JSON.stringify({order:currentOrderId,service,quantity})});await loadOrders();await openOrderCard(currentOrderId);setError("Услуга добавлена в заказ.");}catch(err){setError(`Не удалось добавить услугу: ${err.message}`);}});
 document.getElementById("order-part-select").addEventListener("change",updatePartStockHint);
 document.getElementById("order-parts-form").addEventListener("submit",async e=>{e.preventDefault();setError("");const part=Number(document.getElementById("order-part-select").value),quantity=Number(document.getElementById("order-part-quantity").value);if(!part||quantity<1)return setError("Выберите запчасть и укажите положительное количество.");try{await apiRequest("/api/order-parts/",{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf()},body:JSON.stringify({order:currentOrderId,part,quantity})});await loadOrders();await openOrderCard(currentOrderId);setError("Запчасть списана со склада и добавлена в заказ.");}catch(err){setError(`Не удалось списать запчасть: ${err.message}`);}});
 loadOrders();
});
