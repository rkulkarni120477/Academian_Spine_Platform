/** Prefer a resolved display name; never fall back to a user UUID. */
export function displayUserName(name?: string | null): string {
  const trimmed = name?.trim();
  return trimmed ? trimmed : "—";
}
