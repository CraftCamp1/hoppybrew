# HoppyBrew Backend API

FastAPI-based backend for the HoppyBrew brewing management platform.

## Quick Start (Development)

### 1. Create and activate virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env with your database credentials
```

### 4. Run database migrations

```bash
alembic upgrade head
```

### 5. Start the development server

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at:
- API: http://localhost:8000
- Interactive docs: http://localhost:8000/docs
- Alternative docs: http://localhost:8000/redoc

## Testing

Run the test suite:

```bash
# Activate venv first
source .venv/bin/activate

# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/test_recipes.py
```

## Docker Deployment

### Using docker-compose (recommended)

From the repository root:

```bash
docker-compose up -d
```

This starts:
- PostgreSQL database
- Backend API (port 8000)
- Frontend (port 3000)

### Standalone Docker

```bash
# Build image
docker build -t hoppybrew-backend .

# Run container
docker run -p 8000:8000 \
  -e DATABASE_HOST=host.docker.internal \
  -e DATABASE_PASSWORD=your_password \
  hoppybrew-backend
```

## Production Deployment

For production deployment with systemd and Nginx, see **[DEPLOYMENT.md](./DEPLOYMENT.md)** for comprehensive instructions including:

- System requirements
- PostgreSQL setup
- Systemd service configuration
- Nginx reverse proxy setup
- SSL/TLS configuration
- Security hardening
- Monitoring and maintenance

### Quick Production Setup

```bash
# 1. Clone repository to /opt/hoppybrew
# 2. Setup Python virtual environment
# 3. Configure .env from .env.production.example
# 4. Setup database and run migrations
# 5. Install systemd service
sudo cp hoppybrew-backend.service /etc/systemd/system/
sudo systemctl enable --now hoppybrew-backend

# 6. Install Nginx reverse proxy
sudo cp nginx-hoppybrew.conf /etc/nginx/sites-available/hoppybrew
sudo ln -s /etc/nginx/sites-available/hoppybrew /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

See [DEPLOYMENT.md](./DEPLOYMENT.md) for full details.

## Configuration Files

- **.env.example** - Development environment template
- **.env.production.example** - Production environment template with security settings
- **hoppybrew-backend.service** - Systemd service unit file
- **nginx-hoppybrew.conf** - Nginx reverse proxy configuration

## API Documentation

- Interactive API docs available at `/docs` (Swagger UI)
- Alternative docs at `/redoc` (ReDoc)
- OpenAPI schema at `/openapi.json`

## Development

### Project Structure

```
services/backend/
├── api/              # API routes and endpoints
├── modules/          # Business logic modules
├── tests/            # Test suite
├── alembic/          # Database migrations
├── config.py         # Configuration management
├── database.py       # Database connection
├── main.py           # Application entry point
└── requirements.txt  # Python dependencies
```

### Adding Dependencies

```bash
pip install package-name
pip freeze > requirements.txt
```

### Database Migrations

```bash
# Create new migration
alembic revision --autogenerate -m "Description"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1
```

## Troubleshooting

### Common Issues

**Import errors:**
```bash
# Ensure venv is activated
source .venv/bin/activate
pip install -r requirements.txt
```

**Database connection:**
```bash
# Check PostgreSQL is running
sudo systemctl status postgresql

# Test connection
psql -h localhost -U postgres -d hoppybrew_db
```

**Port already in use:**
```bash
# Find process using port 8000
lsof -i :8000

# Kill if needed
kill -9 <PID>
```

See [DEPLOYMENT.md](./DEPLOYMENT.md) for production troubleshooting.

## License

AGPL-3.0-or-later - see LICENSE.txt in the repository root
