// Fixture TypeScript minimale (noms fictifs — pas de vrais basenames du projet).

export const GADGET_LIMIT = 7;

/** Un sprocket de démonstration. */
export class Sprocket {
  spin(turns: number): number {
    return turns * GADGET_LIMIT;
  }
}

export function assemble(count: number): Sprocket {
  return new Sprocket();
}
