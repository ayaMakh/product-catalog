# Product Catalog

A searchable catalog of pet supplies.

## Local environment

From the repository root, create and activate a Python 3.12 virtual environment on macOS or Linux.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
```

If you use uv, you can replace the first command with `uv venv --python 3.12 --seed .venv`.

## Run locally

Python's SQLite support is sufficient. The migrations create a local `db.sqlite3` file.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Visit [Django Admin](http://127.0.0.1:8000/admin/). To create a local admin account, run `python manage.py createsuperuser` in an activated terminal. The debug settings and placeholder secret key are for local development only.

## Verify the setup

In another terminal, activate the same environment with `source .venv/bin/activate`. The last command requires the server to be running and should print 200.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check
python manage.py test
python manage.py shell -c 'from django.db import connection; print(connection.vendor, connection.introspection.table_names())'
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/admin/login/
```

## Catalog rules

- Each product has one category and zero or more tags. Product names can repeat. Active categories and active tags each have a unique name under SQLite's `LOWER()`, which folds ASCII case by default.
- Use `Product.objects.visible()` for public listings and `.active()` for category and tag choices. The default manager includes inactive rows for audit and relationship lookups.
- Calling `delete(user=...)` on a catalog instance or queryset marks records inactive and updates the last editor and timestamp. Deleting a product or tag removes its links in the same transaction. The audit fields retain the latest change only.
- A category with active products blocks the entire deletion request. Inactive products keep their category reference. Normal product saves require an active category for active products.
- These lifecycle rules run in Django. Direct SQL and bulk writes such as `QuerySet.update()` bypass model save validation. Use normal saves for product assignments.

## AI attribution

OpenAI Codex assisted with planning and local environment setup. It ran Django's scaffolding commands for `config` and `catalog`, registered the app and set a development key in `config/settings.py`, wrote the admin smoke test in `catalog/tests.py`, and prepared `.gitignore`, `requirements.txt`, and this README.

Following the developer's design decisions, Codex implemented the catalog models, querysets, and deletion rules in `catalog/models.py`, wrote the model tests in `catalog/tests.py`, and used Django to generate `catalog/migrations/0001_initial.py`.
