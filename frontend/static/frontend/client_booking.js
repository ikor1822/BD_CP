const bookingApi = async (url, method = "GET", data = null) => {
 const options = {method, headers:{"Content-Type":"application/json","X-CSRFToken":document.cookie.match(/csrftoken=([^;]+)/)?.[1] || ""}};
 if(data) options.body=JSON.stringify(data); const response=await fetch(url,options); const result=await response.json().catch(()=>({})); if(!response.ok) throw new Error(JSON.stringify(result)); return result;
};
document.addEventListener("DOMContentLoaded", async()=>{
 const form=document.getElementById("booking-form"), msg=document.getElementById("booking-message"), date=document.getElementById("booking-start");
 const today=new Date(); today.setMinutes(today.getMinutes()-today.getTimezoneOffset()); date.min=today.toISOString().slice(0,10);
 try { const data=await bookingApi("/api/cars/?page_size=100"); const cars=data.results??data; document.getElementById("booking-car").innerHTML='<option value="">Выберите автомобиль</option>'+cars.map(c=>`<option value="${c.id}">${c.brand} ${c.model} — ${c.license_plate}</option>`).join(""); } catch(e){msg.textContent="Не удалось загрузить автомобили.";}
 form.addEventListener("submit",async e=>{e.preventDefault(); try {const result=await bookingApi("/api/orders/booking/","POST",{car:Number(document.getElementById("booking-car").value),scheduled_start:new Date(date.value+"T09:00:00").toISOString(),problem_description:document.getElementById("booking-problem").value}); msg.textContent=`Заявка №${result.order_id} создана. Ожидаемая дата выдачи: ${new Date(result.scheduled_end).toLocaleDateString("ru-RU")}.`; form.reset();}catch(err){console.error(err);msg.textContent="Не удалось создать запись: "+err.message;}});
});
