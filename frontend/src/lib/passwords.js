export const MIN_LENGTH = 8;

// The live checklist shown while typing. The server applies the final rules.
export function passwordChecks({ current = "", next = "" }) {
  return [
    { id: "length", label: `At least ${MIN_LENGTH} characters`, ok: next.length >= MIN_LENGTH },
    { id: "numeric", label: "Not only digits", ok: next.length > 0 && !/^\d+$/.test(next) },
    { id: "different", label: "Different from your current password", ok: next.length > 0 && next !== current },
  ];
}

const MESSAGES = {
  length: `Use at least ${MIN_LENGTH} characters.`,
  numeric: "A password cannot be only digits.",
  different: "Choose a password different from the current one.",
};

export function validatePasswordChange({ current, next, confirm }) {
  const errors = {};
  if (!current) errors.current = "Enter your current password.";
  const failed = passwordChecks({ current, next }).find((check) => !check.ok);
  if (failed) errors.next = MESSAGES[failed.id];
  if (confirm !== next) errors.confirm = "The passwords do not match.";
  return errors;
}