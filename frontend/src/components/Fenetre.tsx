"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import Icone, { type NomIcone } from "./Icone";

/**
 * Bouton qui ouvre une fenêtre flottante sous lui (pastille de filtre, menu d'export, poids).
 * Position fixe calculée sur le bouton : la barre des pastilles défile en largeur et couperait une
 * fenêtre positionnée en absolu. Fermeture : clic dehors, Échap, ou `fermer` passé au contenu.
 */
export function Fenetre({
  bouton,
  contenu,
  classe = "popover",
  alignement = "gauche",
  etiquette,
}: {
  bouton: (props: { ouvert: boolean; basculer: () => void; ref: React.Ref<HTMLButtonElement> }) => React.ReactNode;
  contenu: (fermer: () => void) => React.ReactNode;
  classe?: string;
  alignement?: "gauche" | "droite";
  etiquette: string;
}) {
  const [ouvert, setOuvert] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  const refBouton = useRef<HTMLButtonElement>(null);
  const refFenetre = useRef<HTMLDivElement>(null);
  const fermer = useCallback(() => setOuvert(false), []);

  useLayoutEffect(() => {
    if (!ouvert || !refBouton.current) return;
    const placer = () => {
      const r = refBouton.current!.getBoundingClientRect();
      const largeur = refFenetre.current?.offsetWidth ?? 300;
      const left = alignement === "droite" ? r.right - largeur : r.left;
      setPos({ top: r.bottom + 6, left: Math.max(8, Math.min(left, window.innerWidth - largeur - 8)) });
    };
    placer();
    window.addEventListener("resize", placer);
    return () => window.removeEventListener("resize", placer);
  }, [ouvert, alignement]);

  useEffect(() => {
    if (!ouvert) return;
    const dehors = (e: MouseEvent) => {
      const cible = e.target as Node;
      if (refFenetre.current?.contains(cible) || refBouton.current?.contains(cible)) return;
      setOuvert(false);
    };
    const echap = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOuvert(false);
        refBouton.current?.focus();
      }
    };
    document.addEventListener("mousedown", dehors);
    document.addEventListener("keydown", echap);
    return () => {
      document.removeEventListener("mousedown", dehors);
      document.removeEventListener("keydown", echap);
    };
  }, [ouvert]);

  return (
    <div className="pastille-boite">
      {bouton({ ouvert, basculer: () => setOuvert((o) => !o), ref: refBouton })}
      {ouvert && (
        <div
          ref={refFenetre}
          className={classe}
          role="dialog"
          aria-label={etiquette}
          style={pos ? { top: pos.top, left: pos.left } : { visibility: "hidden", top: 0, left: 0 }}
        >
          {contenu(fermer)}
        </div>
      )}
    </div>
  );
}

export function Chevron() {
  return (
    <svg className="chevron" viewBox="0 0 10 10" aria-hidden="true">
      <path d="M2 3.5 5 6.5 8 3.5" fill="none" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

/** Pastille de filtre : icône, libellé, valeur résumée (filtre actif) et fenêtre de réglage. */
export function Pastille({
  libelle,
  icone,
  valeur,
  contenu,
  classe,
}: {
  libelle: string;
  icone: NomIcone;
  valeur: string | null;
  contenu: (fermer: () => void) => React.ReactNode;
  classe?: string;
}) {
  return (
    <Fenetre
      etiquette={libelle}
      classe={classe ?? "popover"}
      contenu={contenu}
      bouton={({ ouvert, basculer, ref }) => (
        <button
          ref={ref}
          type="button"
          className="pastille"
          data-actif={valeur ? "true" : "false"}
          aria-expanded={ouvert}
          aria-haspopup="dialog"
          onClick={basculer}
        >
          <Icone nom={icone} />
          <span>{libelle}</span>
          {valeur && <span className="valeur">{valeur}</span>}
          <Chevron />
        </button>
      )}
    />
  );
}
