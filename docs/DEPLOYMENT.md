
# DEPLOYMENT GUIDE

## 1. Development Environment

Frontend:
http://localhost:5173

Backend:
http://localhost:8000

Swagger:
http://localhost:8000/docs

Database:
SQLite

## 2. Docker Compose

The application should provide:

- Frontend container.
- Backend container.
- Persistent database volume.
- Persistent image storage.

Example architecture:

```yaml
services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    env_file:
      - ./backend/.env
    volumes:
      - app_data:/app/data

  frontend:
    build: ./frontend
    ports:
      - "5173:5173"
    depends_on:
      - backend

volumes:
  app_data:
```

This is a starting template. Configure the frontend API URL, backend storage paths and production server before deployment.

## 3. Local Deployment

```bash
docker compose up --build
```

## 4. Production Considerations

- Use HTTPS.
- Use environment variables.
- Protect uploaded files.
- Configure CORS.
- Use persistent storage.
- Configure database backups.
- Restrict admin endpoints.
- Never expose secret keys.
- Add request logging.
- Configure upload limits.

## 5. Future Deployment

The system can migrate to:

- PostgreSQL.
- AWS S3 or equivalent image storage.
- Managed application hosting.
- Cloud-based AI inference.
- Centralized monitoring.
