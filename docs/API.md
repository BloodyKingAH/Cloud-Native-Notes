# CloudNotes REST API Reference

| Method | Endpoint | Auth Required | Description |
|---|---|---|---|
| `GET` | `/health` | No | Liveness/Readiness probe checking DB connectivity |
| `GET` | `/metrics` | No | Prometheus metrics endpoint |
| `POST` | `/api/auth/register` | No | Register a new user and return JWT |
| `POST` | `/api/auth/login` | No | Authenticate user and return JWT |
| `POST` | `/api/auth/logout` | No | Clear active session |
| `GET` | `/api/auth/me` | Yes (Bearer JWT / Session) | Fetch current user profile |
| `GET` | `/api/notes` | Yes | List notes (supports `?q=` search and `?category=` filter) |
| `POST` | `/api/notes` | Yes | Create a new note |
| `GET` | `/api/notes/<id>` | Yes | Fetch a single owned note (`403` if another user's note) |
| `PUT` | `/api/notes/<id>` | Yes | Update an owned note |
| `DELETE` | `/api/notes/<id>` | Yes | Delete an owned note |
