#!/bin/sh
# Premiere initialisation du volume de donnees PostgreSQL de la pile Docker (image postgis/postgis).
# Lance une seule fois par l'entrypoint officiel, apres 10_postgis.sh, sur un volume vide.
#   uniwork      proprietaire de la base : migrations et import (worker). Ni superutilisateur,
#                ni CREATEDB, ni CREATEROLE.
#   uniwork_api  role de l'API : CONNECT seulement ; ses droits de lecture/ecriture sont poses
#                par infra/worker/preparer_base.py apres les migrations.
# Les mots de passe viennent de infra/.env (jamais du depot) ; psql les cite lui-meme (:'var').
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v mdp_proprio="$UNIWORK_PROPRIO_MDP" -v mdp_api="$UNIWORK_API_MDP" <<'SQL'
CREATE ROLE uniwork LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'mdp_proprio';
CREATE ROLE uniwork_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'mdp_api';
CREATE DATABASE uniwork OWNER uniwork;
-- Ni connexion ni table temporaire pour les autres roles ; l'API se connecte, sans plus.
REVOKE ALL ON DATABASE uniwork FROM PUBLIC;
GRANT CONNECT ON DATABASE uniwork TO uniwork_api;
\connect uniwork
-- PostGIS n'est pas une extension "trusted" : creee ici par le superutilisateur, une fois.
SET client_min_messages = warning;
CREATE EXTENSION IF NOT EXISTS postgis;
SQL
echo "[uniwork] roles uniwork et uniwork_api, base uniwork et PostGIS crees"
