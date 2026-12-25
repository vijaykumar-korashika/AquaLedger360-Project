// Turns Django REST framework errors into one readable message.
export function getErrorMessage(error) {
  const data = error?.response?.data;
  if (!data) return error?.message ?? "Something went wrong.";
  if (typeof data === "string") return data.slice(0, 200);
  if (data.detail) return String(data.detail);
  const parts = Object.entries(data).map(([field, messages]) => {
    const text = [].concat(messages).join(" ");
    return field === "non_field_errors" ? text : `${field}: ${text}`;
  });
  return parts.join(" | ") || "The request failed.";
}