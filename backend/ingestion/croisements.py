"""Croisements précalculés (PostGIS, Lambert-93), par commune, dans la transaction de publication.

- parcelle_zone : part de chaque zone d'urbanisme (m² et %) ;
- parcelle_batiment : bâtiments (cadastre et BD TOPO) ;
- parcelle_contrainte : zones inondables, servitudes, prescriptions ; surfaces -> m² et %,
  lignes -> longueur traversée, points -> ponctuel ;
- mutation_parcelle.parcelle_connue : la parcelle vendue existe-t-elle au cadastre publié ?

Méthode : ST_Intersects (index GiST) puis ST_Intersection et ST_Area ; une parcelle entièrement
couverte (ST_CoveredBy) prend sa propre surface sans calcul d'intersection. Les grands polygones
(zones, aléas, servitudes) sont découpés par ST_Subdivide pour borner le coût des intersections ;
les morceaux sont ensuite resommés par objet. Recouvrement / contact : voir ingestion.parametres.

Parcelles et bâtiments de la commune sont d'abord copiés dans des tables temporaires indexées
et analysées. Constaté à la montée en charge (palier P1, Joué-lès-Tours) : la commune vient d'être
insérée dans la transaction, les statistiques des tables partagées ne la connaissent pas encore,
PostgreSQL l'estime à une ligne et croise chaque parcelle avec chaque bâtiment par l'index
``code_insee`` (plus de 5 minutes au lieu de quelques secondes). Un ANALYZE des tables partagées
dans la transaction bloquerait les communes publiées en parallèle (verrou tenu jusqu'au COMMIT) ;
les tables temporaires n'appartiennent qu'à la session.
"""

from __future__ import annotations

from sqlalchemy import Connection, text

from ingestion.parametres import SEUIL_BRUIT_M2, SEUIL_BRUIT_PCT


def etat_intersection(m2: float, part_pct: float) -> str:
    """Miroir Python de la règle SQL (``ETAT_SQL``), pour les tests et la documentation."""
    return "recouvrement" if m2 > SEUIL_BRUIT_M2 and part_pct > SEUIL_BRUIT_PCT else "contact"


ETAT_SQL = "CASE WHEN {m2} > :bruit_m2 AND {pct} > :bruit_pct THEN 'recouvrement' ELSE 'contact' END"


def _surface_par_objet(table_morceaux: str, filtre_objets: str) -> str:
    """Sous-requête (parcelle_id, objet_id, m2) pour des polygones découpés en morceaux."""
    return f"""
        SELECT p.id AS parcelle_id, o.objet_id,
               sum(CASE WHEN ST_CoveredBy(p.geom, o.geom) THEN p.surface_geom_m2
                        ELSE ST_Area(ST_Intersection(p.geom, o.geom)) END) AS m2
        FROM _parcelles p JOIN {table_morceaux} o ON ST_Intersects(p.geom, o.geom)
        WHERE true {filtre_objets}
        GROUP BY p.id, o.objet_id
    """


def calculer(conn: Connection, insee: str, job_id: int | None) -> dict[str, int]:
    p = {"insee": insee, "job": job_id, "bruit_m2": SEUIL_BRUIT_M2, "bruit_pct": SEUIL_BRUIT_PCT}
    x = lambda sql: conn.execute(text(sql), p)  # noqa: E731
    stats: dict[str, int] = {}

    for table in ("parcelle_zone", "parcelle_batiment", "parcelle_contrainte"):
        x(f"DELETE FROM {table} WHERE parcelle_id IN (SELECT id FROM parcelle WHERE code_insee = :insee)")

    x("""CREATE TEMP TABLE _parcelles ON COMMIT DROP AS
         SELECT id, geom, surface_geom_m2 FROM parcelle WHERE code_insee = :insee""")
    x("CREATE INDEX ON _parcelles USING gist (geom)")
    x("CREATE INDEX ON _parcelles (id)")
    x("ANALYZE _parcelles")
    x("""CREATE TEMP TABLE _bati ON COMMIT DROP AS
         SELECT id, origine, geom FROM batiment WHERE code_insee = :insee""")
    x("CREATE INDEX ON _bati USING gist (geom)")
    x("ANALYZE _bati")

    # --- zones d'urbanisme -------------------------------------------------------------------
    x("""CREATE TEMP TABLE _zones ON COMMIT DROP AS
         SELECT id AS objet_id, ST_Subdivide(geom, 256) AS geom FROM zone_urba WHERE code_insee = :insee""")
    x("CREATE INDEX ON _zones USING gist (geom)")
    x("ANALYZE _zones")
    stats["parcelle_zone"] = x(f"""
        INSERT INTO parcelle_zone (parcelle_id, zone_id, famille, intersection_m2, part_pct, etat, import_job_id)
        SELECT s.parcelle_id, s.objet_id, z.famille, round(s.m2::numeric, 2),
               round((100 * s.m2 / p.surface_geom_m2)::numeric, 3),
               {ETAT_SQL.format(m2="s.m2", pct="100 * s.m2 / p.surface_geom_m2")}, :job
        FROM ({_surface_par_objet("_zones", "")}) s
        JOIN _parcelles p ON p.id = s.parcelle_id JOIN zone_urba z ON z.id = s.objet_id
        WHERE p.surface_geom_m2 > 0
    """).rowcount

    # --- bâtiments (petits polygones : pas de découpage) ------------------------------------
    stats["parcelle_batiment"] = x(f"""
        INSERT INTO parcelle_batiment (parcelle_id, batiment_id, origine, intersection_m2, part_pct, etat, import_job_id)
        SELECT s.pid, s.bid, s.origine, round(s.m2::numeric, 2), round((100 * s.m2 / s.surf)::numeric, 3),
               {ETAT_SQL.format(m2="s.m2", pct="100 * s.m2 / s.surf")}, :job
        FROM (
          SELECT p.id AS pid, b.id AS bid, b.origine, p.surface_geom_m2 AS surf,
                 CASE WHEN ST_CoveredBy(b.geom, p.geom) THEN ST_Area(b.geom)
                      ELSE ST_Area(ST_Intersection(p.geom, b.geom)) END AS m2
          FROM _parcelles p JOIN _bati b ON ST_Intersects(p.geom, b.geom)
          WHERE p.surface_geom_m2 > 0
        ) s
    """).rowcount

    # --- contraintes surfaciques : zones inondables, servitudes et prescriptions surfaciques ---
    x("""CREATE TEMP TABLE _contraintes ON COMMIT DROP AS
         SELECT 'zone_risque'::text AS type_objet, id AS objet_id, ST_Subdivide(geom, 256) AS geom
           FROM zone_risque WHERE code_insee = :insee
         UNION ALL
         SELECT 'servitude', id, ST_Subdivide(geom, 256) FROM servitude
          WHERE code_insee = :insee AND ST_Dimension(geom) = 2
         UNION ALL
         SELECT 'prescription', id, ST_Subdivide(geom, 256) FROM prescription
          WHERE code_insee = :insee AND ST_Dimension(geom) = 2""")
    x("CREATE INDEX ON _contraintes USING gist (geom)")
    x("ANALYZE _contraintes")
    surfaces = f"""
        SELECT p.id AS parcelle_id, o.type_objet, o.objet_id,
               sum(CASE WHEN ST_CoveredBy(p.geom, o.geom) THEN p.surface_geom_m2
                        ELSE ST_Area(ST_Intersection(p.geom, o.geom)) END) AS m2
        FROM _parcelles p JOIN _contraintes o ON ST_Intersects(p.geom, o.geom)
        WHERE p.surface_geom_m2 > 0
        GROUP BY p.id, o.type_objet, o.objet_id
    """
    stats["parcelle_contrainte_surfacique"] = x(f"""
        INSERT INTO parcelle_contrainte (parcelle_id, type_objet, objet_id, categorie, niveau, intersection_m2,
                                         part_pct, etat, import_job_id)
        SELECT s.parcelle_id, s.type_objet, s.objet_id,
               coalesce(r.categorie, sv.categorie, 'prescription_' || ps.typepsc),
               coalesce(r.niveau, ps.stypepsc),
               round(s.m2::numeric, 2), round((100 * s.m2 / p.surface_geom_m2)::numeric, 3),
               {ETAT_SQL.format(m2="s.m2", pct="100 * s.m2 / p.surface_geom_m2")}, :job
        FROM ({surfaces}) s JOIN _parcelles p ON p.id = s.parcelle_id
        LEFT JOIN zone_risque r ON s.type_objet = 'zone_risque' AND r.id = s.objet_id
        LEFT JOIN servitude sv ON s.type_objet = 'servitude' AND sv.id = s.objet_id
        LEFT JOIN prescription ps ON s.type_objet = 'prescription' AND ps.id = s.objet_id
    """).rowcount

    # --- contraintes linéaires et ponctuelles (servitudes, prescriptions) ---------------------
    stats["parcelle_contrainte_lineaire_ponctuelle"] = x("""
        INSERT INTO parcelle_contrainte (parcelle_id, type_objet, objet_id, categorie, niveau, longueur_m,
                                         etat, import_job_id)
        SELECT p.id, o.type_objet, o.id, o.categorie, o.niveau,
               CASE WHEN o.dim = 1 THEN round(ST_Length(ST_Intersection(p.geom, o.geom))::numeric, 2) END,
               CASE WHEN o.dim = 0 THEN 'ponctuel'
                    WHEN ST_Length(ST_Intersection(p.geom, o.geom)) > :bruit_m2 THEN 'traverse'
                    ELSE 'contact' END,
               :job
        FROM _parcelles p JOIN (
          SELECT 'servitude'::text AS type_objet, id, categorie, NULL::text AS niveau, geom, ST_Dimension(geom) AS dim
            FROM servitude WHERE code_insee = :insee AND ST_Dimension(geom) < 2
          UNION ALL
          SELECT 'prescription', id, 'prescription_' || typepsc, stypepsc, geom, ST_Dimension(geom)
            FROM prescription WHERE code_insee = :insee AND ST_Dimension(geom) < 2
        ) o ON ST_Intersects(p.geom, o.geom)
        ON CONFLICT (parcelle_id, type_objet, objet_id) DO NOTHING
    """).rowcount

    # --- DVF : la parcelle vendue est-elle au cadastre publié ? -------------------------------
    stats["mutation_parcelle_mises_a_jour"] = x("""
        UPDATE mutation_parcelle mp SET parcelle_connue = EXISTS (SELECT 1 FROM parcelle p WHERE p.id = mp.parcelle_id)
        FROM mutation m WHERE m.id = mp.mutation_id AND m.code_insee = :insee
    """).rowcount
    return stats
