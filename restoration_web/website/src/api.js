// All communication with the Python server is in this file.
import { useEffect, useState } from "react";

async function readAnswer(response) {
  const isJson = response.headers.get("content-type")?.includes("json");
  const answer = isJson ? await response.json() : null;
  if (!response.ok || !answer) throw new Error(answer?.detail || "The Python server did not answer correctly.");
  return answer;
}

// useServer("/api/network") asks the server once and gives back { data, error, loading }.
// When the address changes, it asks again. The old data stays visible until the new data arrives.
export function useServer(address) {
  const [state, setState] = useState({ data: null, error: null, from: null });

  useEffect(() => {
    const request = new AbortController();
    fetch(address, { signal: request.signal })
      .then(readAnswer)
      .then((data) => setState({ data, error: null, from: address }))
      .catch((error) => {
        if (error.name === "AbortError") return; // the user already asked for something newer
        const noServer = error instanceof TypeError;
        setState({ data: null, from: address,
          error: noServer ? "The Python server is not running. Start it, then reload this page." : error.message });
      });
    return () => request.abort();
  }, [address]);

  return { data: state.data, error: state.error, loading: state.from !== address };
}

export async function uploadMatlabFile(file) {
  const response = await fetch(`/api/matlab/upload?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
  return readAnswer(response);
}
