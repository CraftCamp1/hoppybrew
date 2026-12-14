# HoppyBrew Backend - Deployment Guide

This guide covers deploying the HoppyBrew FastAPI backend as a production service with systemd and Nginx.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Detailed Installation](#detailed-installation)
- [Configuration](#configuration)
- [Running as a Service](#running-as-a-service)
- [Nginx Reverse Proxy](#nginx-reverse-proxy)
- [Maintenance](#maintenance)
- [Troubleshooting](#troubleshooting)

---

## Prerequisites

- Ubuntu 20.04+ or similar Linux distribution
- Python 3.9+
- PostgreSQL 12+
- Nginx
- Systemd
- Git
- sudo/root access

---

## Quick Start

```bash
# 1. Clone repository
git clone https://github.com/hoppybrew/hoppybrew.git /opt/hoppybrew
cd /opt/hoppybrew/services/backend

# 2. Setup Python environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Configure environment
cp .env.production.example .env
nano .env  # Fill in the blank secrets (SECRET_KEY, DATABASE_PASSWORD)

# 4. Setup database
sudo -u postgres psql -c "CREATE DATABASE hoppybrew_db;"
sudo -u postgres psql -c "CREATE USER hoppybrew WITH PASSWORD 'your_password';"
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE hoppybrew_db TO hoppybrew;"

# 5. Run migrations
alembic upgrade head

# 6. Test run
uvicorn main:app --host 127.0.0.1 --port 8000

# 7. Setup systemd service
sudo cp hoppybrew-backend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable hoppybrew-backend
sudo systemctl start hoppybrew-backend

# 8. Setup Nginx
sudo cp nginx-hoppybrew.conf /etc/nginx/sites-available/hoppybrew
sudo ln -s /etc/nginx/sites-available/hoppybrew /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

---

## Detailed Installation

### 1. System User Setup

Create a dedicated user for the application:

```bash
sudo useradd -r -s /bin/bash -m -d /opt/hoppybrew hoppybrew
sudo usermod -aG hoppybrew $USER
```

### 2. Repository Setup

```bash
sudo mkdir -p /opt/hoppybrew
sudo chown hoppybrew:hoppybrew /opt/hoppybrew
cd /opt/hoppybrew
sudo -u hoppybrew git clone https://github.com/hoppybrew/hoppybrew.git .
```

### 3. Python Virtual Environment

```bash
cd /opt/hoppybrew/services/backend
sudo -u hoppybrew python3 -m venv .venv
sudo -u hoppybrew .venv/bin/pip install --upgrade pip
sudo -u hoppybrew .venv/bin/pip install -r requirements.txt
```

### 4. Database Setup

**PostgreSQL:**

```bash
# Install PostgreSQL (if not installed)
sudo apt update
sudo apt install postgresql postgresql-contrib

# Create database and user
sudo -u postgres psql << EOF
CREATE DATABASE hoppybrew_db;
CREATE USER hoppybrew WITH ENCRYPTED PASSWORD 'secure_password_here';
GRANT ALL PRIVILEGES ON DATABASE hoppybrew_db TO hoppybrew;
ALTER DATABASE hoppybrew_db OWNER TO hoppybrew;
\q
EOF
```

### 5. Directory Setup

Create required directories with proper permissions:

```bash
# Log directory
sudo mkdir -p /var/log/hoppybrew
sudo chown hoppybrew:hoppybrew /var/log/hoppybrew
sudo chmod 755 /var/log/hoppybrew

# Upload directory
sudo mkdir -p /var/lib/hoppybrew/uploads
sudo chown hoppybrew:hoppybrew /var/lib/hoppybrew
sudo chmod 755 /var/lib/hoppybrew
```

---

## Configuration

### Environment Variables

Copy and customize the production environment template:

```bash
cd /opt/hoppybrew/services/backend
sudo -u hoppybrew cp .env.production.example .env
sudo -u hoppybrew nano .env
```

**Required changes:**

1. **SECRET_KEY**: Generate with `openssl rand -hex 32`
2. **DATABASE_PASSWORD**: Your PostgreSQL password
3. **CORS_ORIGINS**: Your frontend domain(s)
4. **PRODUCTION**: Set to `true`

**Security:**

```bash
# Secure the .env file
sudo chmod 600 /opt/hoppybrew/services/backend/.env
sudo chown hoppybrew:hoppybrew /opt/hoppybrew/services/backend/.env
```

### Database Migrations

Run Alembic migrations to create tables:

```bash
cd /opt/hoppybrew/services/backend
sudo -u hoppybrew .venv/bin/alembic upgrade head
```

### Verify Configuration

Test the application manually before enabling the service:

```bash
cd /opt/hoppybrew/services/backend
sudo -u hoppybrew .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

Test the health endpoint:

```bash
curl http://127.0.0.1:8000/health
```

Expected response: `{"status":"ok","detail":"Database, cache, and background workers are healthy."}`

---

## Running as a Service

### Systemd Service Setup

1. **Copy service file:**

```bash
sudo cp /opt/hoppybrew/services/backend/hoppybrew-backend.service /etc/systemd/system/
```

2. **Customize if needed:**

```bash
sudo nano /etc/systemd/system/hoppybrew-backend.service
```

Update paths if you installed in a different location.

3. **Enable and start:**

```bash
sudo systemctl daemon-reload
sudo systemctl enable hoppybrew-backend
sudo systemctl start hoppybrew-backend
```

4. **Check status:**

```bash
sudo systemctl status hoppybrew-backend
```

### Service Management

```bash
# Start service
sudo systemctl start hoppybrew-backend

# Stop service
sudo systemctl stop hoppybrew-backend

# Restart service
sudo systemctl restart hoppybrew-backend

# View logs
sudo journalctl -u hoppybrew-backend -f

# View recent logs
sudo journalctl -u hoppybrew-backend -n 100 --no-pager
```

---

## Nginx Reverse Proxy

### Installation

```bash
# Install Nginx (if not installed)
sudo apt update
sudo apt install nginx
```

### Configuration

1. **Copy configuration:**

```bash
sudo cp /opt/hoppybrew/services/backend/nginx-hoppybrew.conf /etc/nginx/sites-available/hoppybrew
```

2. **Customize:**

```bash
sudo nano /etc/nginx/sites-available/hoppybrew
```

Update:
- `server_name`: Your domain (e.g., `api.yourdomain.com`)
- SSL certificate paths (if using SSL)

3. **Enable site:**

```bash
sudo ln -s /etc/nginx/sites-available/hoppybrew /etc/nginx/sites-enabled/
```

4. **Test and reload:**

```bash
sudo nginx -t
sudo systemctl reload nginx
```

### SSL/TLS Setup (Let's Encrypt)

```bash
# Install Certbot
sudo apt install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d api.yourdomain.com

# Auto-renewal is configured automatically
```

### Testing

```bash
# Test health endpoint
curl https://api.yourdomain.com/health

# Test API docs
curl https://api.yourdomain.com/docs
```

---

## Maintenance

### Updating the Application

```bash
# Stop service
sudo systemctl stop hoppybrew-backend

# Pull latest changes
cd /opt/hoppybrew
sudo -u hoppybrew git pull

# Update dependencies
cd services/backend
sudo -u hoppybrew .venv/bin/pip install -r requirements.txt

# Run migrations
sudo -u hoppybrew .venv/bin/alembic upgrade head

# Start service
sudo systemctl start hoppybrew-backend
```

### Database Backups

**Manual backup:**

```bash
sudo -u postgres pg_dump hoppybrew_db > backup_$(date +%Y%m%d).sql
```

**Automated backups (cron):**

```bash
sudo crontab -e -u postgres

# Add this line for daily backups at 2 AM
0 2 * * * pg_dump hoppybrew_db | gzip > /backups/hoppybrew_$(date +\%Y\%m\%d).sql.gz
```

### Log Rotation

Create `/etc/logrotate.d/hoppybrew`:

```
/var/log/hoppybrew/*.log {
    daily
    missingok
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 hoppybrew hoppybrew
    sharedscripts
    postrotate
        systemctl reload hoppybrew-backend > /dev/null 2>&1 || true
    endscript
}
```

---

## Troubleshooting

### Service Won't Start

**Check logs:**

```bash
sudo journalctl -u hoppybrew-backend -n 50 --no-pager
```

**Common issues:**

1. **Port already in use:**
   ```bash
   sudo lsof -i :8000
   ```

2. **Database connection:**
   ```bash
   sudo -u hoppybrew psql -h localhost -U hoppybrew -d hoppybrew_db
   ```

3. **File permissions:**
   ```bash
   sudo chown -R hoppybrew:hoppybrew /opt/hoppybrew
   sudo chmod 600 /opt/hoppybrew/services/backend/.env
   ```

### Database Connection Issues

Test connection manually:

```bash
cd /opt/hoppybrew/services/backend
sudo -u hoppybrew .venv/bin/python -c "
from config import settings
print(f'DATABASE_URL: {settings.DATABASE_URL}')
"
```

### Nginx 502 Bad Gateway

**Check backend is running:**

```bash
sudo systemctl status hoppybrew-backend
curl http://127.0.0.1:8000/health
```

**Check Nginx error log:**

```bash
sudo tail -f /var/log/nginx/hoppybrew-error.log
```

### Performance Issues

**Check resource usage:**

```bash
# CPU and memory
systemctl status hoppybrew-backend

# Database connections
sudo -u postgres psql -c "SELECT count(*) FROM pg_stat_activity WHERE datname='hoppybrew_db';"
```

**Adjust systemd limits if needed:**

```bash
sudo nano /etc/systemd/system/hoppybrew-backend.service

# Increase memory
MemoryMax=1G

# Reload
sudo systemctl daemon-reload
sudo systemctl restart hoppybrew-backend
```

---

## Monitoring

### Health Checks

Add to your monitoring system:

```bash
# Health endpoint
curl -f https://api.yourdomain.com/health || echo "API is down"

# Service status
systemctl is-active hoppybrew-backend
```

### Metrics

Consider adding:
- Prometheus for metrics
- Grafana for dashboards
- Sentry for error tracking

---

## Security Checklist

- [ ] Changed default SECRET_KEY
- [ ] Strong database password
- [ ] .env file secured (chmod 600)
- [ ] PRODUCTION=true in .env
- [ ] CORS_ORIGINS restricted to your domain
- [ ] SSL/TLS configured
- [ ] Firewall configured (UFW/iptables)
- [ ] Regular security updates
- [ ] Log monitoring in place
- [ ] Database backups configured

---

## Additional Resources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Uvicorn Deployment](https://www.uvicorn.org/deployment/)
- [Nginx Documentation](https://nginx.org/en/docs/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
- [Let's Encrypt](https://letsencrypt.org/)

---

## Support

For issues specific to HoppyBrew:
- GitHub Issues: https://github.com/hoppybrew/hoppybrew/issues
- Documentation: See main README.md

For general deployment questions:
- Refer to official documentation for each technology
- Check troubleshooting section above
