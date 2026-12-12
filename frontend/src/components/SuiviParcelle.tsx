"use client";

import { useState } from "react";
import { nouvelleAction } from "@/lib/api";
import { date } from "@/lib/format";
import { STATUTS, libelleStatut, poserSuivi, retirerSuivi } from "@/lib/suivi";
import type { StatutSuivi, Suivi } from "@/lib/types";
import Icone from "./Icone";

/** Icône d'un statut : la même forme que sur la carte (Carte.tsx dessine ces trois signes). */
export function IconeSuivi({ statut, taille = 16 }: { statut: StatutSuivi; taille?: number }) {
  return (
    <svg width={taille} height={taille} viewBox="0 0 16 16" aria-hidden="true" className="icone-suivi">
      {statut === "a_voir" && (
        <>
          <circle cx="8" cy="8" r="6" fill="#fff" stroke="#000" strokeWidth="2" />
          <circle cx="8" cy="8" r="2" fill="#000" />
        </>
      )}
      {statut === "visitee" && (
        <>
          <circle cx="8" cy="8" r="7" fill="#000" />
          <path d="M4.6 8.2 7 10.6 11.4 5.6" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </>
      )}
      {statut === "ecartee" && (
        <>
          <circle cx="8" cy="8" r="7" fill="#76766f" />
          <path d="M5.3 5.3 10.7 10.7 M10.7 5.3 5.3 10.7" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
        </>
      )}
    </svg>
  );
}

/** Statut et début de la note libre, dans une ligne de liste. */
export function PuceSuivi({ suivi }: { suivi: Suivi }) {
  const note = suivi.note_libre.length > 90 ? `${suivi.note_libre.slice(0, 88)}…` : suivi.note_libre;
  return (
    <div className="suivi-ligne" data-statut={suivi.statut}>
      <IconeSuivi statut={suivi.statut} taille={14} />
      <b>{libelleStatut(suivi.statut)}</b>
      {note && <span className="second"> · {note}</span>}
    </div>
  );
}

/** Bloc de la fiche : poser le statut (enregistré aussitôt), écrire la note libre, ne plus suivre. À monter avec key={id}. */
export function BlocSuivi({ id, suivi, changer }: { id: string; suivi: Suivi | null; changer: (s: Suivi | null) => void }) {
  const [note, setNote] = useState(suivi?.note_libre ?? "");
  const [enCours, setEnCours] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function enregistrer(statut: StatutSuivi) {
    setEnCours(true);
    try {
      const s = await poserSuivi(id, statut, note, nouvelleAction());
      changer(s);
      setNote(s.note_libre);
      setMessage(`Enregistré le ${date(s.modifie_le, true)}`);
    } catch (e) {
      setMessage(`Enregistrement impossible : ${(e as Error).message}`);
    } finally {
      setEnCours(false);
    }
  }

  async function retirer() {
    setEnCours(true);
    try {
      await retirerSuivi(id, nouvelleAction());
      changer(null);
      setNote("");
      setMessage("Parcelle retirée de votre suivi.");
    } catch (e) {
      setMessage(`Impossible : ${(e as Error).message}`);
    } finally {
      setEnCours(false);
    }
  }

  const modifiee = note.trim() !== (suivi?.note_libre ?? "");
  return (
    <section className="bloc-suivi" aria-label="Mon suivi" data-testid="bloc-suivi">
      <div className="bloc-suivi-tete">
        <b className="titre-suivi">
          <Icone nom="suivi" />
          Mon suivi
        </b>
        {suivi ? <span className="discret">depuis le {date(suivi.cree_le)}</span> : <span className="discret">parcelle non suivie</span>}
      </div>
      <div className="statuts" role="group" aria-label="Statut de suivi">
        {STATUTS.map((s) => (
          <button key={s.code} type="button" aria-pressed={suivi?.statut === s.code} disabled={enCours} onClick={() => enregistrer(s.code)}>
            <IconeSuivi statut={s.code} taille={15} />
            {s.libelle}
          </button>
        ))}
      </div>
      <label className="champ" style={{ marginBottom: 6 }}>
        <span>Note libre (visible de vous seul)</span>
        <textarea className="saisie zone-texte" rows={3} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Ex. : propriétaire rencontré, accès par le chemin, à recontacter en janvier" />
      </label>
      <div className="bloc-suivi-pied">
        <button type="button" className="bouton" disabled={enCours || !modifiee} onClick={() => enregistrer(suivi?.statut ?? "a_voir")}>
          Enregistrer la note
        </button>
        {suivi && (
          <button type="button" className="bouton bouton-discret" disabled={enCours} onClick={retirer}>
            Ne plus suivre
          </button>
        )}
      </div>
      {message && (
        <p className="message-suivi" role="status">
          {message}
        </p>
      )}
    </section>
  );
}
