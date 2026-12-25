// Same rules as the backend, for instant feedback. The server remains the authority.
export const PHONE_PATTERN = /^[6-9]\d{9}$/;
export const GSTIN_PATTERN = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const validators = {
  required: (value) => (String(value ?? "").trim() ? null : "This field is required."),
  phone: (value) =>
    !value || PHONE_PATTERN.test(value) ? null : "Enter a valid 10-digit mobile number.",
  email: (value) =>
    EMAIL_PATTERN.test(String(value ?? "").trim()) ? null : "Enter a valid email address.",
  gstin: (value) =>
    !value || GSTIN_PATTERN.test(String(value).toUpperCase()) ? null : "Enter a valid GSTIN.",
  nonNegative: (value) => (value === "" || Number(value) >= 0 ? null : "Cannot be negative."),
  positive: (value) => (Number(value) > 0 ? null : "Must be greater than zero."),
};

// Runs each field's rules in order and keeps the first failure per field.
export function validate(fields, values) {
  const errors = {};
  for (const field of fields) {
    for (const rule of field.rules ?? []) {
      const message = rule(values[field.name]);
      if (message) {
        errors[field.name] = message;
        break;
      }
    }
  }
  return errors;
}