# Image backend Uniwork Immo : une seule image pour trois services du docker-compose.yml
#   api         uvicorn app.main:app (role de base uniwork_api, droits minimaux)
#   migrations  alembic + droits du role applicatif (role proprietaire uniwork), puis s'arrete
#   worker      import planifie hebdomadaire : python -m ingestion refresh (role proprietaire uniwork)
# Contexte de construction : la racine du depot (voir backend.Dockerfile.dockerignore).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY infra/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

# Meme arborescence que le depot : db.config prend /app pour racine (config/territoire, .env absent).
WORKDIR /app/backend
COPY backend/ /app/backend/
COPY config/ /app/config/
COPY infra/worker/ /app/infra/worker/

ENV PYTHONPATH=/app/backend \
    UNIWORK_DATA_DIR=/donnees

RUN useradd --uid 10001 --home-dir /app --no-create-home --shell /usr/sbin/nologin uniwork \
 && mkdir -p /donnees && chown uniwork /donnees
USER uniwork

EXPOSE 8000
# --root-path /api : Caddy sert l'API sous /api (prefixe retire), /api/docs pointe sur /api/openapi.json.
# --timeout-keep-alive 130 : plus long que les connexions gardees par Caddy (2 min par defaut) et par Next (5 s) ;
# a 5 s (defaut d'uvicorn), une connexion reutilisee a l'instant ou uvicorn la ferme est coupee (ECONNRESET).
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--root-path", "/api", "--proxy-headers", "--forwarded-allow-ips", "*", "--timeout-keep-alive", "130"]
