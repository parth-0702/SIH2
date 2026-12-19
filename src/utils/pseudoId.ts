// Offline-safe pseudonymous patient ID generator using Crockford Base32.
// Never derives values from names, phone numbers, emails, Aadhaar, or sequential counters.
const CROCKFORD_ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
export const PSEUDO_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_-]{2,39}$/;

export function generatePseudoId(prefix = 'NS'): string {
  const cleanPrefix = prefix.replace(/[^A-Za-z0-9]/g, '').toUpperCase().slice(0, 6) || 'NS';
  const bytes = new Uint8Array(8);
  globalThis.crypto.getRandomValues(bytes);
  let code = '';
  for (let i = 0; i < bytes.length; i++) {
    code += CROCKFORD_ALPHABET[bytes[i] & 31];
  }
  return `${cleanPrefix}-${code.slice(0, 4)}-${code.slice(4, 8)}`;
}

export function isValidPseudoId(value: string): boolean {
  return PSEUDO_ID_PATTERN.test(value.trim());
}
