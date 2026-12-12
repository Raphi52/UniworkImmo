"use client";

import { FONCTIONS, heureParis, nombreFr, pourcent, type EtatAdmin, type FonctionUsage } from "@/lib/admin";

const pluriel = (n: number, un: string, plusieurs: string) => `${nombreFr(n)} ${n > 1 ? plusieurs : un}`;

/**
 * Histogramme horizontal des fonctions, en SVG : une barre par fonction, longueur = actions, avec les utilisateurs
 * distincts. Chaque barre est un bouton : un clic filtre la page sur la fonction, un second clic retire le filtre.
 * Une fonction filtrée par un seul de ses événements (ex. « Fiches PDF créées ») est marquée sans être enfoncée.
 */
export function HistogrammeFonctions({
  fonctions,
  action,
  choisir,
}: {
  fonctions: FonctionUsage[];
  action: EtatAdmin["action"];
  choisir: (action: EtatAdmin["action"]) => void;
}) {
  const max = Math.max(1, ...fonctions.map((f) => f.volume));
  return (
    <ul className="histogramme" aria-label="Actions par fonction (un clic filtre la page)">
      {fonctions.map((f) => {
        const types = FONCTIONS.find((x) => x.id === f.fonction)?.types ?? [];
        const enfoncee = action === f.fonction;
        const partielle = !enfoncee && action !== null && (types as string[]).includes(action);
        const longueur = (f.volume / max) * 100;
        return (
          <li key={f.fonction}>
            <button
              type="button"
              className="barre-fonction"
              aria-pressed={enfoncee}
              data-partielle={partielle ? "oui" : undefined}
              data-fonction={f.fonction}
              onClick={() => choisir(enfoncee ? null : f.fonction)}
              title={`Dernière utilisation : ${heureParis(f.derniere_utilisation)}${enfoncee ? " — cliquer pour retirer le filtre" : " — cliquer pour filtrer"}`}
            >
              <span className="libelle-fonction">{f.libelle}</span>
              <svg className="trace-fonction" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
                <rect className="fond-barre" x="0" y="0" width="100" height="10" rx="1.5" />
                {f.volume > 0 && <rect className="valeur-barre" x="0" y="0" width={Math.max(longueur, 0.8)} height="10" rx="1.5" />}
              </svg>
              <span className="nombres-fonction">
                <b>{pluriel(f.volume, "action", "actions")}</b> · {pluriel(f.utilisateurs, "utilisateur", "utilisateurs")}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export function TableauFonctions({ fonctions }: { fonctions: FonctionUsage[] }) {
  return (
    <table className="tableau tableau-admin">
      <thead>
        <tr>
          <th>Fonction</th>
          <th className="nombre">Actions</th>
          <th className="nombre">Part</th>
          <th className="nombre">Utilisateurs distincts</th>
        </tr>
      </thead>
      <tbody>
        {fonctions.map((f) => (
          <tr key={f.fonction}>
            <td>{f.libelle}</td>
            <td className="nombre">{nombreFr(f.volume)}</td>
            <td className="nombre">{pourcent(f.part)}</td>
            <td className="nombre">{nombreFr(f.utilisateurs)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
