async function request(path, options) {
  const response = await fetch(path, options);
  const data = await response.json().catch(() => null);
  if (data?.api !== "play-api-1") throw new Error("The check provider did not return a play-api-1 response.");
  if (!response.ok) throw new Error(data.detail || data.error || `Provider error ${response.status}`);
  return data;
}

export const listQuests = signal => request("/api/quests", { signal });
export const loadQuest = ({ world, name }, signal) =>
  request(`/api/quest/${encodeURIComponent(world)}/${encodeURIComponent(name)}`, { signal });

const post = (path, payload, signal) => request(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), signal,
});

export const saveProof = (payload, signal) => post("/api/save", payload, signal);
export const listJournal = signal => request("/api/journal", { signal });

export function assetLoader(signal) {
  const urls = new Set();
  const release = url => {
    if (urls.delete(url)) URL.revokeObjectURL(url);
  };
  signal?.addEventListener("abort", () => {
    for (const url of urls) release(url);
  }, { once: true });
  return {
    release,
    async text(path) {
      const { base64 } = await request(path, { signal });
      signal?.throwIfAborted();
      const decoded = atob(base64);
      return new TextDecoder().decode(Uint8Array.from(decoded, c => c.charCodeAt(0)));
    },
    async load(path) {
      const { base64, type } = await request(path, { signal });
      signal?.throwIfAborted();
      const decoded = atob(base64);
      const bytes = new Uint8Array(decoded.length);
      for (let i = 0; i < decoded.length; i++) bytes[i] = decoded.charCodeAt(i);
      const url = URL.createObjectURL(new Blob([bytes], { type }));
      urls.add(url);
      return url;
    },
  };
}

export const journalAsset = path =>
  "/api/journal/file/" + path.split("/").map(encodeURIComponent).join("/") + "?encoding=base64";
export const jobAsset = (job, name) => `/api/media/${encodeURIComponent(job)}/${encodeURIComponent(name)}`;

export const checkProof = (payload, update, options) => runJob("/api/check", payload, update, options);

export async function runJob(path, payload, update,
  { signal, pause = () => new Promise(resolve => setTimeout(resolve, 500)) } = {}) {
  const { job, position } = await post(path, payload, signal);
  const address = `/api/job/${encodeURIComponent(job)}`;
  const cancel = () => { fetch(address, { method: "DELETE" }).catch(() => {}); };
  if (signal?.aborted) return cancel();
  signal?.addEventListener("abort", cancel, { once: true });
  try {
    update({ job, state: "queued", position });
    while (true) {
      const reply = await request(address, { signal });
      if (signal?.aborted) return;
      update(reply);
      if (reply.state !== "queued" && reply.state !== "running") return reply;
      await pause();
      if (signal?.aborted) return;
    }
  } finally {
    signal?.removeEventListener("abort", cancel);
  }
}
