#!/bin/sh
set -e

# Generate JWT RSA key pair on first run
if [ ! -f /app/keys/jwt_private.pem ]; then
  mkdir -p /app/keys
  openssl genrsa -out /app/keys/jwt_private.pem 2048
  openssl rsa -in /app/keys/jwt_private.pem -pubout -out /app/keys/jwt_public.pem
  echo "JWT keys generated."
fi

# Run database migrations
alembic upgrade head

# Start the application server
exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
