const base = import.meta.env.VITE_API_BASE_URL || '';

export async function api(path, options) {
  const response = await fetch(base + '/api' + path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`);
  }
  return response;
}
