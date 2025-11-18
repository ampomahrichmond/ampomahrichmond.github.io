# Deployment Guide

This guide covers deploying the Survey Workflow Application to production.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Setup](#environment-setup)
3. [Docker Deployment](#docker-deployment)
4. [Manual Deployment](#manual-deployment)
5. [Production Considerations](#production-considerations)
6. [Monitoring and Maintenance](#monitoring-and-maintenance)

## Prerequisites

### Production Server Requirements

- **Operating System**: Ubuntu 20.04 LTS or later (or equivalent Linux distribution)
- **CPU**: 2+ cores recommended
- **RAM**: 4GB minimum, 8GB recommended
- **Storage**: 20GB minimum, 50GB recommended
- **Network**: Public IP address, ports 80 and 443 accessible

### Software Requirements

- Docker 20.10+
- Docker Compose 2.0+
- Nginx (for reverse proxy)
- SSL certificate (Let's Encrypt recommended)

## Environment Setup

### 1. Clone Repository

```bash
cd /opt
sudo git clone <repository-url> survey-app
cd survey-app
```

### 2. Configure Environment Variables

```bash
cd backend
cp .env.example .env
```

Edit `.env` with production values:

```env
# Application
APP_NAME="Survey Workflow Application"
APP_VERSION="1.0.0"
DEBUG=False

# Security - IMPORTANT: Change these!
SECRET_KEY=<generate-strong-random-key-here>
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=480

# Database
DATABASE_URL=postgresql://survey_user:STRONG_PASSWORD_HERE@postgres:5432/survey_db

# Email
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-production-email@company.com
SMTP_PASSWORD=your-app-specific-password
SMTP_FROM_EMAIL=noreply@yourcompany.com
SMTP_FROM_NAME="Survey Workflow System"

# Frontend
FRONTEND_URL=https://yourdomain.com

# Reminders
REMINDER_DAYS_UNDER_REVIEW=7
REMINDER_DAYS_DRAFT=14
```

### 3. Generate Strong Secret Key

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Use the output as your `SECRET_KEY` in `.env`.

## Docker Deployment

### 1. Update docker-compose.yml for Production

Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15-alpine
    container_name: survey_postgres
    environment:
      POSTGRES_USER: survey_user
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: survey_db
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: always
    networks:
      - survey_network

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    container_name: survey_backend
    environment:
      DATABASE_URL: ${DATABASE_URL}
      FRONTEND_URL: ${FRONTEND_URL}
      SECRET_KEY: ${SECRET_KEY}
    volumes:
      - ./backend/app:/app/app
    depends_on:
      - postgres
    restart: always
    networks:
      - survey_network
    expose:
      - "8000"

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile.prod
    container_name: survey_frontend
    environment:
      REACT_APP_API_URL: ${FRONTEND_URL}
    restart: always
    networks:
      - survey_network
    expose:
      - "80"

  nginx:
    image: nginx:alpine
    container_name: survey_nginx
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf
      - ./nginx/ssl:/etc/nginx/ssl
      - ./nginx/logs:/var/log/nginx
    depends_on:
      - backend
      - frontend
    restart: always
    networks:
      - survey_network

volumes:
  postgres_data:

networks:
  survey_network:
    driver: bridge
```

### 2. Create Production Frontend Dockerfile

Create `frontend/Dockerfile.prod`:

```dockerfile
# Build stage
FROM node:18-alpine AS build

WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production
COPY . .
RUN npm run build

# Production stage
FROM nginx:alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

### 3. Configure Nginx

Create `nginx/nginx.conf`:

```nginx
events {
    worker_connections 1024;
}

http {
    upstream backend {
        server backend:8000;
    }

    upstream frontend {
        server frontend:80;
    }

    server {
        listen 80;
        server_name yourdomain.com;

        # Redirect HTTP to HTTPS
        return 301 https://$server_name$request_uri;
    }

    server {
        listen 443 ssl http2;
        server_name yourdomain.com;

        ssl_certificate /etc/nginx/ssl/fullchain.pem;
        ssl_certificate_key /etc/nginx/ssl/privkey.pem;

        # SSL configuration
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_ciphers HIGH:!aNULL:!MD5;
        ssl_prefer_server_ciphers on;

        # Frontend
        location / {
            proxy_pass http://frontend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }

        # Backend API
        location /api {
            proxy_pass http://backend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }

        # API documentation
        location /docs {
            proxy_pass http://backend;
            proxy_set_header Host $host;
        }

        # Health check
        location /health {
            proxy_pass http://backend;
        }
    }
}
```

### 4. Deploy with Docker Compose

```bash
# Build and start services
docker-compose -f docker-compose.prod.yml up -d --build

# Check logs
docker-compose logs -f

# Create admin user
docker-compose exec backend python -c "
from app.database import SessionLocal
from app.services.user_service import UserService
from app.schemas.user import UserCreate
from app.models.user import Role

db = SessionLocal()
admin = UserCreate(
    email='admin@yourcompany.com',
    username='admin',
    full_name='System Administrator',
    password='ChangeMe123!',
    role=Role.ADMIN
)
UserService.create_user(db, admin)
print('Admin user created!')
"

# Initialize email templates
docker-compose exec backend python -c "
from app.database import SessionLocal
from app.services.email_service import EmailService

db = SessionLocal()
EmailService.create_default_templates(db)
print('Email templates initialized!')
"
```

## Manual Deployment

### Backend Deployment

```bash
# 1. Install Python and dependencies
sudo apt update
sudo apt install python3.11 python3.11-venv postgresql-client

# 2. Create virtual environment
cd /opt/survey-app/backend
python3.11 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run database migrations
alembic upgrade head

# 5. Install and configure systemd service
sudo nano /etc/systemd/system/survey-backend.service
```

Systemd service file:

```ini
[Unit]
Description=Survey Workflow Backend
After=network.target postgresql.service

[Service]
Type=notify
User=www-data
Group=www-data
WorkingDirectory=/opt/survey-app/backend
Environment="PATH=/opt/survey-app/backend/venv/bin"
ExecStart=/opt/survey-app/backend/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

[Install]
WantedBy=multi-user.target
```

```bash
# Start service
sudo systemctl daemon-reload
sudo systemctl enable survey-backend
sudo systemctl start survey-backend
```

### Frontend Deployment

```bash
# 1. Install Node.js
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# 2. Build frontend
cd /opt/survey-app/frontend
npm install
npm run build

# 3. Serve with Nginx
sudo cp -r build/* /var/www/survey-app/
```

## Production Considerations

### 1. Database Backup

Set up automated PostgreSQL backups:

```bash
# Create backup script
sudo nano /opt/scripts/backup-survey-db.sh
```

```bash
#!/bin/bash
BACKUP_DIR="/opt/backups/survey-db"
DATE=$(date +%Y%m%d_%H%M%S)
mkdir -p $BACKUP_DIR

docker exec survey_postgres pg_dump -U survey_user survey_db | gzip > $BACKUP_DIR/survey_db_$DATE.sql.gz

# Keep only last 7 days
find $BACKUP_DIR -type f -name "*.sql.gz" -mtime +7 -delete
```

```bash
# Make executable
sudo chmod +x /opt/scripts/backup-survey-db.sh

# Add to crontab (daily at 2 AM)
sudo crontab -e
0 2 * * * /opt/scripts/backup-survey-db.sh
```

### 2. SSL Certificate (Let's Encrypt)

```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot --nginx -d yourdomain.com

# Auto-renewal is configured automatically
```

### 3. Logging

Configure centralized logging:

```bash
# In docker-compose.prod.yml, add logging driver
logging:
  driver: "json-file"
  options:
    max-size: "10m"
    max-file: "3"
```

### 4. Monitoring

Set up monitoring with Prometheus and Grafana (optional):

```yaml
# Add to docker-compose.prod.yml
  prometheus:
    image: prom/prometheus
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
    ports:
      - "9090:9090"

  grafana:
    image: grafana/grafana
    ports:
      - "3001:3000"
    volumes:
      - grafana_data:/var/lib/grafana
```

### 5. Security Hardening

- Keep all software updated
- Use firewall (ufw) to restrict ports
- Enable fail2ban for SSH protection
- Implement rate limiting in Nginx
- Regular security audits
- Use Docker security scanning

## Monitoring and Maintenance

### Health Checks

```bash
# Backend health
curl http://localhost:8000/health

# Database connection
docker exec survey_postgres pg_isready

# Check all containers
docker-compose ps
```

### Log Monitoring

```bash
# View all logs
docker-compose logs

# Follow logs
docker-compose logs -f backend

# Last 100 lines
docker-compose logs --tail=100
```

### Updating the Application

```bash
# Pull latest changes
cd /opt/survey-app
git pull

# Rebuild and restart
docker-compose -f docker-compose.prod.yml up -d --build

# Run database migrations if needed
docker-compose exec backend alembic upgrade head
```

### Database Maintenance

```bash
# Vacuum database
docker exec survey_postgres psql -U survey_user -d survey_db -c "VACUUM ANALYZE;"

# Check database size
docker exec survey_postgres psql -U survey_user -d survey_db -c "SELECT pg_size_pretty(pg_database_size('survey_db'));"
```

## Troubleshooting

### Backend not starting

```bash
# Check logs
docker-compose logs backend

# Common issues:
# 1. Database not ready - wait a few seconds and retry
# 2. Environment variables not set
# 3. Port already in use
```

### Database connection issues

```bash
# Test connection
docker exec survey_postgres psql -U survey_user -d survey_db -c "SELECT 1;"

# Restart database
docker-compose restart postgres
```

### Email not sending

- Verify SMTP credentials
- Check firewall rules for outbound SMTP
- Review email service logs

## Rollback Procedure

If deployment fails:

```bash
# Stop services
docker-compose down

# Checkout previous version
git checkout <previous-commit-hash>

# Restore database backup if needed
gunzip -c /opt/backups/survey-db/survey_db_TIMESTAMP.sql.gz | docker exec -i survey_postgres psql -U survey_user -d survey_db

# Restart services
docker-compose up -d
```

## Support

For production deployment support:
- Review application logs
- Check system resources (CPU, memory, disk)
- Consult documentation
- Contact support team
