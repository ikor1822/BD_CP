BEGIN;

INSERT INTO employees (full_name, role, hourly_rate, hired_at, is_active) VALUES
('Александр Иванов','manager',1200,'2022-03-15',TRUE),
('Дмитрий Смирнов','manager',1300,'2021-06-10',TRUE),
('Сергей Петров','mechanic',900,'2023-01-20',TRUE),
('Андрей Соколов','mechanic',950,'2022-08-12',TRUE),
('Максим Кузнецов','mechanic',1000,'2021-11-05',TRUE),
('Иван Попов','mechanic',850,'2024-02-01',TRUE),
('Михаил Васильев','mechanic',1100,'2020-09-17',TRUE),
('Николай Павлов','mechanic',900,'2023-07-03',TRUE),
('Евгений Семёнов','mechanic',1050,'2022-04-22',TRUE),
('Роман Голубев','mechanic',950,'2024-05-14',TRUE),
('Олег Виноградов','admin',1400,'2020-01-10',TRUE),
('Павел Богданов','mechanic',900,'2023-10-09',TRUE),
('Артём Воробьёв','mechanic',1000,'2022-12-01',TRUE),
('Владимир Фёдоров','mechanic',1150,'2019-06-18',TRUE),
('Константин Морозов','mechanic',950,'2024-03-11',FALSE);

INSERT INTO services (name,category,base_price) VALUES
('Компьютерная диагностика','Диагностика',1800),
('Комплексная диагностика','Диагностика',3500),
('Замена моторного масла','ТО',2200),
('Замена масляного фильтра','ТО',700),
('Замена воздушного фильтра','ТО',600),
('Замена салонного фильтра','ТО',900),
('Замена свечей зажигания','Двигатель',2400),
('Замена ремня ГРМ','Двигатель',9500),
('Замена тормозных колодок','Тормозная система',3200),
('Замена тормозных дисков','Тормозная система',4800),
('Замена тормозной жидкости','Тормозная система',1900),
('Замена амортизаторов','Подвеска',5200),
('Замена шаровой опоры','Подвеска',2800),
('Замена ступичного подшипника','Подвеска',4500),
('Развал-схождение','Подвеска',2500),
('Замена аккумулятора','Электрика',800),
('Ремонт стартера','Электрика',4200),
('Замена генератора','Электрика',3900),
('Заправка кондиционера','Кондиционер',3000),
('Антибактериальная обработка кондиционера','Кондиционер',1700),
('Замена охлаждающей жидкости','Система охлаждения',2600),
('Замена термостата','Система охлаждения',3400),
('Замена водяного насоса','Система охлаждения',6800),
('Ремонт выхлопной системы','Выхлопная система',3600),
('Замена глушителя','Выхлопная система',2900),
('Шиномонтаж R16','Шиномонтаж',2800),
('Шиномонтаж R17-R18','Шиномонтаж',3400),
('Балансировка колёс','Шиномонтаж',1600),
('Замена сцепления','Трансмиссия',12000),
('Замена масла в коробке передач','Трансмиссия',4200);

WITH fn AS (SELECT ARRAY['Иван','Александр','Дмитрий','Максим','Артём','Михаил','Никита','Егор','Андрей','Кирилл','Роман','Павел','Владимир','Илья','Сергей'] AS a),
     ln AS (SELECT ARRAY['Иванов','Смирнов','Кузнецов','Попов','Васильев','Петров','Соколов','Михайлов','Новиков','Фёдоров','Морозов','Волков','Алексеев','Лебедев','Семёнов'] AS a)
INSERT INTO clients(full_name,phone,email)
SELECT fn.a[((n-1)%15)+1] || ' ' || ln.a[((n*7-1)%15)+1],
       '+7999' || lpad((1000000+n)::text,7,'0'),
       'client' || lpad(n::text,3,'0') || '@example.com'
FROM generate_series(1,150) g(n) CROSS JOIN fn CROSS JOIN ln;

INSERT INTO car_models (brand, model)
VALUES
    ('Toyota', 'Corolla'),
    ('Kia', 'Rio'),
    ('Hyundai', 'Solaris'),
    ('Volkswagen', 'Polo'),
    ('Skoda', 'Octavia'),
    ('BMW', '3 Series'),
    ('Mercedes-Benz', 'C-Class'),
    ('Audi', 'A4'),
    ('Renault', 'Logan'),
    ('Nissan', 'Qashqai')
ON CONFLICT (brand, model) DO NOTHING;

WITH model_pairs AS (
    SELECT * FROM (VALUES
        (1, 'Toyota', 'Corolla'),
        (2, 'Kia', 'Rio'),
        (3, 'Hyundai', 'Solaris'),
        (4, 'Volkswagen', 'Polo'),
        (5, 'Skoda', 'Octavia'),
        (6, 'BMW', '3 Series'),
        (7, 'Mercedes-Benz', 'C-Class'),
        (8, 'Audi', 'A4'),
        (9, 'Renault', 'Logan'),
        (10, 'Nissan', 'Qashqai')
    ) AS v(model_no, brand, model)
)
INSERT INTO cars(client_id, model_id, vin, license_plate, year, mileage)
SELECT
    ((n - 1) % 150) + 1,
    cm.id,
    'X' || lpad(n::text, 16, '0'),
    'А' || lpad((100 + n)::text, 3, '0') || 'ВС' || lpad((n % 199)::text, 2, '0'),
    2005 + (n % 20),
    (n * 1379) % 250000
FROM generate_series(1, 200) AS g(n)
JOIN model_pairs mp ON mp.model_no = ((n - 1) % 10) + 1
JOIN car_models cm ON cm.brand = mp.brand AND cm.model = mp.model;

DO $$
BEGIN
    IF (SELECT COUNT(*) FROM cars) <> 200 THEN
        RAISE EXCEPTION 'Ожидалось создать 200 автомобилей, создано %',
            (SELECT COUNT(*) FROM cars);
    END IF;
END;
$$;

WITH pn AS (SELECT ARRAY['Масляный фильтр','Воздушный фильтр','Салонный фильтр','Свеча зажигания','Тормозные колодки','Тормозной диск','Ремень ГРМ','Ролик натяжителя','Амортизатор','Шаровая опора','Ступичный подшипник','Аккумулятор','Радиатор','Термостат','Водяной насос','Лампа H7','Щётка стеклоочистителя','Моторное масло 5W-30','Антифриз','Тормозная жидкость'] a),
     mk AS (SELECT ARRAY['Bosch','Mann','Mahle','NGK','Denso','ATE','Brembo','SKF','Sachs','Febi'] a)
INSERT INTO parts(sku,name,manufacturer,purchase_price,sale_price,stock_qty,min_stock_qty)
SELECT 'PART-'||lpad(n::text,4,'0'),pn.a[((n-1)%20)+1],mk.a[((n*3-1)%10)+1],
       (500+(n*173)%12000)::numeric(10,2),
       (650+(n*173)%12000+(n*37)%1800)::numeric(10,2),
       CASE WHEN n <= 70 THEN 12+(n*7)%19 ELSE (n*7)%8 END,
       2+(n%4)
FROM generate_series(1,100) g(n) CROSS JOIN pn CROSS JOIN mk;

INSERT INTO orders(car_id,manager_id,status,booking_source,scheduled_start,scheduled_end,completed_at,problem_description,created_at)
SELECT
    car_ids.id,
    CASE WHEN n = 493 THEN NULL ELSE CASE WHEN n%2=0 THEN 1 ELSE 2 END END,
    CASE
        WHEN n <= 480 THEN 'closed'
        WHEN n <= 492 THEN 'cancelled'
        WHEN n = 493 THEN 'new'
        WHEN n <= 495 THEN 'confirmed'
        WHEN n <= 497 THEN 'diagnostics'
        WHEN n <= 499 THEN 'in_progress'
        ELSE 'ready'
    END,
    CASE WHEN n%5=0 THEN 'website' ELSE 'staff' END,
    CASE WHEN n <= 492
         THEN (CURRENT_DATE - (180 - (n%180))::int)::timestamp + interval '08:00'
         ELSE (CURRENT_DATE + 2)::timestamp + interval '08:00' END,
    CASE WHEN n <= 492
         THEN (CURRENT_DATE - (180 - (n%180))::int)::timestamp + interval '18:00'
         ELSE (CURRENT_DATE + 5)::timestamp + interval '18:00' END,
    CASE WHEN n <= 480
         THEN (CURRENT_DATE - (180 - (n%180))::int)::timestamp + interval '20:00'
         ELSE NULL END,
    CASE WHEN n%4=0 THEN 'Плановое техническое обслуживание' ELSE 'Проверка неисправности' END,
    CASE WHEN n <= 492
         THEN (CURRENT_DATE - (180 - (n%180))::int)::timestamp + interval '07:30'
         ELSE CURRENT_TIMESTAMP END
FROM generate_series(1,500) g(n)
CROSS JOIN LATERAL (
    SELECT id FROM cars ORDER BY id
    OFFSET ((n - 1) % (SELECT COUNT(*) FROM cars)) LIMIT 1
) AS car_ids;

INSERT INTO order_services(order_id,service_id,mechanic_id,quantity,price_at_order)
SELECT ((n-1)%500)+1,((n-1)%30)+1,
       CASE ((n-1)%12) WHEN 0 THEN 3 WHEN 1 THEN 4 WHEN 2 THEN 5 WHEN 3 THEN 6
       WHEN 4 THEN 7 WHEN 5 THEN 8 WHEN 6 THEN 9 WHEN 7 THEN 10
       WHEN 8 THEN 12 WHEN 9 THEN 13 WHEN 10 THEN 14 ELSE 15 END,
       1+(n%2),s.base_price
FROM generate_series(1,700) g(n)
JOIN services s ON s.id=((n-1)%30)+1;

-- Для заказов используем первые 70 позиций: их начального остатка
-- достаточно для списания. Остальные 30 позиций показывают нулевой
-- или критически низкий остаток и не списываются при начальном наполнении.
INSERT INTO order_parts(order_id,part_id,quantity,price_at_order)
SELECT ((n-1)%500)+1,((n-1)%70)+1,1+(n%3),p.sale_price
FROM generate_series(1,280) g(n)
JOIN parts p ON p.id=((n-1)%70)+1;

INSERT INTO payments(order_id,amount,method,status,paid_at)
SELECT o.id,
       GREATEST(
           COALESCE((SELECT SUM(os.quantity*os.price_at_order) FROM order_services os WHERE os.order_id=o.id),0)
         + COALESCE((SELECT SUM(op.quantity*op.price_at_order) FROM order_parts op WHERE op.order_id=o.id),0),
         100.00),
       CASE o.id%3 WHEN 0 THEN 'cash' WHEN 1 THEN 'card' ELSE 'transfer' END,
       'paid', o.completed_at + interval '1 hour'
FROM orders o
WHERE o.status = 'closed';

INSERT INTO payments(order_id, amount, method, status, paid_at)
SELECT
    o.id,
    ROUND((GREATEST(
        COALESCE((SELECT SUM(os.quantity * os.price_at_order)
                 FROM order_services os WHERE os.order_id = o.id), 0)
        + COALESCE((SELECT SUM(op.quantity * op.price_at_order)
                   FROM order_parts op WHERE op.order_id = o.id), 0),
        100.00
    ) * 0.50)::NUMERIC, 2),
    CASE o.id % 3 WHEN 0 THEN 'cash' WHEN 1 THEN 'card' ELSE 'transfer' END,
    'paid', CURRENT_TIMESTAMP
FROM orders o
WHERE o.status NOT IN ('closed', 'cancelled')
  AND o.id % 2 = 0;

COMMIT;

SELECT 'clients' table_name,COUNT(*) rows_count FROM clients
UNION ALL SELECT 'cars',COUNT(*) FROM cars
UNION ALL SELECT 'employees',COUNT(*) FROM employees
UNION ALL SELECT 'services',COUNT(*) FROM services
UNION ALL SELECT 'parts',COUNT(*) FROM parts
UNION ALL SELECT 'orders',COUNT(*) FROM orders
UNION ALL SELECT 'order_services',COUNT(*) FROM order_services
UNION ALL SELECT 'order_parts',COUNT(*) FROM order_parts
UNION ALL SELECT 'payments',COUNT(*) FROM payments
UNION ALL SELECT 'order_status_history',COUNT(*) FROM order_status_history
ORDER BY table_name;
