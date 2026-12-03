# Mergington High School Activities API

A super simple FastAPI application that allows students to view and sign up for extracurricular activities.

## Features

- View all available extracurricular activities
- Teacher-only signups and unregistration
- Publicly view activity participants

## Getting Started

1. Install the dependencies from the repository root:

   ```
   pip install -r requirements.txt
   ```

2. From this directory, generate a password hash for each teacher:

   ```
   python -c 'from app import hash_password; import getpass; print(hash_password(getpass.getpass("Teacher password: ")))'
   ```

   Create `teachers.json` in this directory with usernames mapped to those hashes:

   ```json
   {
     "teachers": {
       "teacher-username": "pbkdf2_sha256$310000$...$..."
     }
   }
   ```

   Passwords must not be stored in this file in plain text. The file is ignored by Git.

3. Configure a signing secret and start the application from this directory:

   ```
   export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
   export SESSION_COOKIE_SECURE=false
   uvicorn app:app --reload
   ```

   `SESSION_COOKIE_SECURE=false` is for local HTTP development only. In production, serve the app over HTTPS and leave this setting at its default (`true`). Set `TEACHERS_FILE` if the credential file is stored elsewhere. Keep `SESSION_SECRET` private and stable across app restarts.

4. Open your browser and go to:
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

Run the access-control tests from this directory with `python -m unittest -v test_app.py`.

## API Endpoints

| Method | Endpoint                                                          | Description                                                         |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| GET    | `/activities`                                                     | Publicly get all activities and participants                        |
| GET    | `/auth/session`                                                   | Check the current teacher session                                   |
| POST   | `/auth/login`                                                     | Log in with a configured teacher username and password              |
| POST   | `/auth/logout`                                                    | Log out the current teacher                                         |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Sign up a student (teacher login required)                          |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Unregister a student (teacher login required)                    |

## Data Model

The application uses a simple data model with meaningful identifiers:

1. **Activities** - Uses activity name as identifier:

   - Description
   - Schedule
   - Maximum number of participants allowed
   - List of student emails who are signed up

2. **Students** - Uses email as identifier:
   - Name
   - Grade level

All data is stored in memory, which means data will be reset when the server restarts.

Signups and unregistration are protected by a signed, expiring, HTTP-only session cookie and a CSRF token. Browser requests that change activity membership must come from the same origin. Activity viewing remains public.
