// Pure helpers so the rules can be unit-tested.
export function makeChecker(permissions) {
  const granted = new Set(permissions);
  return {
    can: (code) => granted.has(code),
    canAny: (codes) => !codes || codes.length === 0 || codes.some((c) => granted.has(c)),
  };
}