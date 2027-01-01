export async function readSource(path) {
  const response = await fetch(path);
  return response.ok ? response.text() : null;
}
