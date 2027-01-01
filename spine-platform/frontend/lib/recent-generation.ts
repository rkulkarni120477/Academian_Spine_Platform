const STORAGE_PREFIX = "stride.generation.";

export function rememberGeneration(
  spineId: string,
  generationId: string,
): void {
  try {
    window.localStorage.setItem(`${STORAGE_PREFIX}${spineId}`, generationId);
  } catch {
    return;
  }
}

export function recallGeneration(spineId: string): string | null {
  try {
    return window.localStorage.getItem(`${STORAGE_PREFIX}${spineId}`);
  } catch {
    return null;
  }
}
