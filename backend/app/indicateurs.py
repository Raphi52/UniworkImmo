"""Indicateurs du tableau de bord des usages (cahier des charges v1.0, sections 03, 04 et 07).

Définitions retenues (exemples fictifs du cahier des charges rejoués par ``tests/api/test_indicateurs.py``) :

- action métier : tout événement sauf ``login_ok`` (une connexion indique un accès, pas un usage) ;
  administrateurs et comptes de test sont exclus de tous les calculs ;
- jour actif : date civile Europe/Paris, de minuit inclus au minuit suivant exclu. Les minuits sont
  calculés ici en instants UTC (jours de 23 h et de 25 h des changements d'heure compris) et PostgreSQL
  range chaque événement entre eux ; un client prend l'union des jours de ses comptes ;
- session métier : première action, ou reprise après au moins 30 minutes sans action du même compte
  (onglets regroupés) ; comptée le jour où elle commence, jamais assimilée à du temps travaillé ;
- adoption : comptes actifs parmi les comptes activés et non suspendus à la fin de la période, d'après
  l'historique des statuts ; sans compte éligible, le taux vaut ``None`` (l'écran affiche « — ») ;
- évolution : même nombre de jours juste avant ; référence nulle : « Nouveau », ou « Aucun usage » si
  les deux valent zéro ; désactivée si l'une des deux périodes n'est pas entièrement couverte par la
  collecte (plage manquante ou événements perdus) ;
- régularité : blocs de 7 jours actifs parmi les 4 des 28 jours finissant à la date choisie ; segments
  sur ces 28 jours : 0 jour inactif, 1 à 3 occasionnel, 4 à 11 régulier, 12 ou plus fréquent ;
- invitations en attente : état actuel des comptes, quelle que soit la période (une invitation envoyée
  aujourd'hui compte, alors que la période par défaut s'arrête hier).

Les lectures passent par les index (horodatage), (client_id, horodatage) et (compte_id, horodatage) ;
PostgreSQL agrège à la maille compte × jour (au plus quelques dizaines de milliers de lignes), Python
finit les unions d'ensembles.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text

from app.tables import SANS_ORGANISATION
from app.usage import FONCTION_DU_TYPE, FONCTIONS, LIBELLES_FONCTIONS, TYPES_METIER

FUSEAU = "Europe/Paris"
_TZ = ZoneInfo(FUSEAU)
PAUSE_SESSION = timedelta(minutes=30)
JOURS_PAR_DEFAUT = 28
JOURS_MAX = 366
JOURS_ACCOMPAGNEMENT = 7  # compte activé sans activité depuis 7 jours : « à accompagner »
SEGMENTS = ("inactif", "occasionnel", "regulier", "frequent")


# --- dates et périodes -----------------------------------------------------------------------------

def maintenant() -> datetime:
    return datetime.now(timezone.utc)


def minuit(jour: date) -> datetime:
    """Instant UTC du minuit Europe/Paris qui ouvre ``jour``."""
    return datetime.combine(jour, time(0), tzinfo=_TZ).astimezone(timezone.utc)


def jour_local(instant: datetime) -> date:
    return instant.astimezone(_TZ).date()


class PeriodeInvalide(ValueError):
    pass


@dataclass(frozen=True)
class Periode:
    """Jours civils ``du`` à ``au`` inclus, en Europe/Paris."""

    du: date
    au: date

    @property
    def jours(self) -> int:
        return (self.au - self.du).days + 1

    @property
    def debut(self) -> datetime:
        return minuit(self.du)

    @property
    def fin(self) -> datetime:  # exclue
        return minuit(self.au + timedelta(days=1))

    def precedente(self) -> Periode:
        return Periode(self.du - timedelta(days=self.jours), self.du - timedelta(days=1))

    def decrire(self) -> dict:
        return {"du": self.du, "au": self.au, "jours": self.jours, "debut_utc": self.debut, "fin_utc": self.fin}


def periode(du: date | None = None, au: date | None = None, aujourd_hui: date | None = None) -> Periode:
    """Période demandée ; par défaut les 28 derniers jours complets (jusqu'à hier inclus)."""
    aujourd_hui = aujourd_hui or jour_local(maintenant())
    if au is None:
        au = aujourd_hui - timedelta(days=1)
        if du is not None and du > au:
            au = du
    du = du or au - timedelta(days=JOURS_PAR_DEFAUT - 1)
    if du > au:
        raise PeriodeInvalide("la date de début (from) doit précéder la date de fin (to)")
    if au > aujourd_hui:
        raise PeriodeInvalide("la date de fin (to) ne peut pas dépasser aujourd'hui")
    if (au - du).days + 1 > JOURS_MAX:
        raise PeriodeInvalide(f"période de {JOURS_MAX} jours au plus")
    return Periode(du, au)


def segment(jours_sur_28: int) -> str:
    if jours_sur_28 == 0:
        return "inactif"
    if jours_sur_28 <= 3:
        return "occasionnel"
    if jours_sur_28 <= 11:
        return "regulier"
    return "frequent"


def regularite(jours: set[date], au: date) -> int:
    """Blocs de 7 jours avec activité parmi les 4 des 28 jours finissant à ``au`` (0 à 4)."""
    return len({(au - j).days // 7 for j in jours if 0 <= (au - j).days < 28})


def evolution(actuel: float | None, precedent: float | None, disponible: bool) -> dict:
    """Comparaison à la période précédente de même durée (``variation`` = (actuel − précédent) / précédent)."""
    if not disponible:
        return {"disponible": False, "precedent": None, "difference": None, "variation": None, "libelle": None}
    actuel, precedent = actuel or 0, precedent or 0
    sortie = {"disponible": True, "precedent": precedent, "difference": round(actuel - precedent, 4),
              "variation": None, "libelle": None}
    if precedent == 0:
        sortie["libelle"] = "Aucun usage" if actuel == 0 else "Nouveau"
    else:
        sortie["variation"] = round((actuel - precedent) / precedent, 4)
    return sortie


def dominantes(volumes: dict[str, int]) -> list[str]:
    """Fonction(s) qui comptent le plus d'actions métier, ex æquo compris ; vide sans action."""
    haut = max(volumes.values(), default=0)
    return [f for f in FONCTIONS if haut > 0 and volumes.get(f, 0) == haut]


# --- portée des calculs ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Portee:
    """Filtres communs : organisation, compte, fonction (clé de ``FONCTIONS`` ou type d'événement)."""

    client_id: int | None = None
    compte_id: int | None = None
    fonction: str | None = None
    inclure_tests: bool = False

    @property
    def types(self) -> tuple[str, ...]:
        if self.fonction is None:
            return TYPES_METIER
        return FONCTIONS.get(self.fonction, (self.fonction,))

    def sans_fonction(self) -> Portee:
        return replace(self, fonction=None)

    def comptes_sql(self) -> tuple[str, dict]:
        """Condition sur ``app.compte c`` : utilisateurs seulement, tests exclus sauf demande."""
        morceaux, params = ["c.role = 'utilisateur'"], {}
        if not self.inclure_tests:
            morceaux.append("NOT c.test")
        if self.client_id is not None:
            morceaux.append("c.client_id = :client_id")
            params["client_id"] = self.client_id
        if self.compte_id is not None:
            morceaux.append("c.id = :compte_id")
            params["compte_id"] = self.compte_id
        return " AND ".join(morceaux), params

    def evenements_sql(self, types: tuple[str, ...] | None = None) -> tuple[str, dict]:
        """Condition sur ``app.usage_event e`` joint à ``app.compte c`` (organisation au moment de l'action)."""
        morceaux, params = ["c.role = 'utilisateur'", "e.type = ANY(CAST(:types AS text[]))"], {
            "types": list(types or self.types)}
        if not self.inclure_tests:
            morceaux.append("NOT c.test")
        if self.client_id is not None:
            morceaux.append("e.client_id = :client_id")
            params["client_id"] = self.client_id
        if self.compte_id is not None:
            morceaux.append("e.compte_id = :compte_id")
            params["compte_id"] = self.compte_id
        return " AND ".join(morceaux), params


# --- couverture de la collecte ---------------------------------------------------------------------

@dataclass(frozen=True)
class Collecte:
    """Plages de collecte (``app.usage_collecte``) : hors d'elles, aucune absence d'usage n'est affirmée."""

    plages: tuple[tuple[datetime, datetime | None], ...]

    @classmethod
    def lire(cls, conn: Connection) -> Collecte:
        lignes = conn.execute(text("SELECT debut, fin FROM app.usage_collecte ORDER BY debut")).all()
        return cls(tuple((l.debut, l.fin) for l in lignes))

    @property
    def debut(self) -> datetime | None:
        return min((d for d, _ in self.plages), default=None)

    def trous(self, debut: datetime, fin: datetime) -> list[tuple[datetime, datetime]]:
        """Parties de [debut, fin[ couvertes par aucune plage."""
        trous, curseur = [], debut
        for d, f in sorted(self.plages):
            if curseur >= fin or d >= fin:
                break
            if f is not None and f <= curseur:
                continue
            if d > curseur:
                trous.append((curseur, d))
            curseur = fin if f is None else max(curseur, f)
        if curseur < fin:
            trous.append((curseur, fin))
        return trous

    def couverture(self, conn: Connection, debut: datetime, fin: datetime) -> dict:
        trous = self.trous(debut, fin)
        pertes = conn.execute(text(
            "SELECT coalesce(sum(nombre), 0) FROM app.usage_perte WHERE horodatage >= :d AND horodatage < :f"),
            {"d": debut, "f": fin}).scalar_one()
        total = (fin - debut).total_seconds()
        manque = sum((f - d).total_seconds() for d, f in trous)
        if manque >= total:
            statut = "indisponible"
        elif manque > 0 or pertes:
            statut = "incomplete"
        else:
            statut = "complete"
        return {"statut": statut, "debut_collecte": self.debut, "part_couverte": round(1 - manque / total, 4),
                "pertes": int(pertes), "plages_non_couvertes": [{"debut": d, "fin": f} for d, f in trous]}


def cadre(conn: Connection, per: Periode, collecte: Collecte | None = None) -> dict:
    """Bornes, fuseau, fraîcheur et couverture : rendus par chaque réponse du tableau de bord."""
    collecte = collecte or Collecte.lire(conn)
    prec = per.precedente()
    couv = collecte.couverture(conn, per.debut, per.fin)
    couv_prec = collecte.couverture(conn, prec.debut, prec.fin)
    motif = None
    if couv_prec["statut"] != "complete":
        motif = "période précédente non couverte par la collecte" if couv_prec["statut"] == "indisponible" \
            else "période précédente incomplète (collecte partielle ou événements perdus)"
    elif couv["statut"] != "complete":
        motif = "période incomplète (collecte partielle ou événements perdus)"
    dernier = conn.execute(text("SELECT max(horodatage) FROM app.usage_event")).scalar_one()
    return {
        "periode": per.decrire(), "periode_precedente": prec.decrire(), "fuseau": FUSEAU,
        "fraicheur": {"calcule_le": maintenant(), "dernier_evenement_le": dernier},
        "couverture": couv, "couverture_precedente": couv_prec,
        "comparaison": motif is None, "comparaison_motif": motif,
    }


# --- lectures --------------------------------------------------------------------------------------

@dataclass
class Cumul:
    actions: int = 0
    sessions: int = 0
    jours: set = field(default_factory=set)
    comptes: set = field(default_factory=set)


def activite(conn: Connection, du: date, au: date, portee: Portee) -> list[tuple]:
    """Lignes (compte_id, client_id, jour, actions, sessions, recherches, vides, connexions), de ``du`` à ``au``.

    ``actions`` et ``sessions`` : actions métier de la portée, filtre de fonction compris. Une session
    commence à la première action ou après une pause d'au moins 30 minutes du même compte ; les 30 minutes
    qui précèdent ``du`` sont lues pour savoir si la première action en reprend une. ``recherches``,
    ``vides`` et ``connexions`` ignorent le filtre de fonction (le taux de recherches vides se lit avant
    filtrage). Une seule lecture des événements sert ainsi toute la vue d'ensemble ; un jour de connexion
    seule a 0 action et ne rend personne actif.

    La date locale de chaque événement est son rang parmi les minuits Europe/Paris de la période, calculés
    une fois ici (``width_bucket``) : même résultat qu'une conversion de fuseau ligne à ligne, changements
    d'heure compris, pour un tiers du coût sur un million d'événements.
    """
    minuits = [minuit(du + timedelta(days=i)) for i in range((au - du).days + 2)]
    condition, params = portee.evenements_sql(tuple(dict.fromkeys(portee.types + ("search_run", "login_ok"))))
    lignes = conn.execute(text(f"""
        WITH ev AS (
            SELECT e.compte_id, e.client_id, e.horodatage, e.type, e.attributs,
                   e.type = ANY(CAST(:metier AS text[])) AS metier,
                   max(e.horodatage) FILTER (WHERE e.type = ANY(CAST(:metier AS text[]))) OVER (
                       PARTITION BY e.compte_id ORDER BY e.horodatage
                       ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS precedent
            FROM app.usage_event e JOIN app.compte c ON c.id = e.compte_id
            WHERE e.horodatage >= :avant AND e.horodatage < :fin AND {condition}
        )
        SELECT compte_id, client_id, width_bucket(horodatage, CAST(:minuits AS timestamptz[])) AS rang,
               count(*) FILTER (WHERE metier) AS actions,
               count(*) FILTER (WHERE metier AND (precedent IS NULL OR horodatage - precedent >= :pause)) AS sessions,
               count(*) FILTER (WHERE type = 'search_run') AS recherches,
               count(*) FILTER (WHERE type = 'search_run' AND (attributs ->> 'resultat_vide')::boolean) AS vides,
               count(*) FILTER (WHERE type = 'login_ok') AS connexions
        FROM ev WHERE horodatage >= :debut
        GROUP BY 1, 2, 3"""), {**params, "metier": list(portee.types), "minuits": minuits,
                                 "avant": minuits[0] - PAUSE_SESSION, "debut": minuits[0], "fin": minuits[-1],
                                 "pause": PAUSE_SESSION}).all()
    jours = [du + timedelta(days=i) for i in range(len(minuits) - 1)]
    return [(l[0], l[1], jours[l[2] - 1], *l[3:]) for l in lignes]


def cumuler(lignes: list[tuple], du: date, au: date, cle=lambda compte_id, client_id: None) -> dict:
    """Actions, sessions, jours et comptes actifs de ``du`` à ``au``, regroupés par ``cle``."""
    cumuls: dict = defaultdict(Cumul)
    for compte_id, client_id, jour, actions, sessions, *_ in lignes:
        if actions and du <= jour <= au:
            c = cumuls[cle(compte_id, client_id)]
            c.actions += actions
            c.sessions += sessions
            c.jours.add(jour)
            c.comptes.add(compte_id)
    return cumuls


def compteurs(lignes: list[tuple], du: date, au: date) -> tuple[int, int, int]:
    """(recherches, recherches vides, connexions) de ``du`` à ``au``, tous filtres de fonction ôtés."""
    totaux = [0, 0, 0]
    for _compte, _client, jour, _actions, _sessions, recherches, vides, connexions in lignes:
        if du <= jour <= au:
            totaux[0] += recherches
            totaux[1] += vides
            totaux[2] += connexions
    return totaux[0], totaux[1], totaux[2]


def volumes(conn: Connection, per: Periode, portee: Portee, precedente: bool = True) -> list[tuple]:
    """Lignes (compte_id, client_id, type, courante, volume, vides) de la période, et de la précédente si
    ``precedente``. Tous les types, connexions comprises : le filtre de fonction s'applique à l'affichage,
    pas aux parts."""
    condition, params = portee.sans_fonction().evenements_sql(TYPES_METIER + ("login_ok",))
    lignes = conn.execute(text(f"""
        SELECT e.compte_id, e.client_id, e.type, e.horodatage >= :debut AS courante, count(*) AS volume,
               count(*) FILTER (WHERE (e.attributs ->> 'resultat_vide')::boolean) AS vides
        FROM app.usage_event e JOIN app.compte c ON c.id = e.compte_id
        WHERE e.horodatage >= :depuis AND e.horodatage < :fin AND {condition}
        GROUP BY 1, 2, 3, 4"""), {**params, "debut": per.debut, "fin": per.fin,
                                   "depuis": per.precedente().debut if precedente else per.debut}).all()
    return [tuple(l) for l in lignes]


def comptes(conn: Connection, per: Periode, portee: Portee, collecte: Collecte) -> list[dict]:
    """Comptes utilisateur de la portée, avec leur statut à la fin de la période (et de la précédente),
    leur dernier usage, leur première action et leur dernière connexion connus à cette date."""
    condition, params = portee.comptes_sql()
    fin, fin_prec = per.fin, per.precedente().fin
    lignes = conn.execute(text(f"""
        SELECT c.id, c.identifiant, c.email, c.client_id, cl.libelle AS client, c.statut, c.test, c.cree_le,
               c.active_le, c.premiere_action_le, c.derniere_action_le, c.derniere_connexion,
               (SELECT s.statut FROM app.compte_statut s WHERE s.compte_id = c.id AND s.depuis < :fin
                ORDER BY s.depuis DESC, s.id DESC LIMIT 1) AS statut_fin,
               (SELECT s.statut FROM app.compte_statut s WHERE s.compte_id = c.id AND s.depuis < :fin_prec
                ORDER BY s.depuis DESC, s.id DESC LIMIT 1) AS statut_fin_prec,
               (SELECT e.horodatage FROM app.usage_event e WHERE e.compte_id = c.id
                  AND e.type = ANY(CAST(:types AS text[])) AND e.horodatage < :fin
                ORDER BY e.horodatage DESC LIMIT 1) AS dernier_evenement,
               (SELECT e.horodatage FROM app.usage_event e WHERE e.compte_id = c.id
                  AND e.type = ANY(CAST(:types AS text[])) AND e.horodatage < :fin
                ORDER BY e.horodatage LIMIT 1) AS premier_evenement,
               (SELECT e.horodatage FROM app.usage_event e WHERE e.compte_id = c.id
                  AND e.type = 'login_ok' AND e.horodatage < :fin
                ORDER BY e.horodatage DESC LIMIT 1) AS connexion_evenement
        FROM app.compte c LEFT JOIN app.client cl ON cl.id = c.client_id
        WHERE {condition}
        ORDER BY c.id"""), {**params, "fin": fin, "fin_prec": fin_prec, "types": list(portee.types)}
    ).mappings().all()
    instant = maintenant()
    debut_28 = minuit(per.au - timedelta(days=27))
    seuil_inactivite = minuit(per.au - timedelta(days=JOURS_ACCOMPAGNEMENT - 1))
    tous_types = portee.fonction is None  # les dates gardées par la purge valent pour toutes les fonctions
    sortie = []
    for r in lignes:
        dernier = _plus_tard(r["dernier_evenement"],
                             _avant(r["derniere_action_le"], fin) if tous_types else None)
        premiere = _plus_tot(r["premier_evenement"],
                             _avant(r["premiere_action_le"], fin) if tous_types else None)
        connexion = _avant(r["derniere_connexion"], fin) or r["connexion_evenement"]
        vie = r["active_le"] or r["cree_le"]
        borne = min(fin, instant)
        eligible = r["statut_fin"] == "actif"
        sortie.append({
            "id": r["id"], "identifiant": r["identifiant"], "email": r["email"], "client_id": r["client_id"],
            "client": r["client"] or SANS_ORGANISATION, "statut": r["statut"], "statut_fin": r["statut_fin"],
            "test": r["test"], "active_le": r["active_le"], "eligible": eligible,
            "eligible_prec": r["statut_fin_prec"] == "actif", "en_attente": r["statut"] == "en_attente",
            "recent": r["active_le"] is not None and r["active_le"] > debut_28,
            "historique_incomplet": vie < borne and bool(collecte.trous(vie, borne)),
            "dernier_usage": dernier, "premiere_action": premiere, "derniere_connexion": connexion,
            "delai_premiere_action_s": (int((premiere - r["active_le"]).total_seconds())
                                        if premiere is not None and r["active_le"] is not None
                                        and premiere >= r["active_le"] else None),
            "a_accompagner": (eligible and r["active_le"] is not None and r["active_le"] <= seuil_inactivite
                              and (dernier is None or dernier < seuil_inactivite)),
        })
    return sortie


def _avant(instant: datetime | None, borne: datetime) -> datetime | None:
    return instant if instant is not None and instant < borne else None


def _plus_tard(a: datetime | None, b: datetime | None) -> datetime | None:
    return max((x for x in (a, b) if x is not None), default=None)


def _plus_tot(a: datetime | None, b: datetime | None) -> datetime | None:
    return min((x for x in (a, b) if x is not None), default=None)


# --- indicateurs -----------------------------------------------------------------------------------

def resume(conn: Connection, per: Periode, portee: Portee = Portee()) -> dict:
    """Vue d'ensemble (section 03) : clients et utilisateurs actifs, jours actifs, sessions, fenêtres
    glissantes, segments, invitations en attente, comptes à accompagner et recherches vides."""
    collecte = Collecte.lire(conn)
    meta = cadre(conn, per, collecte)
    comparer = meta["comparaison"]
    prec = per.precedente()
    lignes = activite(conn, min(prec.du, per.au - timedelta(days=29)), per.au, portee)
    les_comptes = comptes(conn, per, portee, collecte)

    def mesures(p: Periode, cle_eligible: str) -> dict:
        par_compte = cumuler(lignes, p.du, p.au, lambda compte, _client: compte)
        eligibles = {c["id"]: c["client_id"] for c in les_comptes if c[cle_eligible]}
        actifs_eligibles = set(par_compte) & set(eligibles)
        return {
            "par_compte": par_compte,
            "utilisateurs": (len(actifs_eligibles), len(eligibles)),
            "clients": (len({eligibles[c] for c in actifs_eligibles} - {None}),
                        len(set(eligibles.values()) - {None})),
            "jours_moyens": (sum(len(c.jours) for c in par_compte.values()) / len(par_compte)) if par_compte else None,
            "sessions": sum(c.sessions for c in par_compte.values()),
            "actions": sum(c.actions for c in par_compte.values()),
        }

    m, mp = mesures(per, "eligible"), mesures(prec, "eligible_prec")
    recherches, vides, connexions = compteurs(lignes, per.du, per.au)
    connexions_prec = compteurs(lignes, prec.du, prec.au)[2]

    def adoption(cle: str) -> dict:
        (n, sur), (n_prec, _) = m[cle], mp[cle]
        return {"actifs": n, "eligibles": sur, "taux": round(n / sur, 4) if sur else None,
                "evolution": evolution(n, n_prec, comparer)}

    def mesure(cle: str) -> dict:
        valeur = round(m[cle], 2) if isinstance(m[cle], float) else m[cle]
        return {"valeur": valeur, "evolution": evolution(m[cle], mp[cle], comparer)}

    au = per.au
    # Une lecture : dernier jour actif de chaque compte (fenêtres glissantes) et ses jours sur 28 jours.
    dernier_jour: dict[int, date] = {}
    jours_28: dict[int, set] = defaultdict(set)
    debut_28 = au - timedelta(days=27)
    for compte_id, _client, jour, actions, *_ in lignes:
        if actions and jour <= au:
            if jour > dernier_jour.get(compte_id, date.min):
                dernier_jour[compte_id] = jour
            if jour >= debut_28:
                jours_28[compte_id].add(jour)
    fenetres = [{"jours": n, "du": au - timedelta(days=n - 1), "au": au,
                 "actifs": sum(j >= au - timedelta(days=n - 1) for j in dernier_jour.values())} for n in (1, 7, 30)]
    segments = {s: 0 for s in SEGMENTS}
    recents = {s: 0 for s in SEGMENTS}
    for c in les_comptes:
        if c["eligible"]:
            s = segment(len(jours_28.get(c["id"], ())))
            segments[s] += 1
            recents[s] += c["recent"]
    eligibles = [c for c in les_comptes if c["eligible"]]
    return {
        "cadre": meta,
        "clients": adoption("clients"),
        "utilisateurs": adoption("utilisateurs"),
        "utilisateurs_actifs": len(m["par_compte"]),
        "jours_actifs_moyens": mesure("jours_moyens"),
        "sessions": mesure("sessions"),
        "actions": mesure("actions"),
        "connexions": {"valeur": connexions, "evolution": evolution(connexions, connexions_prec, comparer)},
        "fenetres": fenetres,
        "segments": {"jours": 28, "du": au - timedelta(days=27), "au": au, "comptes": segments,
                     "dont_recents": recents},
        "invitations_en_attente": sum(c["en_attente"] for c in les_comptes),
        "sans_premiere_action": sum(c["premiere_action"] is None for c in eligibles),
        "a_accompagner": sum(c["a_accompagner"] for c in les_comptes),
        "recherches": {"executees": recherches, "vides": vides,
                       "taux_vides": round(vides / recherches, 4) if recherches else None},
    }


def fonctions(conn: Connection, per: Periode, portee: Portee = Portee(), meta: dict | None = None) -> dict:
    """Lecture par fonction (section 04) : volume, part des actions, utilisateurs distincts, dernière
    utilisation et évolution ; fonction dominante (ex æquo) ; taux de recherches vides. Le filtre de
    fonction restreint la liste rendue, pas le total qui sert aux parts."""
    meta = meta or cadre(conn, per)
    comparer = meta["comparaison"]
    volume = defaultdict(int)
    volume_prec = defaultdict(int)
    utilisateurs: dict[str, set] = defaultdict(set)
    par_type = defaultdict(int)
    utilisateurs_type: dict[str, set] = defaultdict(set)
    connexions = recherches = vides = 0
    for compte_id, _client, type_, courante, n, nb_vides in volumes(conn, per, portee):
        if type_ == "login_ok":
            connexions += n if courante else 0
            continue
        f = FONCTION_DU_TYPE[type_]
        if not courante:
            volume_prec[f] += n
            continue
        volume[f] += n
        utilisateurs[f].add(compte_id)
        par_type[type_] += n
        utilisateurs_type[type_].add(compte_id)
        if type_ == "search_run":
            recherches += n
            vides += nb_vides
    total = sum(volume.values())
    derniere = _dernieres_utilisations(conn, per, portee)
    retenus = set(portee.types)
    lignes = []
    for f, types in FONCTIONS.items():
        if not retenus & set(types):
            continue
        lignes.append({
            "fonction": f, "libelle": LIBELLES_FONCTIONS[f], "volume": volume[f],
            "part": round(volume[f] / total, 4) if total else None, "utilisateurs": len(utilisateurs[f]),
            "derniere_utilisation": max((derniere[t] for t in types if derniere.get(t)), default=None),
            "evolution": evolution(volume[f], volume_prec[f], comparer),
            "types": [{"type": t, "volume": par_type[t], "utilisateurs": len(utilisateurs_type[t])}
                      for t in types if t in retenus],
        })
    return {
        "cadre": meta, "total_actions": total, "actions_filtrees": sum(l["volume"] for l in lignes),
        "fonctions": lignes, "dominante": dominantes(volume), "connexions": connexions,
        "recherches": {"executees": recherches, "vides": vides,
                       "taux_vides": round(vides / recherches, 4) if recherches else None},
    }


def _dernieres_utilisations(conn: Connection, per: Periode, portee: Portee) -> dict[str, datetime | None]:
    """Dernier événement de chaque type avant la fin de la période (une lecture d'index par type)."""
    condition, params = portee.sans_fonction().evenements_sql()
    lignes = conn.execute(text(f"""
        SELECT t.type, (SELECT e.horodatage FROM app.usage_event e JOIN app.compte c ON c.id = e.compte_id
                        WHERE e.type = t.type AND e.horodatage < :fin AND {condition}
                        ORDER BY e.horodatage DESC LIMIT 1) AS derniere
        FROM unnest(CAST(:liste AS text[])) AS t(type)"""),
        {**params, "fin": per.fin, "liste": list(TYPES_METIER)}).all()
    return {l.type: l.derniere for l in lignes}


def _dominantes_par(lignes_volumes: list[tuple], indice: int) -> dict:
    """Fonction(s) dominante(s) de la période par compte (indice 0) ou par client (indice 1)."""
    par: dict = defaultdict(lambda: defaultdict(int))
    for ligne in lignes_volumes:
        type_, courante, n = ligne[2], ligne[3], ligne[4]
        if courante and type_ != "login_ok":
            par[ligne[indice]][FONCTION_DU_TYPE[type_]] += n
    return {cle: dominantes(v) for cle, v in par.items()}


def utilisateurs(conn: Connection, per: Periode, portee: Portee = Portee(),
                 collecte: Collecte | None = None) -> list[dict]:
    """Une ligne par compte utilisateur : volumes, jours actifs, sessions, régularité, segment, dates."""
    collecte = collecte or Collecte.lire(conn)
    au = per.au
    lignes = activite(conn, min(per.du, au - timedelta(days=27)), au, portee)
    periode_c = cumuler(lignes, per.du, au, lambda compte, _client: compte)
    sur_28 = cumuler(lignes, au - timedelta(days=27), au, lambda compte, _client: compte)
    dominante = _dominantes_par(volumes(conn, per, portee, precedente=False), 0)
    sortie = []
    for c in comptes(conn, per, portee, collecte):
        p = periode_c.get(c["id"], Cumul())
        jours_28 = sur_28[c["id"]].jours if c["id"] in sur_28 else set()
        sortie.append({
            **{k: c[k] for k in ("id", "identifiant", "email", "client_id", "client", "statut", "statut_fin", "test",
                                 "active_le", "recent", "historique_incomplet", "dernier_usage", "premiere_action",
                                 "derniere_connexion", "delai_premiere_action_s", "a_accompagner")},
            "actions": p.actions, "jours_actifs": len(p.jours), "sessions": p.sessions,
            "regularite": regularite(jours_28, au), "jours_par_semaine": round(len(jours_28) / 4, 2),
            "segment": None if c["statut_fin"] in (None, "en_attente") else segment(len(jours_28)),
            "fonction_dominante": dominante.get(c["id"], []),
        })
    return sortie


def clients(conn: Connection, per: Periode, portee: Portee = Portee(), collecte: Collecte | None = None) -> list[dict]:
    """Une ligne par organisation : comptes actifs sur éligibles, jours (union), sessions, usage dominant,
    dernier usage, invitations en attente et historique incomplet."""
    collecte = collecte or Collecte.lire(conn)
    condition = "TRUE" if portee.client_id is None else "cl.id = :client_id"
    organisations = conn.execute(text(
        f"SELECT cl.id, cl.libelle, cl.statut, cl.cree_le FROM app.client cl WHERE {condition} ORDER BY cl.libelle"),
        {"client_id": portee.client_id}).mappings().all()
    par_client = cumuler(activite(conn, per.du, per.au, portee), per.du, per.au, lambda _compte, client: client)
    dominante = _dominantes_par(volumes(conn, per, portee, precedente=False), 1)
    membres: dict = defaultdict(list)
    for c in comptes(conn, per, portee, collecte):
        membres[c["client_id"]].append(c)
    sortie = []
    for o in organisations:
        cs = membres.get(o["id"], [])
        cumul = par_client.get(o["id"], Cumul())
        eligibles = {c["id"] for c in cs if c["eligible"]}
        sortie.append({
            "id": o["id"], "libelle": o["libelle"], "statut": o["statut"], "cree_le": o["cree_le"],
            "comptes": len(cs), "eligibles": len(eligibles), "actifs": len(eligibles & cumul.comptes),
            "utilisateurs_actifs": len(cumul.comptes), "jours_actifs": len(cumul.jours),
            "sessions": cumul.sessions, "actions": cumul.actions,
            "fonction_dominante": dominante.get(o["id"], []),
            "dernier_usage": max((c["dernier_usage"] for c in cs if c["dernier_usage"]), default=None),
            "invitations_en_attente": sum(c["en_attente"] for c in cs),
            "a_accompagner": sum(c["a_accompagner"] for c in cs),
            "historique_incomplet": any(c["historique_incomplet"] for c in cs),
        })
    return sortie


def serie(conn: Connection, per: Periode, portee: Portee = Portee(), pas: str = "jour") -> list[dict]:
    """Utilisateurs actifs, actions et sessions par jour, ou par semaine civile (lundi) bornée à la période."""
    tranches, rang, jour = [], {}, per.du
    while jour <= per.au:
        fin = jour if pas == "jour" else min(per.au, jour + timedelta(days=6 - jour.weekday()))
        for i in range((fin - jour).days + 1):
            rang[jour + timedelta(days=i)] = len(tranches)
        tranches.append((jour, fin))
        jour = fin + timedelta(days=1)
    cumuls = [Cumul() for _ in tranches]
    for compte_id, _client, jour, actions, sessions, *_ in activite(conn, per.du, per.au, portee):
        if actions:
            c = cumuls[rang[jour]]
            c.actions += actions
            c.sessions += sessions
            c.comptes.add(compte_id)
    return [{"du": du, "au": au, "jours": (au - du).days + 1, "actifs": len(c.comptes), "actions": c.actions,
             "sessions": c.sessions} for (du, au), c in zip(tranches, cumuls)]


def calendrier(conn: Connection, per: Periode, portee: Portee) -> list[dict]:
    """Jours actifs d'une portée (un compte, en général) : actions et sessions de chaque jour."""
    jours: dict = defaultdict(lambda: [0, 0])
    for _compte, _client, jour, actions, sessions, *_ in activite(conn, per.du, per.au, portee):
        if not actions:
            continue
        jours[jour][0] += actions
        jours[jour][1] += sessions
    return [{"jour": j, "actions": a, "sessions": s} for j, (a, s) in sorted(jours.items())]


def journal(conn: Connection, per: Periode, admin_id: int | None = None, action: str | None = None,
            page: int = 1, taille: int = 50) -> tuple[int, list[dict]]:
    """Journal des administrateurs de la période, du plus récent au plus ancien."""
    morceaux = ["a.horodatage >= :debut", "a.horodatage < :fin"]
    params: dict = {"debut": per.debut, "fin": per.fin, "limite": taille, "decalage": (page - 1) * taille}
    if admin_id is not None:
        morceaux.append("a.admin_id = :admin_id")
        params["admin_id"] = admin_id
    if action is not None:
        morceaux.append("a.action = :action")
        params["action"] = action
    condition = " AND ".join(morceaux)
    total = conn.execute(text(f"SELECT count(*) FROM app.admin_audit a WHERE {condition}"), params).scalar_one()
    lignes = conn.execute(text(f"""
        SELECT a.id, a.horodatage, a.admin_id, c.identifiant AS admin, a.action, a.cible, a.resultat,
               a.correlation, a.detail
        FROM app.admin_audit a LEFT JOIN app.compte c ON c.id = a.admin_id
        WHERE {condition}
        ORDER BY a.horodatage DESC, a.id DESC LIMIT :limite OFFSET :decalage"""), params).mappings().all()
    return total, [dict(l) for l in lignes]
