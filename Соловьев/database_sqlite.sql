-- SQLite (DB Browser for SQLite). Задание 2: создание БД, данные и импорт Заказчики.json; Задание 3: запрос стоимости заказа
PRAGMA foreign_keys = ON;

CREATE TABLE partner_type (
  partner_type_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  partner_type_name TEXT NOT NULL UNIQUE
);
CREATE TABLE partner (
  partner_id      TEXT PRIMARY KEY,
  partner_type_id INT NOT NULL REFERENCES partner_type(partner_type_id),
  partner_name    TEXT NOT NULL,
  inn             TEXT,
  address         TEXT,
  phone           TEXT
);
CREATE TABLE organization (
  organization_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  organization_name TEXT NOT NULL UNIQUE
);
CREATE TABLE unit (
  unit_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  unit_name TEXT NOT NULL UNIQUE
);
CREATE TABLE nomenclature_kind (
  kind_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  kind_name TEXT NOT NULL UNIQUE      -- Продукция / Материал / Технологическая операция
);
CREATE TABLE nomenclature (
  nomenclature_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  kind_id           INT NOT NULL REFERENCES nomenclature_kind(kind_id),
  unit_id           INT NOT NULL REFERENCES unit(unit_id),
  nomenclature_code TEXT UNIQUE,
  nomenclature_name TEXT NOT NULL UNIQUE
);
CREATE TABLE price (
  price_id        INTEGER PRIMARY KEY AUTOINCREMENT,
  nomenclature_id INT NOT NULL REFERENCES nomenclature(nomenclature_id),
  price_value     NUMERIC NOT NULL CHECK (price_value >= 0),
  price_date      DATE NOT NULL DEFAULT CURRENT_DATE,
  UNIQUE (nomenclature_id, price_date)
);
CREATE TABLE specification (
  specification_id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id       INT NOT NULL UNIQUE REFERENCES nomenclature(nomenclature_id),
  organization_id  INT NOT NULL REFERENCES organization(organization_id)
);
CREATE TABLE specification_material (
  specification_id INT NOT NULL REFERENCES specification(specification_id) ON DELETE CASCADE,
  material_id      INT NOT NULL REFERENCES nomenclature(nomenclature_id),
  quantity         NUMERIC NOT NULL CHECK (quantity > 0),   -- норма расхода на 1 изделие
  PRIMARY KEY (specification_id, material_id)
);
CREATE TABLE specification_operation (
  specification_id INT NOT NULL REFERENCES specification(specification_id) ON DELETE CASCADE,
  operation_id     INT NOT NULL REFERENCES nomenclature(nomenclature_id),
  time_norm        NUMERIC NOT NULL CHECK (time_norm > 0),  -- норма времени
  quantity         NUMERIC NOT NULL CHECK (quantity > 0),
  PRIMARY KEY (specification_id, operation_id)
);
CREATE TABLE customer_order (
  customer_order_id INTEGER PRIMARY KEY AUTOINCREMENT,
  organization_id   INT NOT NULL REFERENCES organization(organization_id),
  partner_id        TEXT NOT NULL REFERENCES partner(partner_id),
  order_number      INT NOT NULL,
  order_date        DATE NOT NULL
);
CREATE TABLE customer_order_item (
  customer_order_id INT NOT NULL REFERENCES customer_order(customer_order_id) ON DELETE CASCADE,
  line_number       INT NOT NULL,
  product_id        INT NOT NULL REFERENCES nomenclature(nomenclature_id),
  quantity          NUMERIC NOT NULL CHECK (quantity > 0),
  discount          NUMERIC NOT NULL DEFAULT 0,
  PRIMARY KEY (customer_order_id, line_number)
);
CREATE TABLE department (
  department_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  department_name TEXT NOT NULL UNIQUE
);
CREATE TABLE employee (
  employee_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_name TEXT NOT NULL UNIQUE
);
CREATE TABLE production_order (
  production_order_id INTEGER PRIMARY KEY AUTOINCREMENT,
  department_id       INT NOT NULL REFERENCES department(department_id),
  employee_id         INT NOT NULL REFERENCES employee(employee_id),
  order_number        INT NOT NULL,
  order_date          DATE NOT NULL,
  launch_date         DATE NOT NULL
);
CREATE TABLE production_order_item (
  production_order_id INT NOT NULL REFERENCES production_order(production_order_id) ON DELETE CASCADE,
  line_number         INT NOT NULL,
  product_id          INT NOT NULL REFERENCES nomenclature(nomenclature_id),
  quantity            NUMERIC NOT NULL CHECK (quantity > 0),
  PRIMARY KEY (production_order_id, line_number)
);

-- ===== Справочники и данные из xlsx =====
INSERT INTO partner_type(partner_type_name) VALUES ('Поставщик'),('Покупатель');
INSERT INTO organization(organization_name) VALUES ('ООО ТД "Вершина"');
INSERT INTO unit(unit_name) VALUES ('шт'),('тыс. шт'),('ч');
INSERT INTO nomenclature_kind(kind_name) VALUES ('Продукция'),('Материал'),('Технологическая операция');
INSERT INTO department(department_name) VALUES ('Основное подразделение');
INSERT INTO employee(employee_name) VALUES ('Администратор');

INSERT INTO nomenclature(kind_id,unit_id,nomenclature_code,nomenclature_name) VALUES
 (1,1,'НФ-00000006','Стол кухонный "Самобранка"'),
 (2,1,'ФР-00000009','Столешница круглая'),
 (2,1,'ФР-00000013','Мебельная деталь 500х800'),
 (2,1,'ФР-00000016','Мебельная деталь 600х800'),
 (2,2,'ФР-00000027','Евровинт 6,5х5'),
 (2,1,'ФР-00000026','Опора'),
 (3,3,'ФР-00000053','Сборка модулей'),
 (3,3,'ФР-00000052','Распил ДСП, МДФ и листового материала'),
 (3,1,'ФР-00000494','Упаковка');

INSERT INTO price(nomenclature_id,price_value,price_date)
WITH v(n,p) AS (VALUES ('Евровинт 6,5х5',595),('Мебельная деталь 500х800',95),('Мебельная деталь 600х800',140),
             ('Опора',245),('Распил ДСП, МДФ и листового материала',450),('Сборка модулей',1400),
             ('Столешница круглая',3250),('Упаковка',950))
SELECT nomenclature_id, v.p, '2026-04-22' FROM v JOIN nomenclature ON nomenclature_name = v.n;

INSERT INTO specification(product_id,organization_id) VALUES (1,1);
INSERT INTO specification_material(specification_id,material_id,quantity)
WITH v(n,q) AS (VALUES
 ('Столешница круглая',1),('Мебельная деталь 500х800',2),('Мебельная деталь 600х800',4),
 ('Евровинт 6,5х5',0.012),('Опора',4))
SELECT 1, nomenclature_id, v.q FROM v JOIN nomenclature ON nomenclature_name=v.n;
INSERT INTO specification_operation(specification_id,operation_id,time_norm,quantity)
WITH v(n,t) AS (VALUES
 ('Сборка модулей',0.75),('Распил ДСП, МДФ и листового материала',1.5),('Упаковка',0.5))
SELECT 1, nomenclature_id, v.t, 1 FROM v JOIN nomenclature ON nomenclature_name=v.n;

-- ===== Импорт Заказчики.json (содержимое файла вставлено в json_each) =====
-- (пустой ИНН превращаем в NULL)
INSERT INTO partner(partner_id,partner_type_id,partner_name,inn,address,phone)
SELECT json_extract(j.value,'$.id'), pt.partner_type_id, json_extract(j.value,'$.name'),
       NULLIF(json_extract(j.value,'$.inn'),''), json_extract(j.value,'$.addres'), json_extract(j.value,'$.phone')
FROM json_each('[
 {"id":"000000001","name":"ООО \"Поставка\"","inn":"","addres":"г.Пятигорск","phone":"+79198634592","type":"Поставщик"},
 {"id":"000000002","name":"ООО \"Кинотеатр Квант\"","inn":"26320045123","addres":"г. Железноводск, ул. Мира, 123","phone":"+79884581555","type":"Покупатель"},
 {"id":"000000008","name":"ООО \"Новый JDTO\"","inn":"26320045111","addres":"г. Железноводсу","phone":"+79884581555","type":"Покупатель"},
 {"id":"000000003","name":"ООО \"Ромашка\"","inn":"4140784214","addres":"г. Омск, ул. Строителей, 294","phone":"+79882584546","type":"Поставщик"},
 {"id":"000000009","name":"ООО \"Ипподром\"","inn":"5874045632","addres":"г. Уфа, ул. Набережная,  37","phone":"+79627486389","type":"Поставщик"},
 {"id":"000000010","name":"ООО \"Ассоль\"","inn":"2629011278","addres":"г. Калуга, ул. Пушкина, 94","phone":"+79184572398","type":"Покупатель"}
]') j
JOIN partner_type pt ON pt.partner_type_name = json_extract(j.value,'$.type');

-- Заказ покупателя № 1 (заказчик по заказу - ИП Томилин; в Заказчики.json его нет, поэтому для примера берём 000000002)
INSERT INTO customer_order(organization_id,partner_id,order_number,order_date) VALUES (1,'000000002',1,'2026-04-22');
INSERT INTO customer_order_item(customer_order_id,line_number,product_id,quantity,discount) VALUES (1,1,1,2,1412.00);
INSERT INTO production_order(department_id,employee_id,order_number,order_date,launch_date) VALUES (1,1,1,'2026-04-23','2026-04-23');
INSERT INTO production_order_item(production_order_id,line_number,product_id,quantity) VALUES (1,1,1,2);


-- ===== Задание 3. Полная стоимость заказа покупателя =====
-- стоимость 1 изделия = Σ(норма расхода материала × цена) + Σ(норма времени × кол-во × цена операции)
WITH last_price AS (
  SELECT p.nomenclature_id, p.price_value FROM price p
  WHERE p.price_date = (SELECT MAX(price_date) FROM price x WHERE x.nomenclature_id = p.nomenclature_id)
),
material_cost AS (
  SELECT sm.specification_id, SUM(sm.quantity * lp.price_value) AS cost
  FROM specification_material sm JOIN last_price lp ON lp.nomenclature_id = sm.material_id
  GROUP BY sm.specification_id
),
operation_cost AS (
  SELECT so.specification_id, SUM(so.time_norm * so.quantity * lp.price_value) AS cost
  FROM specification_operation so JOIN last_price lp ON lp.nomenclature_id = so.operation_id
  GROUP BY so.specification_id
)
SELECT co.customer_order_id, co.order_number, p.partner_name, n.nomenclature_name AS product,
       coi.quantity,
       COALESCE(mc.cost,0) AS material_cost_per_unit,
       COALESCE(oc.cost,0) AS operation_cost_per_unit,
       ROUND(coi.quantity * (COALESCE(mc.cost,0) + COALESCE(oc.cost,0)),2) AS total_cost
FROM customer_order co
JOIN partner p               ON p.partner_id = co.partner_id
JOIN customer_order_item coi ON coi.customer_order_id = co.customer_order_id
JOIN nomenclature n          ON n.nomenclature_id = coi.product_id
JOIN specification s         ON s.product_id = coi.product_id
LEFT JOIN material_cost mc   ON mc.specification_id = s.specification_id
LEFT JOIN operation_cost oc  ON oc.specification_id = s.specification_id
ORDER BY co.customer_order_id;
