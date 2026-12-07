/**
 * Message templates say "{대학명}" instead of a hardcoded university, and the
 * forms fill in the signed-in tenant's name (auth store `tenantName`).
 */
export const UNIVERSITY_TOKEN = "{대학명}";

/** Replace the token with the university name; leaves it in place until the name is known. */
export function fillUniversity(text: string, name: string | null | undefined): string {
  return name ? text.replaceAll(UNIVERSITY_TOKEN, name) : text;
}
