import { getErrorMessage } from "./errors";

const asText = (message) => (typeof message === "string" ? message : JSON.stringify(message));

// Splits a Django REST framework error into per-field messages and a general message.
export function fieldErrorsFrom(error) {
  const data = error?.response?.data;
  if (!data || typeof data !== "object" || Array.isArray(data) || data.detail) {
    return { errors: {}, general: getErrorMessage(error) };
  }
  const errors = {};
  let general = "";
  for (const [field, messages] of Object.entries(data)) {
    const text = [].concat(messages).map(asText).join(" ");
    if (field === "non_field_errors") general = text;
    else errors[field] = text;
  }
  return { errors, general };
}

// Errors inside a list of line items: [{quantity_kg: ["..."]}, {}, ...] or ["a message"].
export function itemErrorsFrom(error, key = "items") {
  const raw = error?.response?.data?.[key];
  const rows = {};
  const messages = [];
  if (Array.isArray(raw)) {
    raw.forEach((entry, index) => {
      if (typeof entry === "string") messages.push(entry);
      else if (entry && typeof entry === "object") {
        const fields = {};
        for (const [field, text] of Object.entries(entry)) fields[field] = [].concat(text).join(" ");
        if (Object.keys(fields).length) rows[index] = fields;
      }
    });
  } else if (typeof raw === "string") {
    messages.push(raw);
  }
  return { rows, messages };
}