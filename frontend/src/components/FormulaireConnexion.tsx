"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { ErreurApi, lireJson } from "@/lib/api";
import type { Moi } from "@/lib/types";

function message(e: unknown): string {
  if (!(e instanceof ErreurApi)) return "Connexion impossible.";
  if (e.statut === 401) return "Identifiant ou mot de passe incorrect.";
  if (e.statut === 429) return "Compte bloqué quelques minutes après trop d'échecs. Réessayez plus tard.";
  if (e.statut === 422) return "Renseignez l'identifiant et le mot de passe.";
  return e.message;
}

/** N'accepte qu'un chemin interne comme page de retour (pas de redirection vers un autre site). */
function suiteSure(brut: string | null): string {
  return brut && brut.startsWith("/") && !brut.startsWith("//") ? brut : "/";
}

export default function FormulaireConnexion() {
  const router = useRouter();
  const params = useSearchParams();
  const [identifiant, setIdentifiant] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  async function envoyer(ev: React.FormEvent) {
    ev.preventDefault();
    setErreur(null);
    setEnvoi(true);
    try {
      await lireJson<Moi>("/auth/connexion", { method: "POST", json: { identifiant, mot_de_passe: motDePasse } });
      router.replace(suiteSure(params.get("suite")));
    } catch (e) {
      setErreur(message(e));
      setEnvoi(false);
    }
  }

  // method="post" : si le navigateur envoie le formulaire lui-même (React pas encore chargé, scripts bloqués), les
  // champs partent dans le corps de la requête, jamais dans l'adresse (historique, journaux du serveur).
  return (
    <form className="carte-connexion" method="post" onSubmit={envoyer} aria-labelledby="titre-connexion">
      <h1 id="titre-connexion">Uniwork Immo</h1>
      <p>Prospection foncière — SCoT tourangeau</p>
      {erreur && (
        <p className="erreur-formulaire" role="alert">
          {erreur}
        </p>
      )}
      <label className="champ">
        <span>Identifiant</span>
        <input
          className="saisie"
          name="identifiant"
          autoComplete="username"
          autoFocus
          required
          value={identifiant}
          onChange={(e) => setIdentifiant(e.target.value)}
        />
      </label>
      <label className="champ">
        <span>Mot de passe</span>
        <input
          className="saisie"
          name="mot_de_passe"
          type="password"
          autoComplete="current-password"
          required
          value={motDePasse}
          onChange={(e) => setMotDePasse(e.target.value)}
        />
      </label>
      <button className="bouton bouton-plein" type="submit" disabled={envoi}>
        {envoi ? "Connexion…" : "Se connecter"}
      </button>
      <p className="mention">
        Outil local. Les comptes se créent sur le poste : <code>python -m app creer-compte</code>.
      </p>
    </form>
  );
}
