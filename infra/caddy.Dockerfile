# Reverse proxy HTTPS (service caddy) : image officielle + Caddyfile integre (aucun montage du poste,
# voir db.Dockerfile). Changer le Caddyfile : "docker compose up -d --build caddy".
FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
