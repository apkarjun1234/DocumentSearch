export const BACKEND_UNAVAILABLE_EVENT = 'docuvault:backend-unavailable'

export async function apiFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  try {
    const response = await fetch(input, init)
    if ([500, 502, 504].includes(response.status)) {
      window.dispatchEvent(new Event(BACKEND_UNAVAILABLE_EVENT))
    }
    return response
  } catch (error) {
    if (!(error instanceof DOMException && error.name === 'AbortError') && !init?.signal?.aborted) {
      window.dispatchEvent(new Event(BACKEND_UNAVAILABLE_EVENT))
    }
    throw error
  }
}
