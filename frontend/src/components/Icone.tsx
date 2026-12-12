/**
 * Icônes au trait fin de l'écran Atlas (/draft conv-393, « 1 · Trait fin ») : un seul gris anthracite, sans fond,
 * la couleur reste à la note. Tracés 24 × 24 au trait ; taille et épaisseur viennent de la feuille de style
 * (.icone : --icone, --trait), la couleur du texte qui les porte (currentColor).
 * Toujours décoratives (aria-hidden) : le libellé du bouton ou du fait reste son nom accessible.
 */
const TRACES = {
  commune: (
    <>
      <path d="M12 21s-7-6-7-11.5a7 7 0 0 1 14 0C19 15 12 21 12 21z" />
      <circle cx="12" cy="9.5" r="2.5" />
    </>
  ),
  surface: <path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 9h6v6H9z" />,
  zonage: <path d="M12 3 3 7.5 12 12l9-4.5zM3 12l9 4.5 9-4.5M3 16.5 12 21l9-4.5" />,
  bati: <path d="M3 11 12 4l9 7M5 9.5V20h14V9.5M10 20v-5h4v5" />,
  sansBati: <path d="M3 11 12 4l9 7M5 9.5V20h14V9.5M3 3l18 18" />,
  risques: <path d="M2 8c2.5-2 4.5-2 7 0s4.5 2 7 0 4.5-2 6 0M2 13c2.5-2 4.5-2 7 0s4.5 2 7 0 4.5-2 6 0M2 18c2.5-2 4.5-2 7 0s4.5 2 7 0 4.5-2 6 0" />,
  euro: <path d="M18 7a6.5 6.5 0 1 0 0 10M5 10.5h8M5 13.5h8" />,
  suivi: <path d="M6 3h12v18l-6-4-6 4z" />,
  poids: (
    <>
      <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
      <circle cx="16" cy="7" r="2" />
      <circle cx="10" cy="17" r="2" />
    </>
  ),
  strict: <path d="M3 5h18l-7 8v6l-4 2v-8z" />,
  exploration: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M15.5 8.5l-2 5-5 2 2-5z" />
    </>
  ),
  scenario: <path d="M5 21V4h11l-2 4 2 4H5" />,
  effacer: <path d="M6 6l12 12M18 6 6 18" />,
  couverture: <path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" />,
  compte: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" />
    </>
  ),
  recherches: (
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="M20 20l-4-4" />
    </>
  ),
  exporter: <path d="M12 4v11M7 10l5 5 5-5M4 20h16" />,
  tri: <path d="M7 4v16M3 16l4 4 4-4M13 6h8M13 11h6M13 16h4" />,
  plan: <path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14" />,
  photo: (
    <>
      <path d="M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 6" />
      <circle cx="15.5" cy="9.5" r="1.5" />
    </>
  ),
  cible: (
    <>
      <circle cx="12" cy="12" r="6" />
      <circle cx="12" cy="12" r="1.6" />
      <path d="M12 2v4M12 18v4M2 12h4M18 12h4" />
    </>
  ),
  legende: <path d="M4 20V11M10 20V5M16 20v-6M2 20h20" />,
  // Fiche parcelle : verdict (intérêt, contraintes, à vérifier), servitudes, provenance des données.
  interet: <path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z" />,
  contraintes: <path d="M12 4 2.8 19.5h18.4zM12 10v4.5M12 17.2v.3" />,
  aVerifier: <path d="M9 3.5h6v3H9zM7 5H5v15.5h14V5h-2M8.5 13.5l2.5 2.5 4.5-5" />,
  servitudes: <path d="M12 3 5 6v5.5c0 4.5 3 7.7 7 9.5 4-1.8 7-5 7-9.5V6z" />,
  provenance: <path d="M5 6c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3zM5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3" />,
  fleche: <path d="M5 12h14M13 6l6 6-6 6" />, // vers la droite : la flèche de la carte la tourne vers la parcelle
} satisfies Record<string, React.ReactNode>;

export type NomIcone = keyof typeof TRACES;

export default function Icone({ nom }: { nom: NomIcone }) {
  return (
    <svg className="icone" viewBox="0 0 24 24" aria-hidden="true" focusable="false" data-icone={nom}>
      {TRACES[nom]}
    </svg>
  );
}
