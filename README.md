# The Great Coffee Rating App

A Flask web app where users vote on, rate, review and save their favorite coffees. Every action is stored in an SQLite database, so each click on a vote button updates a persistent count through backend logic.

## Features

| Page | Route | Purpose |
|---|---|---|
| Home | `/` | Shows the most popular coffees |
| Login | `/login` | User login |
| Register | `/register` | Create an account |
| Coffee List | `/coffees` | All coffees, search, vote button, favorite toggle, and an "Add a coffee" form |
| Coffee Details | `/coffee/<id>` | Coffee information, average rating and reviews |
| Rating | `/rate/<id>` | Give a 1 to 5 star rating (one per user, editable) |
| Review | `/review/<id>` | Write feedback |
| Favorites | `/favorites` | Your saved coffees |
| Dashboard | `/dashboard` | Totals, your activity, most voted and best rated |
| Admin Panel | `/admin` | Add or delete coffees, delete reviews and users |

Each `+` click sends a `POST` to `/vote/<id>`, which runs `UPDATE coffees SET votes = votes + 1` in the database.

## Tech stack

- Python 3 and Flask
- SQLite (`sqlite3` from the standard library)
- Jinja2 templates, plain HTML and CSS
- Werkzeug password hashing

## Getting started

```bash
git clone <your-repo-url>
cd coffee_app
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000.

The database file `coffee.db` is created automatically on first run and seeded with five coffees.

## Default admin account

| Username | Password |
|---|---|
| `admin` | `admin123` |

Change this password and the `secret_key` in `app.py` before deploying anywhere public.

## Project structure

```
coffee_app/
├── app.py              # Routes, database setup and logic
├── requirements.txt
├── .gitignore
└── templates/
    ├── base.html       # Shared layout, navigation and styles
    ├── _list.html      # Coffee card list used by several pages
    ├── home.html
    ├── coffees.html
    ├── detail.html
    ├── rate.html
    ├── review.html
    ├── favorites.html
    ├── dashboard.html
    ├── admin.html
    ├── login.html
    └── register.html
```

## Database schema

- `coffees` (id, name, description, votes)
- `users` (id, username, password, is_admin)
- `ratings` (user_id, coffee_id, stars), unique per user and coffee
- `reviews` (user_id, coffee_id, text, created)
- `favorites` (user_id, coffee_id)

## Known limitations

- No CSRF protection on forms.
- Admins can add and delete coffees but not edit them.
- Anyone, even logged out, can vote and add coffees.

## Ideas for next steps

- Edit coffees from the admin panel
- Limit voting to once per user
- Coffee images
- Deploy with Gunicorn on a hosting service
