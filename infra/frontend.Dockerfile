# Image de l'interface Next.js (service frontend de docker-compose.yml).
# Contexte de construction : frontend/ (voir frontend.Dockerfile.dockerignore).
# Le navigateur appelle /api/... : Caddy l'envoie a l'API. La reecriture /api de next.config.ts
# (UNIWORK_API_URL, figee a la construction) sert seulement si l'on joint l'interface sans Caddy.

FROM node:20-bookworm-slim AS construction
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG UNIWORK_API_URL=http://api:8000
ENV UNIWORK_API_URL=${UNIWORK_API_URL} NODE_ENV=production
RUN node node_modules/next/dist/bin/next build && rm -rf .next/cache

FROM node:20-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund && npm cache clean --force
COPY --from=construction /app/.next ./.next
COPY --from=construction /app/next.config.ts ./next.config.ts
USER node
EXPOSE 3000
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
