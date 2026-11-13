import { getSupabaseClient } from "./supabase";
import type {
  VideoAnalysisJob,
  VideoAnalysisResult,
} from "../types/videoAnalysis";

const apiUrl = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

async function getAccessToken(): Promise<string> {
  const { data, error } = await getSupabaseClient().auth.getSession();
  if (error) {
    throw new Error(`Could not read the current sign-in session: ${error.message}`);
  }
  if (!data.session?.access_token) {
    throw new Error("Sign in with a venue committee account to use video analysis.");
  }
  return data.session.access_token;
}

async function parseResponseError(response: Response): Promise<Error> {
  let detail = `The video analysis API returned HTTP ${response.status}.`;
  try {
    const body: unknown = await response.json();
    if (
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "string"
    ) {
      detail = body.detail;
    }
  } catch {
    detail = `The video analysis API returned HTTP ${response.status}.`;
  }
  return new Error(detail);
}

async function requestJson<T>(path: string): Promise<T> {
  const token = await getAccessToken();
  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    throw new Error(
      `The video analysis backend at ${apiUrl} could not be reached. Check the backend and network connection.`,
    );
  }
  if (!response.ok) throw await parseResponseError(response);
  return (await response.json()) as T;
}

function uploadWithProgress(
  file: File,
  onProgress: (progress: number) => void,
): Promise<VideoAnalysisJob> {
  return getAccessToken().then(
    (token) =>
      new Promise<VideoAnalysisJob>((resolve, reject) => {
        const formData = new FormData();
        formData.append("file", file);
        const request = new XMLHttpRequest();
        request.open("POST", `${apiUrl}/video-analyses`);
        request.setRequestHeader("Authorization", `Bearer ${token}`);
        request.upload.addEventListener("progress", (event) => {
          if (event.lengthComputable) {
            onProgress(Math.round((event.loaded / event.total) * 100));
          }
        });
        request.addEventListener("load", () => {
          let body: unknown;
          try {
            body = JSON.parse(request.responseText);
          } catch {
            reject(
              new Error(
                `The video analysis API returned an invalid response (HTTP ${request.status}).`,
              ),
            );
            return;
          }

          if (request.status < 200 || request.status >= 300) {
            const detail =
              typeof body === "object" &&
              body !== null &&
              "detail" in body &&
              typeof body.detail === "string"
                ? body.detail
                : `The video analysis API returned HTTP ${request.status}.`;
            reject(new Error(detail));
            return;
          }
          resolve(body as VideoAnalysisJob);
        });
        request.addEventListener("error", () => {
          reject(
            new Error(
              `The video analysis backend at ${apiUrl} could not be reached. Check the backend and network connection.`,
            ),
          );
        });
        request.addEventListener("abort", () => {
          reject(new Error("The video upload was cancelled."));
        });
        request.send(formData);
      }),
  );
}

async function requestVideoBlob(path: string): Promise<Blob> {
  const token = await getAccessToken();
  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    throw new Error(
      `The video analysis backend at ${apiUrl} could not be reached. Check the backend and network connection.`,
    );
  }
  if (!response.ok) throw await parseResponseError(response);
  return response.blob();
}

export const videoAnalysisApi = {
  list: () => requestJson<VideoAnalysisJob[]>("/video-analyses"),
  get: (jobId: string) =>
    requestJson<VideoAnalysisJob>(
      `/video-analyses/${encodeURIComponent(jobId)}`,
    ),
  result: (jobId: string) =>
    requestJson<VideoAnalysisResult>(
      `/video-analyses/${encodeURIComponent(jobId)}/result`,
    ),
  original: (jobId: string) =>
    requestVideoBlob(
      `/video-analyses/${encodeURIComponent(jobId)}/original`,
    ),
  annotated: (jobId: string) =>
    requestVideoBlob(
      `/video-analyses/${encodeURIComponent(jobId)}/annotated`,
    ),
  upload: uploadWithProgress,
};
