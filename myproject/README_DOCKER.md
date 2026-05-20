# Running the Dockerized Django Project

## Prerequisites
- **Docker** and **Docker Compose** installed on your machine.  You can download Docker Desktop for Windows from https://www.docker.com/products/docker-desktop.
- Ensure the Docker daemon is running.

## Project Structure (relevant files)
```
myproject/
├─ Dockerfile          # Builds the Python environment
├─ docker-compose.yml # Defines the service
├─ requirements.txt   # Python dependencies
├─ manage.py          # Django management script
├─ .env (optional)   # Environment variables for Django settings
└─ ...                # Rest of your Django project files
```

## Optional: Create an `.env` file
If your Django settings rely on environment variables (e.g., `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`), create a file named `.env` in the project root:
```
# .env example
DEBUG=1
SECRET_KEY=your-secret-key
ALLOWED_HOSTS=*
# Add any other variables your project uses
```
Docker Compose will automatically load this file.

## Building and Running the Container
Open a terminal (PowerShell) in the project root (`d:\laragon\www\p\myproject`) and run:
```powershell
# Build the image (only needed the first time or after Dockerfile changes)
docker compose build

# Start the container in the background (detached mode)
# The service is named "web" in the compose file and will listen on port 8000.
docker compose up -d
```
The Django development server will be accessible at `http://localhost:8000/`.

## Stopping the Containers
```powershell
# Stop and remove containers, networks, etc.
docker compose down
```

## Rebuilding After Code Changes
If you modify Python dependencies or the Dockerfile, rebuild the image:
```powershell
docker compose build
```
Otherwise, the running container will pick up code changes automatically because the project directory is mounted as a volume.

## Common Troubleshooting
- **Port already in use**: Change the host port mapping in `docker-compose.yml` (e.g., `"8080:8000"`).
- **Missing environment variables**: Ensure `.env` contains all required variables; otherwise Django may raise configuration errors.
- **Database migrations**: After starting the container, you may need to run migrations inside the running container:
```powershell
docker compose exec web python manage.py migrate
```
- **Static files** (if needed):
```powershell
docker compose exec web python manage.py collectstatic --noinput
```

Enjoy developing your Django app inside Docker! 🎉
