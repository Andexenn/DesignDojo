import DesignDojoApp from "./dojo-app";

/**
 * The dojo is one stateful client shell shared by two URLs:
 *
 * - `/`       — the lobby (pick a problem and a belt)
 * - `/arena/` — the live interview
 *
 * Rendering the shell from this layout keeps the in-progress session mounted
 * while the route changes, so moving between the lobby and the arena never
 * throws away the interview state. The route pages below only exist to give
 * each screen its own URL.
 */
export default function DojoLayout() {
  return <DesignDojoApp />;
}
