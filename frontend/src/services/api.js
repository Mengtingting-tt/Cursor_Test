const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers ?? {}),
    },
    ...options,
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }

  return response.json();
}

export async function fetchHealth() {
  return request('/api/health');
}

export async function fetchSessions() {
  return request('/api/sessions');
}

export async function createSession(title) {
  return request('/api/sessions', {
    method: 'POST',
    body: JSON.stringify({ title }),
  });
}

export async function fetchMessages(sessionId) {
  return request(`/api/sessions/${sessionId}/messages`);
}

export async function queryChat(sessionId, question) {
  return request('/api/chat/query', {
    method: 'POST',
    body: JSON.stringify({
      session_id: sessionId,
      question,
      stream: false,
    }),
  });
}

export async function fetchSchema() {
  return request('/api/schema');
}

export async function queryChatStream(sessionId, question, onChunk) {
  const response = await fetch(`${API_BASE_URL}/api/chat/query/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      session_id: sessionId,
      question,
      stream: true,
    }),
  });

  if (!response.ok || !response.body) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split('\n\n');
    buffer = parts.pop() ?? '';
    for (const part of parts) {
      const line = part.trim();
      if (!line.startsWith('data:')) continue;
      const payload = line.slice(5).trim();
      if (payload === '[DONE]') {
        return;
      }
      try {
        const parsed = JSON.parse(payload);
        onChunk?.(parsed);
      } catch {
        // ignore malformed chunk
      }
    }
  }
}
