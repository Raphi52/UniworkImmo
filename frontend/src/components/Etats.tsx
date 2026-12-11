// États visibles partagés : chargement, aucun résultat, erreur, donnée inconnue.

export function SqueletteListe({ lignes = 8 }: { lignes?: number }) {
  return (
    <div role="status" aria-live="polite" aria-label="Chargement des parcelles">
      <span className="visuellement-cache">Chargement des parcelles…</span>
      {Array.from({ length: lignes }, (_, i) => (
        <div key={i} className="squelette" aria-hidden="true">
          <i />
          <i style={{ width: `${70 - (i % 3) * 12}%` }} />
          <i style={{ width: `${45 + (i % 4) * 8}%` }} />
        </div>
      ))}
    </div>
  );
}

export function Erreur({ titre = "Erreur", message, reessayer }: { titre?: string; message: string; reessayer?: () => void }) {
  return (
    <div className="etat etat-erreur" role="alert">
      <h2>{titre}</h2>
      <p>{message}</p>
      {reessayer && (
        <button type="button" className="bouton" onClick={reessayer}>
          Réessayer
        </button>
      )}
    </div>
  );
}

export function Vide({ titre, message, action }: { titre: string; message: string; action?: React.ReactNode }) {
  return (
    <div className="etat" role="status">
      <h2>{titre}</h2>
      <p>{message}</p>
      {action}
    </div>
  );
}

/** Donnée INCONNUE : jamais une absence de contrainte, toujours dite comme telle. */
export function Inconnu({ quoi }: { quoi?: string }) {
  return (
    <span className="inconnu" title="Donnée inconnue : source absente ou non importée. Ce n'est pas une absence de contrainte.">
      {quoi ? `${quoi} INCONNU` : "INCONNU"}
    </span>
  );
}
