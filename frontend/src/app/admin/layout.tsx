"use client";

import { useRouter } from "next/navigation";
import { Suspense, useEffect } from "react";
import { Chargement } from "@/components/admin/Blocs";
import NavigationAdmin from "@/components/admin/NavigationAdmin";
import EnTete, { useSession } from "@/components/EnTete";

/**
 * Tableau de bord, réservé aux administrateurs : un utilisateur client est renvoyé vers la carte, une session absente
 * vers la connexion (lib/api). L'API refuse de toute façon ses lectures aux non-administrateurs (403).
 */
export default function MiseEnPageAdmin({ children }: { children: React.ReactNode }) {
  const moi = useSession();
  const router = useRouter();
  const admin = moi?.role === "admin";
  useEffect(() => {
    if (moi && moi.role !== "admin") router.replace("/");
  }, [moi, router]);
  return (
    <div className="page page-admin">
      <EnTete moi={moi} />
      {admin ? (
        // useSearchParams (période et filtres dans l'URL) : sous un <Suspense>, exigé par la compilation de Next.
        <Suspense fallback={<Chargement />}>
          <NavigationAdmin />
          <main className="page-corps corps-admin">{children}</main>
        </Suspense>
      ) : (
        <main className="page-corps corps-admin">
          <Chargement quoi={moi ? "Réservé aux administrateurs : retour à la carte…" : "Vérification de l’accès…"} />
        </main>
      )}
    </div>
  );
}
