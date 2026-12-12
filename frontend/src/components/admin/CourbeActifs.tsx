"use client";

import { useEffect, useRef, useState } from "react";
import { jourFr, nombreFr, type PointSerie } from "@/lib/admin";

const HAUTEUR = 200;
const MARGE = { gauche: 34, droite: 12, haut: 10, bas: 26 };

/** Graduations entières de 0 à un maximum arrondi (au plus 5 traits). */
function graduations(max: number): number[] {
  const pas = Math.max(1, Math.ceil(max / 4));
  const haut = Math.max(pas, Math.ceil(max / pas) * pas);
  const g: number[] = [];
  for (let v = 0; v <= haut; v += pas) g.push(v);
  return g;
}

/** Largeur rendue de l'élément : le dessin suit le conteneur au pixel près (texte des axes à taille réelle). */
function useLargeur<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [largeur, setLargeur] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const obs = new ResizeObserver(([e]) => setLargeur(Math.floor(e.contentRect.width)));
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return [ref, largeur];
}

/** Courbe des utilisateurs actifs par jour, dessinée en SVG ; couleurs par les variables du thème (globals.css). */
export function CourbeActifs({ points }: { points: PointSerie[] }) {
  const [ref, largeur] = useLargeur<HTMLDivElement>();
  const n = points.length;
  const g = graduations(Math.max(1, ...points.map((p) => p.actifs)));
  const haut = g[g.length - 1];
  const l = Math.max(largeur, 240);
  const zoneL = l - MARGE.gauche - MARGE.droite;
  const zoneH = HAUTEUR - MARGE.haut - MARGE.bas;
  const x = (i: number) => MARGE.gauche + (n <= 1 ? zoneL / 2 : (i * zoneL) / (n - 1));
  const y = (v: number) => MARGE.haut + zoneH - (v / haut) * zoneH;
  const trace = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.actifs).toFixed(1)}`).join("");
  const aire = n > 1 ? `${trace}L${x(n - 1).toFixed(1)},${y(0)}L${x(0).toFixed(1)},${y(0)}Z` : "";
  // Au plus 7 dates sous l'axe, toujours la première et la dernière.
  const pasDates = Math.max(1, Math.ceil(n / 7));
  const dates = points.map((_, i) => i).filter((i) => i % pasDates === 0 || i === n - 1).filter((i, k, t) => i === n - 1 || t[k + 1] - i >= pasDates / 2);
  const colonne = n <= 1 ? zoneL : zoneL / (n - 1);
  const titre = n ? `Utilisateurs actifs par jour, du ${jourFr(points[0].du)} au ${jourFr(points[n - 1].au)}` : "Utilisateurs actifs par jour";
  return (
    <div ref={ref} className="graphique-admin">
      {largeur > 0 && (
        <svg width={l} height={HAUTEUR} viewBox={`0 0 ${l} ${HAUTEUR}`} role="img" aria-label={titre} data-testid="courbe-actifs">
          <title>{titre}</title>
          {g.map((v) => (
            <g key={v} className="axe-y">
              <line className="grille" x1={MARGE.gauche} x2={l - MARGE.droite} y1={y(v)} y2={y(v)} />
              <text x={MARGE.gauche - 8} y={y(v)} dy="0.32em" textAnchor="end">
                {v}
              </text>
            </g>
          ))}
          {dates.map((i) => (
            <text key={i} className="axe-x" x={x(i)} y={HAUTEUR - 8} textAnchor={n <= 1 ? "middle" : i === 0 ? "start" : i === n - 1 ? "end" : "middle"}>
              {jourFr(points[i].du, true)}
            </text>
          ))}
          {aire && <path className="aire" d={aire} />}
          {n > 1 && <path className="courbe" d={trace} />}
          {points.map((p, i) => (
            <g key={p.du} className="jour-courbe">
              {/* Zone de survol de la largeur d'un jour : l'infobulle native donne les trois nombres. */}
              <rect x={x(i) - colonne / 2} y={MARGE.haut} width={colonne} height={zoneH} className="survol-jour">
                <title>{`${jourFr(p.du)} : ${p.actifs} utilisateur${p.actifs > 1 ? "s" : ""} actif${p.actifs > 1 ? "s" : ""}, ${p.actions} actions, ${p.sessions} sessions`}</title>
              </rect>
              {(n <= 45 || p.actifs > 0) && <circle className="point-courbe" cx={x(i)} cy={y(p.actifs)} r={n <= 45 ? 2.6 : 1.6} />}
            </g>
          ))}
        </svg>
      )}
    </div>
  );
}

export function TableauActifs({ points }: { points: PointSerie[] }) {
  return (
    <table className="tableau tableau-admin">
      <thead>
        <tr>
          <th>Jour</th>
          <th className="nombre">Utilisateurs actifs</th>
          <th className="nombre">Actions</th>
          <th className="nombre">Sessions</th>
        </tr>
      </thead>
      <tbody>
        {points.map((p) => (
          <tr key={p.du}>
            <td>{jourFr(p.du)}</td>
            <td className="nombre">{nombreFr(p.actifs)}</td>
            <td className="nombre">{nombreFr(p.actions)}</td>
            <td className="nombre">{nombreFr(p.sessions)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
