"""Tableau de bord des usages : collecte, indicateurs (cahier des charges v1.0, sections 03, 04, 07 et 08)
et routes de lecture réservées aux administrateurs.

Les cas du cahier des charges sont rejoués au niveau du calcul : T04 (4 actions, 3 sessions, 2 jours
actifs, rejeu dédupliqué), T05 (deux comptes, un client, un jour client), l'exemple des 70 actions de la
page 4 (57,1 % et 25 % ; filtre sur les exports, T06), les changements d'heure de mars et d'octobre et la
référence nulle (T07), puis 401 / 403 / 200 sur chaque route (T01).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import indicateurs as ind
from app import usage
from tests.api.conftest import MDP

pytestmark = pytest.mark.db

PARIS = ZoneInfo("Europe/Paris")
DEPUIS = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)  # activation des comptes des scénarios
ROUTES_ADMIN = ["/admin/usage/summary", "/admin/usage/series", "/admin/usage/features", "/admin/clients",
                "/admin/clients/1/usage", "/admin/users", "/admin/users/1/usage", "/admin/audit"]


def paris(annee: int, mois: int, jour: int, heure: int = 9, minute: int = 0) -> datetime:
    return datetime(annee, mois, jour, heure, minute, tzinfo=PARIS)


@pytest.fixture
def vierge(moteur):
    """Tables du tableau de bord vides ; collecte ouverte depuis le 1er janvier 2025 (périodes couvertes)."""
    with moteur.begin() as conn:
        conn.execute(text("TRUNCATE app.client, app.compte, app.session, app.usage_perte, app.usage_collecte "
                          "RESTART IDENTITY CASCADE"))
        conn.execute(text("INSERT INTO app.usage_collecte (debut) VALUES ('2025-01-01T00:00:00Z')"))
    usage._pertes_en_attente.clear()
    return moteur


def organisation(conn, libelle: str) -> int:
    return conn.execute(text("INSERT INTO app.client (libelle) VALUES (:l) RETURNING id"), {"l": libelle}).scalar_one()


def compte(conn, identifiant: str, client_id: int | None = None, *, role: str = "utilisateur", test: bool = False,
           active_le: datetime = DEPUIS, statut: str = "actif") -> int:
    """Compte daté : statut ``statut`` depuis ``active_le`` (historique réécrit à cette date)."""
    ident = conn.execute(text("""
        INSERT INTO app.compte (identifiant, hash_mdp, role, client_id, test, statut, cree_le, active_le)
        VALUES (:i, :h, :r, :c, :t, :s, :d, :a) RETURNING id"""), {
        "i": identifiant, "h": None if statut == "en_attente" else "x", "r": role, "c": client_id, "t": test,
        "s": statut, "d": active_le, "a": None if statut == "en_attente" else active_le}).scalar_one()
    conn.execute(text("UPDATE app.compte_statut SET depuis = :d WHERE compte_id = :c"), {"d": active_le, "c": ident})
    return ident


def action(conn, compte_id: int, type_: str, instant: datetime, action_id=None, **attributs) -> str:
    return usage.enregistrer(conn, compte_id, type_, action_id, attributs or None, horodatage=instant)


# --- collecte ---------------------------------------------------------------------------------------

def test_t04_quatre_actions_trois_sessions_deux_jours_rejeu_deduplique(vierge):
    lundi, vendredi = date(2026, 11, 30), date(2026, 12, 4)
    dernier = uuid.uuid4()
    with vierge.begin() as conn:
        a = compte(conn, "marchand", organisation(conn, "Atlas"))
        issues = [action(conn, a, "search_run", paris(2026, 11, 30, 9, 0)),
                  action(conn, a, "fiche_open", paris(2026, 11, 30, 9, 10), origine="liste"),
                  action(conn, a, "search_run", paris(2026, 11, 30, 9, 40)),  # 30 min sans action : reprise
                  action(conn, a, "pdf_created", paris(2026, 12, 4, 10, 0), dernier)]
        issues.append(action(conn, a, "pdf_created", paris(2026, 12, 4, 10, 0), dernier))  # rejeu
    assert issues == ["enregistre"] * 4 + ["doublon"]
    per = ind.periode(lundi, lundi + timedelta(days=6))
    with vierge.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM app.usage_event")).scalar_one() == 4
        (u,) = ind.utilisateurs(conn, per)
        vue = ind.resume(conn, per)
        jours = ind.calendrier(conn, per, ind.Portee(compte_id=a))
    assert (u["actions"], u["sessions"], u["jours_actifs"]) == (4, 3, 2)
    assert u["regularite"] == 1 and u["jours_par_semaine"] == 0.5 and u["segment"] == "occasionnel"
    assert [(j["jour"], j["actions"], j["sessions"]) for j in jours] == [(lundi, 3, 2), (vendredi, 1, 1)]
    assert vue["sessions"]["valeur"] == 3 and vue["actions"]["valeur"] == 4
    assert vue["jours_actifs_moyens"]["valeur"] == 2.0


def test_connexion_seule_ni_session_ni_jour_actif(vierge):
    """T03 au niveau du calcul : une connexion, zéro session métier, zéro jour actif ; à accompagner."""
    with vierge.begin() as conn:
        a = compte(conn, "marchand", organisation(conn, "Atlas"), active_le=paris(2026, 11, 20))
        action(conn, a, "login_ok", paris(2026, 11, 30, 9))
    per = ind.periode(date(2026, 11, 30), date(2026, 12, 6))
    with vierge.connect() as conn:
        vue = ind.resume(conn, per)
        (u,) = ind.utilisateurs(conn, per)
    assert vue["connexions"]["valeur"] == 1 and vue["sessions"]["valeur"] == 0 and vue["utilisateurs_actifs"] == 0
    assert (u["sessions"], u["jours_actifs"], u["derniere_connexion"]) == (0, 0, paris(2026, 11, 30, 9))
    assert u["a_accompagner"] and vue["a_accompagner"] == 1 and vue["sans_premiere_action"] == 1


def test_erreur_de_collecte_comptee_sans_faire_echouer_l_action(vierge, monkeypatch):
    with vierge.begin() as conn:
        a = compte(conn, "marchand")
    with vierge.begin() as conn:
        conn.execute(text("INSERT INTO app.client (libelle) VALUES ('écrit par l''action métier')"))
        # Attribut hors contrat glissé jusqu'à la base : sa contrainte refuse l'événement (minimisation).
        monkeypatch.setattr(usage, "_valider", lambda *_: (uuid.uuid4(), {"filtre": "texte libre"}))
        assert usage.enregistrer(conn, a, "search_run") == "perdu"
        monkeypatch.undo()
        assert usage.enregistrer(conn, a, "type_inconnu") == "perdu"
        assert usage.enregistrer(conn, a, "fiche_open", attributs={"origine": "presse-papiers"}) == "perdu"
        assert usage.enregistrer(conn, 999_999, "search_run") == "perdu"  # compte inconnu
        assert usage.enregistrer(conn, a, "search_run", attributs={"resultat_vide": True}) == "enregistre"
    with vierge.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM app.client")).scalar_one() == 1  # l'action est validée
        assert conn.execute(text("SELECT count(*) FROM app.usage_event")).scalar_one() == 1
        motifs = dict(conn.execute(text("SELECT motif, sum(nombre) FROM app.usage_perte GROUP BY motif")).all())
        aujourd_hui = ind.jour_local(ind.maintenant())
        couv = ind.cadre(conn, ind.periode(aujourd_hui, aujourd_hui))["couverture"]
    assert motifs == {"erreur_base:IntegrityError": 1, "type_inconnu": 1, "origine_inconnue": 1, "compte_inconnu": 1}
    assert couv["statut"] == "incomplete" and couv["pertes"] == 4


def test_perte_non_ecrite_gardee_puis_ecrite_avec_l_evenement_suivant(vierge):
    usage._pertes_en_attente["erreur_base:OperationalError"] = [2, datetime(2026, 12, 1, 8, tzinfo=timezone.utc)]
    with vierge.begin() as conn:
        assert usage.enregistrer(conn, compte(conn, "marchand"), "map_select") == "enregistre"
    with vierge.connect() as conn:
        assert conn.execute(text("SELECT motif, nombre, horodatage FROM app.usage_perte")).one() == (
            "erreur_base:OperationalError", 2, datetime(2026, 12, 1, 8, tzinfo=timezone.utc))
    assert usage._pertes_en_attente == {}


def test_statut_historise_et_activation_posee_par_la_base(vierge):
    with vierge.begin() as conn:
        c = conn.execute(text("INSERT INTO app.compte (identifiant, statut) VALUES ('invite', 'en_attente') "
                              "RETURNING id")).scalar_one()
        assert conn.execute(text("SELECT actif, active_le FROM app.compte WHERE id = :c"), {"c": c}).one() == (
            False, None)
        conn.execute(text("UPDATE app.compte SET hash_mdp = 'x', statut = 'actif' WHERE id = :c"), {"c": c})
    with vierge.begin() as conn:
        premiere = conn.execute(text("SELECT active_le FROM app.compte WHERE id = :c"), {"c": c}).scalar_one()
        conn.execute(text("UPDATE app.compte SET statut = 'suspendu' WHERE id = :c"), {"c": c})
    with vierge.begin() as conn:
        conn.execute(text("UPDATE app.compte SET statut = 'actif' WHERE id = :c"), {"c": c})
    with vierge.connect() as conn:
        etat = conn.execute(text("SELECT actif, active_le FROM app.compte WHERE id = :c"), {"c": c}).one()
        historique = conn.execute(text("SELECT statut FROM app.compte_statut WHERE compte_id = :c ORDER BY id"),
                                  {"c": c}).scalars().all()
    assert premiere is not None and etat == (True, premiere)  # la réactivation ne change pas la date
    assert historique == ["en_attente", "actif", "suspendu", "actif"]


# --- indicateurs ------------------------------------------------------------------------------------

def test_t05_deux_comptes_un_client_un_jour_client(vierge):
    with vierge.begin() as conn:
        atlas = organisation(conn, "Atlas")
        a, b = compte(conn, "a.durand", atlas), compte(conn, "b.lefevre", atlas)
        action(conn, a, "map_select", paris(2026, 12, 7, 9))
        action(conn, b, "map_select", paris(2026, 12, 7, 15))
        action(conn, b, "fiche_open", paris(2026, 12, 7, 15, 2), origine="carte")  # une seule action
    per = ind.periode(date(2026, 12, 7), date(2026, 12, 7))
    with vierge.connect() as conn:
        vue = ind.resume(conn, per)
        (ligne,) = ind.clients(conn, per)
        usage_ = ind.fonctions(conn, per)
    assert (vue["utilisateurs"]["actifs"], vue["utilisateurs"]["eligibles"]) == (2, 2)
    assert (vue["clients"]["actifs"], vue["clients"]["eligibles"]) == (1, 1)
    assert (ligne["actifs"], ligne["eligibles"], ligne["jours_actifs"], ligne["sessions"]) == (2, 2, 1, 2)
    volumes = {f["fonction"]: f["volume"] for f in usage_["fonctions"]}
    assert volumes["carte"] == 2 and volumes["fiches"] == 1 and usage_["total_actions"] == 3
    assert vue["jours_actifs_moyens"]["valeur"] == 1.0


def test_exemple_70_actions_page_4(vierge):
    """40 recherches dont 10 vides, 25 fiches, 5 exports : 57,1 % de recherches, 25 % de recherches vides."""
    with vierge.begin() as conn:
        a = compte(conn, "marchand", organisation(conn, "Atlas"))
        instant = paris(2026, 12, 1, 9)
        for i in range(40):
            action(conn, a, "search_run", instant + timedelta(minutes=i), resultat_vide=i < 10)
        for i in range(25):
            action(conn, a, "fiche_open", instant + timedelta(minutes=40 + i), origine="liste")
        for i, type_ in enumerate(("pdf_created", "pdf_created", "pdf_created", "list_export", "list_export")):
            action(conn, a, type_, instant + timedelta(minutes=70 + i))
    per = ind.periode(date(2026, 12, 1), date(2026, 12, 7))
    with vierge.connect() as conn:
        tout = ind.fonctions(conn, per)
        exports = ind.fonctions(conn, per, ind.Portee(fonction="exports"))
    parts = {f["fonction"]: f["part"] for f in tout["fonctions"]}
    assert tout["total_actions"] == 70 and round(parts["recherche"] * 100, 1) == 57.1
    assert round(tout["recherches"]["taux_vides"] * 100, 1) == 25.0
    assert tout["dominante"] == ["recherche"]
    # T06 : après filtrage sur les exports, cinq exports (PDF et listes séparés), même taux de recherches vides.
    (ligne,) = exports["fonctions"]
    assert (ligne["fonction"], ligne["volume"], exports["actions_filtrees"], exports["total_actions"]) == (
        "exports", 5, 5, 70)
    assert {t["type"]: t["volume"] for t in ligne["types"]} == {"pdf_created": 3, "list_export": 2}
    assert exports["recherches"]["taux_vides"] == 0.25


def test_fonction_dominante_ex_aequo():
    assert ind.dominantes({"recherche": 4, "fiches": 4, "exports": 1}) == ["recherche", "fiches"]
    assert ind.dominantes({}) == [] and ind.dominantes({"carte": 0}) == []


@pytest.mark.parametrize("instants, jour_attendu, duree_h", [
    # 29 mars 2026 : 23 h (CET → CEST à 2 h). 23 h 30 la veille, puis 0 h 30, 23 h 30 le jour même, 0 h 30 le lendemain.
    (["2026-03-28T22:30Z", "2026-03-28T23:30Z", "2026-03-29T21:30Z", "2026-03-29T22:30Z"], date(2026, 3, 29), 23),
    # 25 octobre 2026 : 25 h (CEST → CET à 3 h).
    (["2026-10-24T21:30Z", "2026-10-24T22:30Z", "2026-10-25T22:30Z", "2026-10-25T23:30Z"], date(2026, 10, 25), 25),
])
def test_changement_d_heure_chaque_evenement_a_sa_date_locale(vierge, instants, jour_attendu, duree_h):
    with vierge.begin() as conn:
        a = compte(conn, "marchand", active_le=datetime(2026, 1, 1, tzinfo=timezone.utc))
        for i in instants:
            action(conn, a, "search_run", datetime.fromisoformat(i.replace("Z", "+00:00")))
    veille, lendemain = jour_attendu - timedelta(days=1), jour_attendu + timedelta(days=1)
    jour = ind.periode(jour_attendu, jour_attendu)
    assert jour.fin - jour.debut == timedelta(hours=duree_h)
    with vierge.connect() as conn:
        points = ind.serie(conn, ind.periode(veille, lendemain))
        (u,) = ind.utilisateurs(conn, jour)
    assert [(p["du"], p["actions"]) for p in points] == [(veille, 1), (jour_attendu, 2), (lendemain, 1)]
    assert (u["actions"], u["jours_actifs"]) == (2, 1)


def test_reference_nulle_et_comparaison_desactivee():
    assert ind.evolution(0, 0, True)["libelle"] == "Aucun usage"
    assert ind.evolution(5, 0, True)["libelle"] == "Nouveau" and ind.evolution(5, 0, True)["variation"] is None
    assert ind.evolution(6, 4, True)["variation"] == 0.5 and ind.evolution(6, 4, True)["difference"] == 2
    assert ind.evolution(6, 4, False) == {"disponible": False, "precedent": None, "difference": None,
                                          "variation": None, "libelle": None}


def test_reference_nulle_dans_la_vue_d_ensemble(vierge):
    with vierge.begin() as conn:
        a = compte(conn, "marchand", organisation(conn, "Atlas"))
        action(conn, a, "search_run", paris(2026, 12, 2, 10))
    with vierge.connect() as conn:
        vue = ind.resume(conn, ind.periode(date(2026, 12, 1), date(2026, 12, 7)))
    assert vue["cadre"]["comparaison"] and vue["sessions"]["evolution"]["libelle"] == "Nouveau"
    assert vue["connexions"]["evolution"]["libelle"] == "Aucun usage"


def test_collecte_absente_avant_la_periode_desactive_les_comparaisons(vierge):
    """T07 : période précédente non couverte → aucun pourcentage ; période sans collecte → indisponible."""
    with vierge.begin() as conn:
        conn.execute(text("UPDATE app.usage_collecte SET debut = :d"), {"d": paris(2026, 12, 4, 0)})
        a = compte(conn, "marchand", organisation(conn, "Atlas"), active_le=paris(2026, 11, 1))
        action(conn, a, "search_run", paris(2026, 12, 5, 10))
    with vierge.connect() as conn:
        vue = ind.resume(conn, ind.periode(date(2026, 12, 1), date(2026, 12, 7)))
        avant = ind.cadre(conn, ind.periode(date(2026, 11, 1), date(2026, 11, 7)))
        (u,) = ind.utilisateurs(conn, ind.periode(date(2026, 12, 1), date(2026, 12, 7)))
    cadre = vue["cadre"]
    assert not cadre["comparaison"] and cadre["comparaison_motif"]
    assert cadre["couverture"]["statut"] == "incomplete" and cadre["couverture_precedente"]["statut"] == "indisponible"
    assert cadre["couverture"]["plages_non_couvertes"] == [{"debut": paris(2026, 12, 1, 0),
                                                             "fin": paris(2026, 12, 4, 0)}]
    assert vue["sessions"]["evolution"] == ind.evolution(1, 0, False)
    assert avant["couverture"]["statut"] == "indisponible"
    assert u["historique_incomplet"]  # activé avant le début de la collecte


def test_adoption_selon_le_statut_a_la_fin_de_la_periode_et_exclusions(vierge):
    fin = date(2026, 12, 7)
    with vierge.begin() as conn:
        atlas = organisation(conn, "Atlas")
        actif = compte(conn, "actif", atlas)
        suspendu = compte(conn, "suspendu", atlas)
        conn.execute(text("UPDATE app.compte SET statut = 'suspendu' WHERE id = :c"), {"c": suspendu})
        conn.execute(text("UPDATE app.compte_statut SET depuis = :d WHERE compte_id = :c AND statut = 'suspendu'"),
                     {"d": paris(2026, 12, 3), "c": suspendu})
        compte(conn, "tardif", atlas, active_le=paris(2026, 12, 9))  # activé après la fin
        compte(conn, "invite", atlas, statut="en_attente", active_le=paris(2026, 12, 6))
        recette = compte(conn, "recette-e2e", atlas, test=True)
        chef = compte(conn, "chef", role="admin")
        for c in (actif, suspendu, recette, chef):
            action(conn, c, "search_run", paris(2026, 12, 2, 10))
    with vierge.connect() as conn:
        vue = ind.resume(conn, ind.periode(date(2026, 12, 1), fin))
        lignes = {u["identifiant"]: u for u in ind.utilisateurs(conn, ind.periode(date(2026, 12, 1), fin))}
    assert vue["utilisateurs"] == {**vue["utilisateurs"], "actifs": 1, "eligibles": 1, "taux": 1.0}
    assert vue["utilisateurs_actifs"] == 2  # le compte suspendu a agi, mais n'est plus éligible
    assert vue["invitations_en_attente"] == 1 and lignes["invite"]["segment"] is None
    assert set(lignes) == {"actif", "suspendu", "tardif", "invite"}  # ni admin ni compte de test


def test_adoption_sans_compte_eligible(vierge):
    with vierge.connect() as conn:
        vue = ind.resume(conn, ind.periode(date(2026, 12, 1), date(2026, 12, 7)))
    assert vue["utilisateurs"]["taux"] is None and vue["clients"]["taux"] is None
    assert vue["jours_actifs_moyens"]["valeur"] is None and vue["recherches"]["taux_vides"] is None


def test_segments_regularite_et_fenetres_glissantes(vierge):
    au = date(2026, 12, 7)
    with vierge.begin() as conn:
        atlas = organisation(conn, "Atlas")
        frequent, regulier = compte(conn, "frequent", atlas), compte(conn, "regulier", atlas)
        compte(conn, "inactif", atlas)
        recent = compte(conn, "recent", atlas, active_le=paris(2026, 11, 25))
        # 12 jours sur 28 répartis dans les quatre blocs de 7 jours (1er-7 déc., 24-30, 17-23, 10-16 nov.)
        for jour in (date(2026, 12, d) for d in (7, 6, 5, 4, 3, 2)):
            action(conn, frequent, "search_run", paris(jour.year, jour.month, jour.day, 10))
        for d in (30, 29, 28, 20, 19, 12):
            action(conn, frequent, "search_run", paris(2026, 11, d, 10))
        for jour in (au - timedelta(days=j) for j in (0, 1, 2, 9)):  # deux blocs
            action(conn, regulier, "fiche_open", paris(jour.year, jour.month, jour.day, 11), origine="liste")
        action(conn, recent, "map_select", paris(2026, 11, 26, 9))
    with vierge.connect() as conn:
        vue = ind.resume(conn, ind.periode(au - timedelta(days=27), au))
        lignes = {u["identifiant"]: u for u in ind.utilisateurs(conn, ind.periode(au - timedelta(days=27), au))}
    assert vue["segments"]["comptes"] == {"inactif": 1, "occasionnel": 1, "regulier": 1, "frequent": 1}
    assert vue["segments"]["dont_recents"]["occasionnel"] == 1
    assert lignes["frequent"]["regularite"] == 4 and lignes["frequent"]["jours_par_semaine"] == 3.0
    assert lignes["regulier"]["regularite"] == 2 and lignes["recent"]["recent"]
    assert [(f["jours"], f["actifs"]) for f in vue["fenetres"]] == [(1, 2), (7, 2), (30, 3)]


# --- routes -----------------------------------------------------------------------------------------

@pytest.fixture
def api(application, vierge):
    from app.comptes import creer_compte

    creer_compte(vierge, "chef", MDP)  # premier compte : administrateur
    creer_compte(vierge, "marchand", MDP, "utilisateur")
    return application


def connecter(c: TestClient, identifiant: str) -> TestClient:
    assert c.post("/auth/connexion", json={"identifiant": identifiant, "mot_de_passe": MDP}).status_code == 200
    return c


def test_routes_admin_401_sans_session_403_pour_un_client(api):
    with TestClient(api) as anonyme, TestClient(api) as client:
        connecter(client, "marchand")
        for route in ROUTES_ADMIN:
            assert anonyme.get(route).status_code == 401, route
            assert client.get(route).status_code == 403, route


def test_routes_admin_rendent_bornes_fuseau_fraicheur_et_couverture(api, vierge):
    with vierge.begin() as conn:
        atlas = organisation(conn, "Atlas")
        marchand = conn.execute(text("UPDATE app.compte SET client_id = :c, active_le = :d "
                                     "WHERE identifiant = 'marchand' RETURNING id"), {"c": atlas, "d": DEPUIS}
                                ).scalar_one()
        conn.execute(text("UPDATE app.compte_statut SET depuis = :d"), {"d": DEPUIS})  # activés de longue date
        hier = ind.jour_local(ind.maintenant()) - timedelta(days=1)
        instant = datetime.combine(hier, datetime.min.time(), tzinfo=PARIS) + timedelta(hours=9)
        for i in range(40):
            action(conn, marchand, "search_run", instant + timedelta(minutes=i), resultat_vide=i < 10)
        for i in range(25):
            action(conn, marchand, "fiche_open", instant + timedelta(minutes=40 + i), origine="carte")
        for i in range(5):
            action(conn, marchand, "list_export", instant + timedelta(minutes=70 + i))
        conn.execute(text("INSERT INTO app.admin_audit (horodatage, admin_id, action, cible, resultat) "
                          "SELECT :h, id, 'client.creer', 'client:Atlas', 'succes' FROM app.compte "
                          "WHERE role = 'admin'"), {"h": instant})
    with TestClient(api) as admin:
        connecter(admin, "chef")
        reponses = {r: admin.get(r.replace("/1/", f"/{atlas if 'clients' in r else marchand}/"))
                    for r in ROUTES_ADMIN}
        filtre = admin.get("/admin/usage/features", params={"feature": "exports"}).json()
        refus = [admin.get("/admin/usage/summary", params=p).status_code for p in (
            {"from": "2026-12-07", "to": "2026-12-01"}, {"to": "2999-01-01"}, {"feature": "tuiles"})]
        absents = [admin.get(r).status_code for r in ("/admin/clients/999/usage", "/admin/users/999/usage")]
    for route, r in reponses.items():
        assert r.status_code == 200, (route, r.text)
        cadre = r.json()["cadre"]
        assert cadre["fuseau"] == "Europe/Paris" and cadre["periode"]["jours"] == 28
        assert cadre["periode"]["au"] == hier.isoformat()
        assert cadre["couverture"]["statut"] == "complete" and cadre["fraicheur"]["dernier_evenement_le"]
    resume = reponses["/admin/usage/summary"].json()
    assert resume["utilisateurs"]["actifs"] == 1 and resume["actions"]["valeur"] == 70
    assert resume["recherches"]["taux_vides"] == 0.25
    assert reponses["/admin/clients"].json()["elements"][0]["fonction_dominante"] == ["recherche"]
    assert reponses["/admin/audit"].json()["elements"][0]["admin"] == "chef"
    assert [(f["fonction"], f["volume"]) for f in filtre["fonctions"]] == [("exports", 5)]
    assert refus == [422, 422, 422] and absents == [404, 404]


# --- démonstration ----------------------------------------------------------------------------------

def test_demonstration_proche_de_la_maquette_puis_retiree(vierge):
    from app import demo

    with vierge.begin() as conn:
        conn.execute(text("TRUNCATE app.usage_collecte"))  # seule la plage de la démonstration couvre
    n = demo.creer(vierge, "mot-de-passe-de-demo")
    assert (n["organisations"], n["administrateurs"], n["comptes"]) == (3, 2, 8) and n["evenements"] > 300
    per = ind.periode()
    with vierge.connect() as conn:
        lignes = {c["libelle"]: c for c in ind.clients(conn, per)}
        vue = ind.resume(conn, per)
        journal_total, _ = ind.journal(conn, ind.periode(per.au - timedelta(days=91), per.au + timedelta(days=1)))
        journal_periode, lignes_journal = ind.journal(conn, per)
    hier = per.au
    assert {k: (v["actifs"], v["eligibles"], v["jours_actifs"], v["sessions"], v["fonction_dominante"])
            for k, v in lignes.items()} == {"Atlas": (3, 4, 15, 34, ["recherche"]), "Rive": (1, 2, 2, 3, ["fiches"]),
                                            "Orme": (0, 1, 0, 0, [])}
    assert ind.jour_local(lignes["Atlas"]["dernier_usage"]) == hier
    assert ind.jour_local(lignes["Rive"]["dernier_usage"]) == hier - timedelta(days=8)  # il y a 9 jours
    assert lignes["Orme"]["dernier_usage"] is None and not lignes["Orme"]["historique_incomplet"]
    assert lignes["Orme"]["invitations_en_attente"] == 1 and vue["invitations_en_attente"] == 1
    assert vue["cadre"]["comparaison"] and vue["cadre"]["couverture"]["statut"] == "complete"
    assert journal_total == 13  # 3 organisations, 7 invitations acceptées, 2 doublons refusés, 1 en attente
    assert journal_periode == 2 and {l["admin"] for l in lignes_journal} == {"claire.martin.demo", "hugo.bernard.demo"}

    assert demo.retirer(vierge) == {"comptes": 10, "organisations": 3, "plages": 1}
    with vierge.connect() as conn:
        restes = conn.execute(text("SELECT (SELECT count(*) FROM app.compte), (SELECT count(*) FROM app.client), "
                                   "(SELECT count(*) FROM app.usage_event), (SELECT count(*) FROM app.admin_audit)")
                              ).one()
    assert tuple(restes) == (0, 0, 0, 0)
