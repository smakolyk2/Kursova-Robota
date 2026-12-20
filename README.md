# Смаколик — веб-ресурс кулінарних рецептів

Курсова робота з дисципліни «WEB-програмування та WEB-дизайн».
Стек: Python 3, Flask, Jinja2, SQLite, HTML5, CSS3, JavaScript.

## Запуск локально

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Під час першого запуску автоматично створюється база даних `smakolyk.db`
з початковими даними. Сайт відкривається за адресою http://127.0.0.1:5000

Щоб перестворити базу з нуля: `flask --app app init-db`

## Облікові записи для перевірки

| Роль | Логін | Пароль |
|---|---|---|
| Адміністратор | admin | admin123 |
| Користувач | olena | olena123 |
| Користувач | andrii | andrii123 |

## Розгортання на PythonAnywhere

1. `git clone https://github.com/<користувач>/smakolyk.git`
2. `pip install --user -r requirements.txt`
3. `cd smakolyk && flask --app app init-db`
4. Web → Add a new web app → Manual configuration → Python 3.x
5. У WSGI-файлі:
   ```python
   import sys
   path = "/home/<користувач>/smakolyk"
   if path not in sys.path:
       sys.path.insert(0, path)
   from app import app as application
   ```
6. Static files: URL `/static/` → `/home/<користувач>/smakolyk/static`
7. Reload
