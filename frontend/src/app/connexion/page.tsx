import { Suspense } from "react";
import FormulaireConnexion from "@/components/FormulaireConnexion";

export const metadata = { title: "Connexion — Uniwork Immo" };

export default function PageConnexion() {
  return (
    <main className="page-connexion">
      <Suspense>
        <FormulaireConnexion />
      </Suspense>
    </main>
  );
}
