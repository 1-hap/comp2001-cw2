# COMP2001 CW2 – ProfileService

ProfileService microservice for the Country Trust **Trail Application**. It manages member profiles: usernames, location, personal details, preferred activities with skill levels, profile statistics and saved trails.

Built with Python (Flask + Connexion), Microsoft SQL Server and Docker.

## Features

- Create a profile with only a username
- View a profile with statistics, activities and saved trails
- Update profile details and preferred activities
- Delete a profile and all associated data
- Administrators can view, edit and delete any profile
- Login through the University Authenticator API, with token-based access control
- API documented with Swagger (OpenAPI 3)

## Project structure

```
comp2001-cw2/
├── app.py              # Starts the API
├── config.py           # App, database and auth settings (read from .env)
├── database.py         # Runs stored procedures with bound parameters
├── auth.py             # Login, JWT tokens and access control
├── profiles.py         # Profile endpoints (CRUD)
├── health.py           # Health check endpoints
├── schemas.py          # Input validation (Marshmallow)
├── swagger.yml         # API definition
├── sql/
│   └── CW2_ProfileService.sql   # Tables, view, stored procedures, trigger, sample data
├── Dockerfile
├── requirements.txt
└── .env.example        # Template for environment variables
```

## Database setup

Run `sql/CW2_ProfileService.sql` against your database on `dist-6-505.uopnet.plymouth.ac.uk` (requires the university VPN). It creates everything under the `CW2` schema.

## Running locally

1. Copy `.env.example` to `.env` and fill in your database details and a secret key.
2. Install and run:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

3. Open the Swagger UI at http://localhost:8000/api/ui/

## Running with Docker

```
docker pull <DOCKERHUB_USERNAME>/comp2001-cw2:latest
docker run --env-file .env -p 8000:8000 <DOCKERHUB_USERNAME>/comp2001-cw2:latest
```

Then open http://localhost:8000/api/ui/

## Using the API

1. `POST /api/login` with an email and password from the Authenticator API.
2. Copy the returned token, click **Authorize** in Swagger and paste it.
3. Call the profile endpoints.

| Method | Endpoint | Description |
|---|---|---|
| POST | /api/login | Log in and receive a token |
| POST | /api/profiles | Create your profile |
| GET | /api/profiles/{user_id} | View a profile |
| PUT | /api/profiles/{user_id} | Update a profile |
| DELETE | /api/profiles/{user_id} | Delete a profile |
| GET | /api/profiles/{user_id}/saved-trails | List saved trails |
| PUT | /api/profiles/{user_id}/activities | Replace preferred activities |
| GET | /api/health | API status |
| GET | /api/health/db | Database connection status |

Members can only access their own profile. Admins can access any profile.
