import { getSupabaseClient } from "./supabase";
import type {
  VideoFrameAnalysis,
  VideoAnalysisJob,
  VideoAnalysisResult,
  PublicCrowdStatus,
  PublicCrowdStatusCreate,
  PublicCrowdStatusApproval,
  PublicCrowdStatusResponse,
  EnvironmentalWeatherResponse,
  EnvironmentalAssessmentResponse,
  EnvironmentalAdvisory,
  EnvironmentalAdvisoryCreate,
  EnvironmentalAdvisoryUpdate,
  EnvironmentalReport,
  PublicFeedbackCreate,
  PublicFeedbackResponse,
  PublicFeedbackUpdate,
  PublicFeedbackReport,
  HelpErrorCategory,
} from "../types/videoAnalysis";

export class ApiRequestError extends Error {
  status?: number;
  category?: HelpErrorCategory;

  constructor(message: string, status?: number, category?: HelpErrorCategory) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.category = category;
  }
}

export function formatVideoDuration(seconds: number): string {
  return `${seconds.toFixed(1)} sec`;
}

export function formatDetectionConfidence(confidence: number | null): string {
  return confidence === null
    ? "No detections"
    : `${(confidence * 100).toFixed(1)}%`;
}

export function formatFrameDetectionConfidence(frame: VideoFrameAnalysis): string {
  if (frame.mean_detection_confidence !== null) {
    return formatDetectionConfidence(frame.mean_detection_confidence);
  }
  return frame.detections.length === 0 ? "No detections" : "Unavailable";
}

export function getAbnormalFlowStatusLabel(status: string): string {
  switch (status) {
    case "not_requested":
      return "Not Requested";
    case "completed":
      return "Completed";
    case "insufficient_frames":
      return "Insufficient Frames";
    case "failed":
      return "Failed";
    default:
      return status;
  }
}

export function getAbnormalFlowStatusColor(status: string): string {
  switch (status) {
    case "not_requested":
      return "#9c96a3";
    case "completed":
      return "#4c9870";
    case "insufficient_frames":
      return "#bc8e3d";
    case "failed":
      return "#c45d68";
    default:
      return "#9c96a3";
  }
}

export function formatAbnormalFlowDirection(degrees: number | null): string {
  if (degrees === null) return "Undetermined";
  const directions = [
    { label: "N", start: 337.5, end: 22.5 },
    { label: "NE", start: 22.5, end: 67.5 },
    { label: "E", start: 67.5, end: 112.5 },
    { label: "SE", start: 112.5, end: 157.5 },
    { label: "S", start: 157.5, end: 202.5 },
    { label: "SW", start: 202.5, end: 247.5 },
    { label: "W", start: 247.5, end: 292.5 },
    { label: "NW", start: 292.5, end: 337.5 },
  ];
  const normalized = ((degrees % 360) + 360) % 360;
  const match = directions.find((d) => {
    if (d.start <= d.end) {
      return normalized >= d.start && normalized < d.end;
    }
    return normalized >= d.start || normalized < d.end;
  });
  return match ? match.label : "Unknown";
}

export function formatAbnormalFlowEntropy(entropy: number | null): string {
  if (entropy === null) return "N/A";
  return entropy.toFixed(3);
}

export function formatAbnormalFlowMagnitude(magnitude: number | null): string {
  if (magnitude === null) return "N/A";
  return magnitude.toFixed(3);
}

export function formatPairsPerSecond(rate: number | null): string {
  if (rate === null) return "N/A";
  return `${rate.toFixed(2)} pairs/sec`;
}

export function getAbnormalFlowStatusDescription(status: string): string {
  switch (status) {
    case "not_requested":
      return "Abnormal flow analysis was not requested for this video.";
    case "completed":
      return "Abnormal flow analysis completed successfully.";
    case "insufficient_frames":
      return "The video is too short to produce optical flow measurements at the requested sampling rate.";
    case "failed":
      return "Abnormal flow analysis failed due to an error.";
    default:
      return "Unknown status.";
  }
}

export function getAbnormalFlowFailureDescription(failureCode: string | null): string {
  switch (failureCode) {
    case "video_open_failed":
      return "Could not open the video file for optical flow analysis.";
    case "insufficient_frames":
      return "Video is too short to produce optical flow measurements.";
    case "seek_failed":
      return "Could not seek to required frames in the video.";
    case "optical_flow_error":
      return "Optical flow computation failed due to an internal error.";
    case "invalid_metadata":
      return "Video metadata is invalid for optical flow analysis.";
    case "unexpected_error":
      return "An unexpected error occurred during optical flow analysis.";
    default:
      return "Unknown error.";
  }
}

export function getDirectionArrow(degrees: number | null): string {
  if (degrees === null) return "⬤";
  const normalized = ((degrees % 360) + 360) % 360;
  if (normalized >= 337.5 || normalized < 22.5) return "⬆";
  if (normalized < 67.5) return "⬈";
  if (normalized < 112.5) return "➡";
  if (normalized < 157.5) return "⬊";
  if (normalized < 202.5) return "⬇";
  if (normalized < 247.5) return "⬋";
  if (normalized < 292.5) return "⬅";
  if (normalized < 337.5) return "⬉";
  return "⬆";
}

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
  let category: HelpErrorCategory | undefined;
  try {
    const body: unknown = await response.json();
    if (typeof body === "object" && body !== null) {
      if ("error_category" in body) {
        const rawCategory = (body as Record<string, unknown>).error_category;
        if (typeof rawCategory === "string" && rawCategory.trim()) {
          category = rawCategory.trim() as HelpErrorCategory;
        }
      }
      // FastAPI returns validation errors as { detail: Array<{loc, msg, type}> }
      if ("detail" in body) {
        const detailValue = (body as Record<string, unknown>).detail;
        if (typeof detailValue === "string") {
          detail = detailValue;
        } else if (Array.isArray(detailValue)) {
          // FastAPI validation error format
          detail = detailValue
            .map((err: unknown) => {
              if (typeof err === "object" && err !== null && "msg" in err) {
                const loc = "loc" in err ? (err.loc as unknown[]).join(".") : "";
                return `${loc ? `${loc}: ` : ""}${err.msg as string}`;
              }
              return JSON.stringify(err);
            })
            .join("; ");
        }
      }
    }
  } catch {
    detail = `The video analysis API returned HTTP ${response.status}.`;
  }
  return new ApiRequestError(detail, response.status, category);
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

async function requestJsonPublic<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`);
  } catch {
    throw new ApiRequestError(
      `The video analysis backend at ${apiUrl} could not be reached. Check the backend and network connection.`,
      undefined,
      "network_error",
    );
  }
  if (!response.ok) throw await parseResponseError(response);
  return (await response.json()) as T;
}

async function requestJsonPublicPost<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiRequestError(
      `The video analysis backend at ${apiUrl} could not be reached. Check the backend and network connection.`,
      undefined,
      "network_error",
    );
  }
  if (!response.ok) throw await parseResponseError(response);
  return (await response.json()) as T;
}

function uploadWithProgress(
  file: File,
  onProgress: (progress: number) => void,
  enableAbnormalFlow: boolean,
): Promise<VideoAnalysisJob> {
  return getAccessToken().then(
    (token) =>
      new Promise<VideoAnalysisJob>((resolve, reject) => {
        const formData = new FormData();
        formData.append("file", file);
        formData.append("enable_abnormal_flow", enableAbnormalFlow ? "true" : "false");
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

async function requestJsonPost<T>(path: string, body: unknown): Promise<T> {
  const token = await getAccessToken();
  let response: Response;
  try {
    response = await fetch(`${apiUrl}${path}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(
      `The video analysis backend at ${apiUrl} could not be reached. Check the backend and network connection.`,
    );
  }
  if (!response.ok) throw await parseResponseError(response);
  return (await response.json()) as T;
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

  // Public Crowd Status (Phase 4C.1)
  publicCrowdStatus: {
    // Public endpoint (anonymous)
    get: (venueId: string) =>
      requestJsonPublic<PublicCrowdStatusResponse>(
        `/public/crowd-status?venue_id=${encodeURIComponent(venueId)}`,
      ),

    // Committee endpoints (authenticated)
    getAll: () =>
      requestJson<PublicCrowdStatus[]>("/public/crowd-status/committee"),
    getReviewQueue: () =>
      requestJson<PublicCrowdStatus[]>("/public/crowd-status/committee/review-queue"),
    create: (body: PublicCrowdStatusCreate) =>
      requestJsonPost<PublicCrowdStatus>("/public/crowd-status/committee/create", body),
    approve: (body: PublicCrowdStatusApproval) =>
      requestJsonPost<PublicCrowdStatus>("/public/crowd-status/committee/approve", body),
    reject: (body: PublicCrowdStatusApproval) =>
      requestJsonPost<PublicCrowdStatus>("/public/crowd-status/committee/reject", body),
    withdraw: (body: PublicCrowdStatusApproval) =>
      requestJsonPost<PublicCrowdStatus>("/public/crowd-status/committee/withdraw", body),
    submitForReview: (body: PublicCrowdStatusApproval) =>
      requestJsonPost<PublicCrowdStatus>("/public/crowd-status/committee/submit-for-review", body),
    update: (body: PublicCrowdStatusApproval) =>
      requestJsonPost<PublicCrowdStatus>("/public/crowd-status/committee/update", body),
  },

  // Environmental Risk Intelligence (Phase 5B)
  environmental: {
    // Public endpoints (no auth)
    getWeather: (venueId: string) =>
      requestJsonPublic<EnvironmentalWeatherResponse>(`/environmental/weather?venue_id=${encodeURIComponent(venueId)}`),
    getAssessment: (venueId: string) =>
      requestJsonPublic<EnvironmentalAssessmentResponse>(`/environmental/assessment?venue_id=${encodeURIComponent(venueId)}`),

    // Committee endpoints (authenticated)
    listAdvisories: () =>
      requestJson<EnvironmentalAdvisory[]>("/environmental/advisories"),
    createAdvisory: (body: EnvironmentalAdvisoryCreate) =>
      requestJsonPost<EnvironmentalAdvisory>("/environmental/advisories", body),
    getAdvisory: (advisoryId: string) =>
      requestJson<EnvironmentalAdvisory>(`/environmental/advisories/${encodeURIComponent(advisoryId)}`),
    updateAdvisory: (advisoryId: string, body: EnvironmentalAdvisoryUpdate) =>
      requestJsonPost<EnvironmentalAdvisory>(`/environmental/advisories/${encodeURIComponent(advisoryId)}/update`, body),
    withdrawAdvisory: (advisoryId: string) =>
      requestJsonPost<EnvironmentalAdvisory>(`/environmental/advisories/${encodeURIComponent(advisoryId)}/withdraw`, {}),

    // Environmental reports (reuse public_reports)
    listReports: () =>
      requestJson<EnvironmentalReport[]>("/environmental/reports"),
    verifyReport: (reportId: string) =>
      requestJsonPost<{ id: string; status: string; message: string }>(`/environmental/reports/${encodeURIComponent(reportId)}/verify`, {}),
    rejectReport: (reportId: string) =>
      requestJsonPost<{ id: string; status: string; message: string }>(`/environmental/reports/${encodeURIComponent(reportId)}/reject`, {}),
  },

  // Public Feedback (Phase 4D)
  publicFeedback: {
    // Public endpoint (no auth required)
    submit: (body: PublicFeedbackCreate) =>
      requestJsonPublicPost<PublicFeedbackResponse>("/public/feedback", body),

    // Committee endpoints (authenticated)
    list: () =>
      requestJson<PublicFeedbackReport[]>("/public/feedback"),
    get: (reportId: string) =>
      requestJson<PublicFeedbackReport>(`/public/feedback/${encodeURIComponent(reportId)}`),
    update: (reportId: string, body: PublicFeedbackUpdate) =>
      requestJsonPost<PublicFeedbackReport>(`/public/feedback/${encodeURIComponent(reportId)}/update`, body),
  },

  // Public Help Centre (Phase 4E)
  publicHelp: {
    chat: (body: { message: string; conversation_history?: { role: string; content: string }[] }) =>
      requestJsonPublicPost<{ response: string; source: string; faq_matched?: boolean }>(
        "/public/help/chat",
        body,
      ),
    getFaqs: () =>
      requestJsonPublic<{ faqs: { question: string; answer: string }[] }>("/public/help/faq"),
  },
};
