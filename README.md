# Buddy's Pantry

A Django pet supply catalog with a public product listing and a staff-only management interface.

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
python manage.py loaddata pet_store
python manage.py runserver
```

Open [Buddy’s Pantry](http://127.0.0.1:8000/) to browse the catalog. Visit [Django Admin](http://127.0.0.1:8000/admin/). To create a local admin account, run `python manage.py createsuperuser` in an activated terminal. The debug settings and placeholder secret key are for local development only.

## Sample catalog and Admin

Run `loaddata pet_store` once on an empty catalog. The fixture uses fixed primary keys, so loading it again can overwrite edits. It includes 5 categories, 10 tags, 20 products and 55 product–tag links. No accounts or credentials are included. The sample records have empty creator and editor fields so they can load before any accounts exist.

In Admin, open **Products**, search for `chick` and select **Food** and **Dog** in the filters. The sample results are **Chicken & Oat Kibble** and **Puppy Chicken Pâté**. Admin searches names and descriptions.

Create a record to see your account in both audit fields. Editing it changes the last editor. Individual and bulk deletions hide records and remove product–tag links. Reassign or delete a category's active products before deleting the category. Admin offers no restore action.

## Verify the setup

In another terminal, activate the same environment with `source .venv/bin/activate`. The last command requires the server to be running and should print 200.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check
python manage.py test
python manage.py shell -c 'from django.db import connection; print(connection.vendor, connection.introspection.table_names())'
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/
```

## Solution details and decisions

- **Django templates and `ListView`** — A single catalog page fits Django’s built-in list view. It handles rendering and supports pagination, so a custom view and a separate frontend build would add little here.
- **Description search** — A GET form keeps searches shareable, for example [chicken](http://127.0.0.1:8000/?description=chicken). Django strips surrounding whitespace and `ProductQuerySet.search()` matches the remaining phrase anywhere in the description using `icontains`. SQLite’s default case-insensitive matching is limited to ASCII. Blank searches show the full catalog.
- **Public listing** — `ProductListView.get_queryset()` explicitly selects active products in active categories and prefetches only active tags. Checking category status here keeps products hidden even if a bulk update bypasses model validation.
- **Query performance** — Filtering on category status already joins the category table. `select_related("category")` uses that join to load category details for the template. Prefetching tags takes one more query, keeping a populated listing at two queries.
- **Soft deletion** — Marking records inactive preserves the last editor and modification time for audits and leaves room for record recovery. Deleting a product or tag still removes its links, so previous tag assignments cannot be recovered from the catalog.
- **Category protection** — Blocking deletion until active products are reassigned or removed prevents an accidental cascade from taking an entire product group offline.
- **Names and ordering** — Unique active category and tag names keep filter choices distinct while allowing deleted names to be reused. Products can share names, so the primary key breaks alphabetical ties for consistent ordering.
- **SQLite** — SQLite supports the conditional indexes needed for active names and lets reviewers run the project without setting up a database server.

SQLite’s built-in `LOWER()` handles ASCII case only. Direct SQL and bulk updates can bypass Django’s model validation.

## AI attribution

I used OpenAI Codex as a development assistant throughout the assignment. I directed the work in small iterations, evaluated implementation options and made the final design decisions. Codex assisted with implementation, testing and documentation based on my direction. I reviewed the generated changes before committing them.

Codex generated code for project setup (`config/`, dependencies and Git exclusions) and the catalog models, querysets, Admin, URL routing, views, search form, templates, CSS and tests in `catalog/`. It also ran Django’s scaffolding and migration commands, ran checks and drafted documentation.

For the sample data, Codex generated the examples and submitted them through Django Admin forms using an authenticated Django test client in an isolated database. It exported `catalog/fixtures/pet_store.json` with the temporary user references cleared.
