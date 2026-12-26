# COMP2001 CW2 – ProfileService

![Tests and Docker build](https://github.com/1-hap/comp2001-cw2/actions/workflows/docker.yml/badge.svg)

ProfileService microservice for the Country Trust **Trail Application**. It manages member profiles: usernames, location, personal details, preferred activities with skill levels, profile statistics and saved trails.

Built with Python (Flask + Connexion), Microsoft SQL Server and Docker.

- **GitHub:** https://github.com/1-hap/comp2001-cw2
- **Docker image:** `DOCKERHUB_USERNAME/comp2001-cw2:latest`

## Features

- Create a profile with only a username
- View a profile with statistics, activities and saved trails
- Update profile details and preferred activities
- Delete a profile and all associated data
- Administrators can view, edit and delete any profile
- Login through the University Authenticator API, with token-based access control
- API documented with Swagger (OpenAPI 3), JSON output

## Project structure

```
comp2001-cw2/
├── app.py              # Starts the API
├── config.py           # App, database and auth settings (read from environment)
├── database.py         # Runs stored procedures with bound parameters
├── auth.py             # Login, JWT tokens and access control
├── profiles.py         # Profile endpoints (CRUD)
├── health.py           # Health check endpoints
├── schemas.py          # Input validation (Marshmallow)
├── swagger.yml         # API definition
├── sql/
│   └── CW2_ProfileService.sql   # Tables, view, stored procedures, trigger, sample data
├── docs/             # Use case diagram and logical ERD
├── tests/
│   └── test_api.py     # Automated tests (pytest)
├── .github/workflows/
│   └── docker.yml      # Runs tests, builds, pushes and pulls the Docker image
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
└── .env.example        # Template for environment variables
```

## Design

- [Use case diagram](docs/use_case_diagram.png)
- [Logical ERD](docs/logical_erd.png)

## Database

Run `sql/CW2_ProfileService.sql` against the database on `dist-6-505.uopnet.plymouth.ac.uk` (university network or VPN required). Everything is created under the `CW2` schema, with sample data for the three accounts in the brief:

| User | Email | Role |
|---|---|---|
| Grace Hopper | grace@plymouth.ac.uk | Admin |
| Tim Berners-Lee | tim@plymouth.ac.uk | Member |
| Ada Lovelace | ada@plymouth.ac.uk | Member |

## Configuration

Settings come from environment variables (or a `.env` file locally, which is never committed). Copy `.env.example` to `.env` and fill it in.

| Variable | Required | Default |
|---|---|---|
| `DB_USER` | Yes | – |
| `DB_PASSWORD` | Yes | – |
| `DB_SERVER` | No | `dist-6-505.uopnet.plymouth.ac.uk` |
| `DB_NAME` | No | `COMP2001_HWasher` |
| `SECRET_KEY` | Recommended | Random key per start |
| `TOKEN_EXPIRY_MINUTES` | No | `60` |

## Running with Docker

```
docker pull DOCKERHUB_USERNAME/comp2001-cw2:latest
docker run -p 8000:8000 -e DB_USER=your_sql_login -e DB_PASSWORD=your_sql_password DOCKERHUB_USERNAME/comp2001-cw2:latest
```

Or with a `.env` file: `docker run -p 8000:8000 --env-file .env DOCKERHUB_USERNAME/comp2001-cw2:latest`

Then open http://localhost:8000/api/ui/. The container must be on the university network (or VPN) to reach the database; `/api/health` works without it.

## Running locally

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://localhost:8000/api/ui/

## Using the API

1. `POST /api/login` with an email and password from the Authenticator API.
2. Copy the returned token, click **Authorize** in Swagger and paste it.
3. Call the profile endpoints.

| Method | Endpoint | Description |
|---|---|---|
| POST | /api/login | Log in and receive a token |
| POST | /api/profiles | Create your profile (username only) |
| GET | /api/profiles/{user_id} | View a profile |
| PUT | /api/profiles/{user_id} | Update a profile |
| DELETE | /api/profiles/{user_id} | Delete a profile and its data |
| GET | /api/profiles/{user_id}/saved-trails | List saved trails |
| PUT | /api/profiles/{user_id}/activities | Replace preferred activities |
| GET | /api/health | API status |
| GET | /api/health/db | Database connection status |

Members can only access their own profile. Admins can access any profile, and only admins can change roles.

## Testing

```
pip install -r requirements-dev.txt
pytest -v
```

The tests replace the database and the Authenticator API with fakes, so they run without the VPN. GitHub Actions runs them on every push, then builds the Docker image, checks it starts, pushes it to Docker Hub and pulls it back to confirm it runs.

## Security summary

- Passwords are never stored: login is checked by the University Authenticator API.
- Requests are authorised with signed, expiring JWTs; ownership and role are checked on every profile request.
- All database access goes through stored procedures with bound parameters (no SQL injection).
- Input is validated by Swagger and Marshmallow, and by database constraints.
- Secrets are read from the environment and kept out of Git; the container runs as a non-root user.
- Changes to profiles are recorded in an audit log that holds no personal data.
