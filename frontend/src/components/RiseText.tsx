import { Fragment, type CSSProperties } from "react";

/**
 * A headline whose words rise out of a mask, in turn. Same grammar as the
 * intro's own name (letters rising from a clipped line), so the hand-off from
 * the intro to the page is one gesture, not two. Pure CSS (`.rise-w` in
 * globals.css): it holds while the intro plays, runs when the intro lets go,
 * and is simply the sentence under `prefers-reduced-motion`.
 *
 * The words stay real text separated by real spaces, so the heading reads and
 * wraps exactly as the plain string would.
 */
export function RiseText({ children }: { children: string }) {
  return (
    <>
      {children.split(" ").map((word, i) => (
        <Fragment key={i}>
          {i > 0 ? " " : null}
          <span className="rise-w">
            <span style={{ ["--i" as string]: i } as CSSProperties}>{word}</span>
          </span>
        </Fragment>
      ))}
    </>
  );
}
