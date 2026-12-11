# Base PostGIS de la pile (service db) : image officielle + script de premiere initialisation integre.
# Integre plutot que monte depuis le poste : la pile ne depend d'aucun partage de fichiers de l'hote
# (avec le moteur docker-vmm de Docker Desktop constate le 11/12/2026, un montage du poste bloque
# la creation du conteneur). Contexte de construction : infra/ (voir db.Dockerfile.dockerignore).
FROM postgis/postgis:16-3.5
COPY postgres/20-uniwork.sh /docker-entrypoint-initdb.d/20-uniwork.sh
