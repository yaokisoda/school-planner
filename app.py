import os
import psycopg2
import psycopg2.extras
from psycopg2 import sql
from flask import Flask, g, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = 'school-planner-secret'

DATABASE_URL = os.environ.get(
    'DATABASE_URL',
    'postgres://postgres:1234@localhost:5432/planner'
)

# ----------------------------------------------------------------------
# Описание таблиц. Для каждой: заголовок, ключевые поля (PK) и список
# колонок (имя, подпись, тип, отображение). Тип может быть:
#   'id'     — авто-генерируемый номер (id-таблицы)
#   'int'    — целое число
#   'text'   — короткий текст
#   'date'   — день без времени
#   'datetime' — день и время
#   'select' — фиксированный набор значений
#   'fk_T'   — внешний ключ на таблицу T; показывает T.<отображение>
# Отображение задаёт, какой столбец связанной таблицы показывать
# вместо номера внешнего ключа.
# ----------------------------------------------------------------------

TABLES = {
    'classes': {
        'title': 'Классы',
        'pk': ['id'],
        'columns': [
            ('id',   'Код',      'id',   None),
            ('name', 'Название', 'text', None),
            ('room', 'Кабинет',  'text', None),
        ],
    },
    'students': {
        'title': 'Ученики',
        'pk': ['id'],
        'columns': [
            ('id',       'Код',     'id',       None),
            ('name',     'ФИО',     'text',     None),
            ('class_id', 'Класс',   'fk_classes', 'classes.name'),
            ('phone',    'Телефон', 'text',     None),
        ],
    },
    'subjects': {
        'title': 'Предметы',
        'pk': ['id'],
        'columns': [
            ('id',   'Код',     'id',   None),
            ('name', 'Название','text', None),
        ],
    },
    'teachers': {
        'title': 'Учителя',
        'pk': ['id'],
        'columns': [
            ('id',    'Код',     'id',   None),
            ('name',  'ФИО',     'text', None),
            ('phone', 'Телефон', 'text', None),
        ],
    },
    'rooms': {
        'title': 'Кабинеты',
        'pk': ['id'],
        'columns': [
            ('id',       'Код',     'id',   None),
            ('number',   'Номер',   'text', None),
            ('building', 'Здание',  'text', None),
        ],
    },
    'class_subjects': {
        'title': 'Предметы классов',
        'pk': ['id'],
        'columns': [
            ('id',           'Код',       'id',     None),
            ('class_id',     'Класс',     'fk_classes',   'classes.name'),
            ('subject_id',   'Предмет',   'fk_subjects',  'subjects.name'),
            ('teacher_id',   'Учитель',   'fk_teachers',  'teachers.name'),
            ('weekly_hours', 'Часов в нед.','int',        None),
        ],
    },
    'schedule': {
        'title': 'Расписание',
        'pk': ['id'],
        'columns': [
            ('id',         'Код',     'id',     None),
            ('class_id',   'Класс',   'fk_classes',   'classes.name'),
            ('subject_id', 'Предмет', 'fk_subjects',  'subjects.name'),
            ('teacher_id', 'Учитель', 'fk_teachers',  'teachers.name'),
            ('weekday',    'День',    'select',   {'понедельник', 'вторник', 'среда',
                                                    'четверг', 'пятница', 'суббота'}),
            ('period',     'Урок',    'int',    None),
            ('room_id',    'Кабинет', 'fk_rooms', 'rooms.number'),
        ],
    },
    'marks': {
        'title': 'Оценки',
        'pk': ['id'],
        'columns': [
            ('id',         'Код',     'id',      None),
            ('student_id', 'Ученик',  'fk_students', 'students.name'),
            ('subject_id', 'Предмет', 'fk_subjects', 'subjects.name'),
            ('date',       'Дата',    'date',    None),
            ('mark',       'Оценка',  'select',  {2, 3, 4, 5}),
            ('quarter',    'Четверть','select',  {1, 2, 3, 4}),
        ],
    },
    'homework': {
        'title': 'Домашние задания',
        'pk': ['id'],
        'columns': [
            ('id',         'Код',     'id',     None),
            ('class_id',   'Класс',   'fk_classes',   'classes.name'),
            ('subject_id', 'Предмет', 'fk_subjects',  'subjects.name'),
            ('date',       'Дата',    'date',    None),
            ('assignment', 'Задание', 'text',    None),
        ],
    },
}

SEP = '_x_'   # разделитель частей составного ключа в URL


def get_db():
    if 'db' not in g:
        g.db = psycopg2.connect(DATABASE_URL)
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop('db', None)
    if db is not None:
        db.close()


# ----------------------------------------------------------------------
# Помощники описания
# ----------------------------------------------------------------------

def col_type(table, col):
    for c in TABLES[table]['columns']:
        if c[0] == col:
            return c[2]
    return 'text'


def fk_pair(table, col):
    """Для FK возвращает (связанная_таблица, показываемое_поле)."""
    for c in TABLES[table]['columns']:
        if c[0] == col and c[2].startswith('fk_'):
            return c[2][3:], c[3]
    return None


def uses_generated_id(table):
    return TABLES[table]['pk'] == ['id']


def encode_pk(table, row):
    return SEP.join(str(row[k]) for k in TABLES[table]['pk'])


def decode_pk(table, raw):
    parts = raw.split(SEP)
    return {k: parts[i] for i, k in enumerate(TABLES[table]['pk'])}


# ----------------------------------------------------------------------
# Список
# ----------------------------------------------------------------------

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/<table>/')
def list_rows(table):
    if table not in TABLES:
        flash('Неизвестная таблица.', 'danger')
        return redirect(url_for('index'))

    meta = TABLES[table]
    fk_display = {}
    field_exprs = []
    joins = []
    for col, label, typ, ref in meta['columns']:
        if typ.startswith('fk_'):
            t, shown = fk_pair(table, col)
            fk_display[col] = shown
            field_exprs.append(sql.SQL('{main}.{c} AS {alias}').format(
                main=sql.Identifier(table), c=sql.Identifier(col),
                alias=sql.Identifier(col)))
            field_exprs.append(sql.SQL('{s} AS {alias}').format(
                s=sql.SQL(shown), alias=sql.Identifier(col + '__d')))
            joins.append(sql.SQL(
                'LEFT JOIN {t} ON {t}.{pk} = {main}.{col}'
            ).format(t=sql.Identifier(t), pk=sql.Identifier(TABLES[t]['pk'][0]),
                     main=sql.Identifier(table), col=sql.Identifier(col)))
        else:
            field_exprs.append(sql.SQL('{main}.{c} AS {alias}').format(
                main=sql.Identifier(table), c=sql.Identifier(col),
                alias=sql.Identifier(col)))

    query = sql.SQL('SELECT {fields} FROM {t} {joins} ORDER BY {t}.{pk}').format(
        fields=sql.SQL(', ').join(field_exprs),
        t=sql.Identifier(table),
        joins=sql.SQL(' ').join(joins),
        pk=sql.Identifier(TABLES[table]['pk'][0]),
    )

    cur = get_db().cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(query)
    rows = cur.fetchall()

    return render_template('list.html', table=table, meta=meta,
                           columns=meta['columns'], rows=rows,
                           encode_pk=encode_pk)


# ----------------------------------------------------------------------
# Создание
# ----------------------------------------------------------------------

@app.route('/<table>/new', methods=['GET', 'POST'])
def new_row(table):
    if table not in TABLES:
        flash('Неизвестная таблица.', 'danger')
        return redirect(url_for('index'))

    meta = TABLES[table]

    if request.method == 'POST':
        vals, err = read_values(table, request.form)
        if err:
            flash(err, 'danger')
            return redirect(url_for('new_row', table=table))

        insert_cols = []
        params = []
        for col, v in vals.items():
            insert_cols.append(sql.Identifier(col))
            params.append(convert(table, col, v))

        stmt = sql.SQL('INSERT INTO {t} ({c}) VALUES ({ph})').format(
            t=sql.Identifier(table),
            c=sql.SQL(', ').join(insert_cols),
            ph=sql.SQL(', ').join(sql.Placeholder() for _ in insert_cols))

        conn = get_db()
        try:
            conn.cursor().execute(stmt, params)
            conn.commit()
            flash('Запись добавлена.', 'success')
        except psycopg2.Error as e:
            conn.rollback()
            flash('База отвергла запись: ' + friendly_error(e), 'danger')
            return redirect(url_for('new_row', table=table))
        return redirect(url_for('list_rows', table=table))

    return render_template('form.html', table=table, meta=meta,
                           pkval=None, row=None)


# ----------------------------------------------------------------------
# Редактирование и удаление
# ----------------------------------------------------------------------

@app.route('/<table>/<path:pkval>/edit', methods=['GET', 'POST'])
def edit_row(table, pkval):
    if table not in TABLES:
        flash('Неизвестная таблица.', 'danger')
        return redirect(url_for('index'))

    meta = TABLES[table]
    row_id = decode_pk(table, pkval)

    if request.method == 'POST':
        vals, err = read_values(table, request.form)
        if err:
            flash(err, 'danger')
            return redirect(url_for('edit_row', table=table, pkval=pkval))

        set_clauses = []
        params = []
        for col in TABLES[table]['columns']:
            if col[0] in TABLES[table]['pk']:
                continue
            set_clauses.append(sql.SQL('{c} = %s').format(c=sql.Identifier(col[0])))
            params.append(convert(table, col[0], vals[col[0]]))

        where, where_params = where_clause(table, row_id)
        stmt = sql.SQL('UPDATE {t} SET {s} WHERE {w}').format(
            t=sql.Identifier(table),
            s=sql.SQL(', ').join(set_clauses),
            w=where)

        conn = get_db()
        try:
            conn.cursor().execute(stmt, params + where_params)
            conn.commit()
            flash('Запись изменена.', 'success')
        except psycopg2.Error as e:
            conn.rollback()
            flash('База отвергла запись: ' + friendly_error(e), 'danger')
            return redirect(url_for('edit_row', table=table, pkval=pkval))
        return redirect(url_for('list_rows', table=table))

    cur = get_db().cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    where, params = where_clause(table, row_id)
    cur.execute(sql.SQL('SELECT * FROM {t} WHERE {w}').format(
        t=sql.Identifier(table), w=where), params)
    row = cur.fetchone()
    if row is None:
        flash('Запись не найдена.', 'danger')
        return redirect(url_for('list_rows', table=table))

    return render_template('form.html', table=table, meta=meta,
                           pkval=pkval, row=row)


@app.route('/<table>/<path:pkval>/delete', methods=['POST'])
def delete_row(table, pkval):
    if table not in TABLES:
        flash('Неизвестная таблица.', 'danger')
        return redirect(url_for('index'))

    row_id = decode_pk(table, pkval)
    where, params = where_clause(table, row_id)
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql.SQL('DELETE FROM {t} WHERE {w}').format(
            t=sql.Identifier(table), w=where), params)
        conn.commit()
        flash('Запись удалена.', 'success')
    except psycopg2.Error as e:
        conn.rollback()
        flash('База отвергла запись: ' + friendly_error(e), 'danger')
    return redirect(url_for('list_rows', table=table))


# ----------------------------------------------------------------------
# Общие помощники
# ----------------------------------------------------------------------

def where_clause(table, row_id):
    conds = []
    params = []
    for k in TABLES[table]['pk']:
        conds.append(sql.SQL('{c} = %s').format(c=sql.Identifier(k)))
        params.append(row_id[k])
    return sql.SQL(' AND ').join(conds), params


def convert(table, col, v):
    """Строку из формы -> значение параметра SQL."""
    if v == '' or v is None:
        return None
    typ = col_type(table, col)
    if typ == 'int' or typ.startswith('fk_'):
        return int(v)
    if typ == 'select':
        # mark/quarter могут храниться как целые в домене smallint
        if col in ('mark', 'quarter'):
            return int(v)
        return v
    return v


def read_values(table, form):
    vals = {}
    for col, label, typ, ref in TABLES[table]['columns']:
        if uses_generated_id(table) and typ == 'id':
            continue
        raw = form.get(col, '')
        vals[col] = raw.strip()
        if raw.strip() == '':
            return None, f'Поле "{label}" не должно быть пустым.'
    return vals, None


def friendly_error(e):
    msg = str(e)
    for prefix in ('ОШИБКА:', 'Ошибка:', 'ERROR:'):
        if prefix in msg:
            msg = msg.split(prefix, 1)[1].strip()
    lines = [l for l in msg.splitlines() if l.strip()]
    return lines[0] if lines else msg


@app.context_processor
def inject_helpers():
    def fk_choices(table, col):
        t, shown = fk_pair(table, col)
        cur = get_db().cursor()
        cur.execute(sql.SQL('SELECT {pk}, {shown} FROM {t} ORDER BY {pk}').format(
            pk=sql.Identifier(TABLES[t]['pk'][0]),
            shown=sql.SQL(shown),
            t=sql.Identifier(t)))
        return cur.fetchall()
    return dict(fk_choices=fk_choices, tables=TABLES)


if __name__ == '__main__':
    app.run(debug=True)