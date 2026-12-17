-- ============================================================
-- Журнал учёта учебного процесса школы
-- База данных planner в PostgreSQL
--
-- Скрипт заново собирает базу planner: создаёт её, создаёт
-- домены, девять таблиц, ограничения и заполняет учебные строки.
-- Выполнять, подключившись к базе postgres:
--   psql -h localhost -U postgres -d postgres -f логическое-моделирование.sql
-- Повторный запуск стирает базу planner и собирает её заново.
-- ============================================================

DROP DATABASE IF EXISTS planner;

CREATE DATABASE planner
    WITH ENCODING 'UTF8'
    LC_COLLATE 'ru_RU.UTF-8'
    LC_CTYPE 'ru_RU.UTF-8'
    TEMPLATE template0;

\connect planner

-- ------------------------------------------------------------
-- Домены: повторяющиеся ограничения описаны один раз.
-- День недели, четверть и оценка встречаются в проверках CHECK.
-- Оформлены как домены, чтобы ограничение жило в одном месте,
-- а не дублировалось у столбца.
-- ------------------------------------------------------------

CREATE DOMAIN day_name AS varchar(20)
    CHECK (VALUE IN ('понедельник', 'вторник', 'среда',
                     'четверг', 'пятница', 'суббота'));

CREATE DOMAIN quarter_num AS smallint
    CHECK (VALUE BETWEEN 1 AND 4);

CREATE DOMAIN mark_value AS smallint
    CHECK (VALUE BETWEEN 2 AND 5);

-- ------------------------------------------------------------
-- Справочники (имеют собственный id)
-- ------------------------------------------------------------

CREATE TABLE classes (
    id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(30) NOT NULL,          -- например 5А
    room varchar(30) NOT NULL           -- кабинет класса
);

CREATE TABLE students (
    id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name     varchar(100) NOT NULL,
    class_id integer      NOT NULL,
    phone    varchar(20)  NOT NULL UNIQUE,
    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE RESTRICT
);

CREATE TABLE subjects (
    id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(80) NOT NULL           -- например Математика
);

CREATE TABLE teachers (
    id    integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name  varchar(100) NOT NULL,
    phone varchar(20)  NOT NULL UNIQUE
);

CREATE TABLE rooms (
    id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    number   varchar(20) NOT NULL,      -- например 304
    building varchar(100) NOT NULL      -- например «А» или «основное здание»
);

-- ------------------------------------------------------------
-- Связи (свой id или составной ключ; внешние ключи RESTRICT)
-- ------------------------------------------------------------

-- Какие предметы ведёт какой учитель в каком классе.
CREATE TABLE class_subjects (
    id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_id     integer NOT NULL,
    subject_id   integer NOT NULL,
    teacher_id   integer NOT NULL,
    weekly_hours smallint NOT NULL,
    FOREIGN KEY (class_id)   REFERENCES classes(id)   ON DELETE RESTRICT,
    FOREIGN KEY (subject_id) REFERENCES subjects(id)  ON DELETE RESTRICT,
    FOREIGN KEY (teacher_id) REFERENCES teachers(id)  ON DELETE RESTRICT,
    CONSTRAINT class_subjects_unique UNIQUE (class_id, subject_id),
    CONSTRAINT hours_range CHECK (weekly_hours BETWEEN 1 AND 8)
);

-- Расписание: занятие в конкретный день и урок в конкретном кабинете.
CREATE TABLE schedule (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_id   integer  NOT NULL,
    subject_id integer  NOT NULL,
    teacher_id integer  NOT NULL,
    weekday    day_name NOT NULL,       -- домен: день недели
    period     smallint NOT NULL,       -- номер урока
    room_id    integer  NOT NULL,
    FOREIGN KEY (class_id)   REFERENCES classes(id)   ON DELETE RESTRICT,
    FOREIGN KEY (subject_id) REFERENCES subjects(id)  ON DELETE RESTRICT,
    FOREIGN KEY (teacher_id) REFERENCES teachers(id)  ON DELETE RESTRICT,
    FOREIGN KEY (room_id)    REFERENCES rooms(id)     ON DELETE RESTRICT,
    CONSTRAINT period_range CHECK (period BETWEEN 1 AND 8),
    CONSTRAINT schedule_unique UNIQUE (class_id, weekday, period)
);

-- Оценки ученика: двойка- пятёрка по домену mark_value.
CREATE TABLE marks (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    student_id integer      NOT NULL,
    subject_id integer      NOT NULL,
    date       date         NOT NULL,
    mark       mark_value   NOT NULL,   -- домен: 2..5
    quarter    quarter_num  NOT NULL,   -- домен: 1..4
    FOREIGN KEY (student_id) REFERENCES students(id)  ON DELETE RESTRICT,
    FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE RESTRICT
);

-- Домашнее задание для класса по предмету на дату.
CREATE TABLE homework (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_id   integer NOT NULL,
    subject_id integer NOT NULL,
    date       date    NOT NULL,
    assignment text    NOT NULL,
    FOREIGN KEY (class_id)   REFERENCES classes(id)   ON DELETE RESTRICT,
    FOREIGN KEY (subject_id) REFERENCES subjects(id)  ON DELETE RESTRICT,
    CONSTRAINT homework_unique UNIQUE (class_id, subject_id, date)
);

-- ------------------------------------------------------------
-- Учебные данные
-- ------------------------------------------------------------

-- Классы
INSERT INTO classes (name, room) VALUES
    ('5А', 'кабинет 11'),
    ('5Б', 'кабинет 12'),
    ('6А', 'кабинет 21');

-- Ученики
INSERT INTO students (name, class_id, phone) VALUES
    ('Иван Петров',     1, '+7 900 100 00 01'),
    ('Мария Козлова',   1, '+7 900 100 00 02'),
    ('Алексей Смирнов', 1, '+7 900 100 00 03'),
    ('Ольга Иванова',   2, '+7 900 100 00 04'),
    ('Дмитрий Соколов', 3, '+7 900 100 00 05');

-- Предметы
INSERT INTO subjects (name) VALUES
    ('Математика'),
    ('Русский язык'),
    ('Литература'),
    ('Физика');

-- Учителя
INSERT INTO teachers (name, phone) VALUES
    ('Светлана Николаевна', '+7 900 200 00 01'),
    ('Пётр Алексеевич',     '+7 900 200 00 02'),
    ('Анна Викторовна',     '+7 900 200 00 03'),
    ('Игорь Дмитриевич',    '+7 900 200 00 04');

-- Кабинеты
INSERT INTO rooms (number, building) VALUES
    ('11',  'А'),
    ('12',  'А'),
    ('21',  'Б'),
    ('304', 'Б');

-- Предметы классов
INSERT INTO class_subjects (class_id, subject_id, teacher_id, weekly_hours) VALUES
    (1, 1, 1, 5),
    (1, 2, 2, 5),
    (1, 3, 3, 3),
    (2, 1, 1, 5),
    (3, 4, 4, 2);

-- Расписание для 5А
INSERT INTO schedule (class_id, subject_id, teacher_id, weekday, period, room_id) VALUES
    (1, 1, 1, 'понедельник', 1, 1),
    (1, 2, 2, 'понедельник', 2, 2),
    (1, 1, 1, 'вторник',     1, 1),
    (1, 3, 3, 'вторник',     2, 3),
    (1, 2, 2, 'среда',       1, 2);

-- Оценки
INSERT INTO marks (student_id, subject_id, date, mark, quarter) VALUES
    (1, 1, '2026-09-01', 5, 1),
    (1, 1, '2026-09-08', 4, 1),
    (2, 1, '2026-09-01', 3, 1),
    (2, 2, '2026-09-02', 4, 1),
    (3, 1, '2026-09-01', 5, 1);

-- Домашние задания
INSERT INTO homework (class_id, subject_id, date, assignment) VALUES
    (1, 1, '2026-09-01', 'Решить № 101–105 из учебника'),
    (1, 2, '2026-09-01', 'Написать сочинение на тему «Осень»'),
    (2, 1, '2026-09-02', 'Выучить таблицу умножения до 7'),
    (1, 3, '2026-09-02', 'Прочитать 1–3 главы повести');