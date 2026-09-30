/** Shared, resolution-independent identity for light and dark surfaces. */
export function Brand({ className = '' }: { className?: string }) {
  return <span className={`netra-identity ${className}`}>
    <img className="netra-symbol" src="/brand/netra-symbol.svg" width="42" height="42" alt="" />
    <b className="netra-wordmark">netra<i>screen</i></b>
  </span>;
}
