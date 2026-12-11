import { note as formatNote } from "@/lib/format";
import { couleurNote, texteSurNote } from "@/lib/notes";

/** Note sur 100 dans la couleur de sa classe : la même que sur la carte et dans la légende. */
export default function BadgeNote({ note }: { note: number }) {
  return (
    <span className="badge-note" style={{ background: couleurNote(note), color: texteSurNote(note) }} aria-label={`Note ${formatNote(note)} sur 100`}>
      {formatNote(note)}
    </span>
  );
}
