import { useEffect, useMemo, useState, type ChangeEvent, type FormEvent } from "react";
import {
  formatDetectionConfidence,
  formatFrameDetectionConfidence,
  formatVideoDuration,
  videoAnalysisApi,
} from "../../lib/videoAnalysis";
import type {
  VideoAnalysisJob,
  VideoAnalysisResult,
} from "../../types/videoAnalysis";
import { Card, SectionHeader } from "./DashboardPrimitives";
import {
  SpatialConcentrationHeatmap,
  AbnormalFlowAnalysis,
} from "./ExperimentalAnalysis";
import "./video-analysis.css";
import "./ExperimentalAnalysis.css";

const maximumUploadBytes = 100 * 1024 * 1024;
const maximumDurationSeconds = 60;
const acceptedExtensions = new Set([
  ".avi",
  ".m4v",
  ".mkv",
  ".mov",
  ".mp4",
  ".ogv",
  ".webm",
]);

function upsertJob(
  current: VideoAnalysisJob[],
  next: VideoAnalysisJob,
): VideoAnalysisJob[] {
  return [next, ...current.filter((job) => job.job_id !== next.job_id)];
}

function statusLabel(status: VideoAnalysisJob["status"]): string {
  return status === "queued"
    ? "Queued"
    : status === "processing"
      ? "Processing"
      : status === "completed"
        ? "Complete"
        : "Failed";
}

export default function VideoAnalysisModule() {
  const [history, setHistory] = useState<VideoAnalysisJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localFileJobId, setLocalFileJobId] = useState("");
  const [localPreviewUrl, setLocalPreviewUrl] = useState("");
  const [originalPreviewUrl, setOriginalPreviewUrl] = useState("");
  const [annotatedPreviewUrl, setAnnotatedPreviewUrl] = useState("");
  const [result, setResult] = useState<VideoAnalysisResult | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [fileError, setFileError] = useState("");
  const [enableAbnormalFlow, setEnableAbnormalFlow] = useState(false);

  const selectedJob = useMemo(
    () => history.find((job) => job.job_id === selectedJobId) ?? null,
    [history, selectedJobId],
  );
  const selectedJobUsesLocalFile =
    Boolean(selectedJobId) && selectedJobId === localFileJobId;
  const showLocalFilePreview =
    Boolean(selectedFile) && (!selectedJobId || selectedJobUsesLocalFile);
  const originalVideoUrl = showLocalFilePreview
    ? localPreviewUrl
    : originalPreviewUrl;

  useEffect(() => {
    let active = true;
    videoAnalysisApi
      .list()
      .then((jobs) => {
        if (!active) return;
        setHistory(jobs);
        if (jobs[0]) setSelectedJobId(jobs[0].job_id);
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "Analysis history could not be loaded.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedJobId) {
      setOriginalPreviewUrl("");
      setAnnotatedPreviewUrl("");
      setResult(null);
      return;
    }

    if (selectedJobUsesLocalFile) {
      setOriginalPreviewUrl("");
      return;
    }

    let active = true;
    let objectUrl = "";
    setOriginalPreviewUrl("");
    videoAnalysisApi
      .original(selectedJobId)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setOriginalPreviewUrl(objectUrl);
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "The original uploaded video could not be loaded.",
          );
        }
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [selectedJobId, selectedJobUsesLocalFile]);

  useEffect(() => {
    if (!selectedFile) {
      setLocalPreviewUrl("");
      return;
    }
    const objectUrl = URL.createObjectURL(selectedFile);
    setLocalPreviewUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [selectedFile]);

  useEffect(() => {
    if (!selectedJobId) return;
    let active = true;
    let timer: number | undefined;

    async function pollSelectedJob() {
      try {
        const job = await videoAnalysisApi.get(selectedJobId);
        if (!active) return;
        setHistory((current) => upsertJob(current, job));
        if (job.status === "queued" || job.status === "processing") {
          timer = window.setTimeout(pollSelectedJob, 1500);
          return;
        }
        if (job.status === "failed") {
          setLoadError(job.error || "Video analysis failed.");
          return;
        }

        const [analysis, annotatedBlob] = await Promise.all([
          videoAnalysisApi.result(selectedJobId),
          videoAnalysisApi.annotated(selectedJobId),
        ]);
        if (!active) return;
        setResult(analysis);
        const nextObjectUrl = URL.createObjectURL(annotatedBlob);
        setAnnotatedPreviewUrl((previous) => {
          if (previous) URL.revokeObjectURL(previous);
          return nextObjectUrl;
        });
      } catch (error) {
        if (active) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "Video analysis status could not be retrieved.",
          );
        }
      }
    }

    setLoadError("");
    setResult(null);
    setAnnotatedPreviewUrl("");
    void pollSelectedJob();
    return () => {
      active = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [selectedJobId]);

  useEffect(
    () => () => {
      if (originalPreviewUrl) URL.revokeObjectURL(originalPreviewUrl);
      if (annotatedPreviewUrl) URL.revokeObjectURL(annotatedPreviewUrl);
    },
    [originalPreviewUrl, annotatedPreviewUrl],
  );

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    setFileError("");
    setLoadError("");
    setUploadProgress(null);
    setSelectedJobId("");
    setLocalFileJobId("");
    setSelectedFile(null);
    if (!file) return;

    const extension = `.${file.name.split(".").pop()?.toLowerCase() ?? ""}`;
    if (!acceptedExtensions.has(extension)) {
      setFileError("Choose an MP4, M4V, MOV, AVI, MKV, OGV, or WebM video.");
      return;
    }
    if (file.size > maximumUploadBytes) {
      setFileError("Video uploads are limited to 100 MB.");
      return;
    }
    setSelectedFile(file);
  }

  async function submitVideo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile || isUploading) return;
    setIsUploading(true);
    setLoadError("");
    setUploadProgress(0);
    try {
      const job = await videoAnalysisApi.upload(
        selectedFile,
        setUploadProgress,
        enableAbnormalFlow,
      );
      setHistory((current) => upsertJob(current, job));
      setSelectedJobId(job.job_id);
      setLocalFileJobId(job.job_id);
      setResult(null);
      const latestHistory = await videoAnalysisApi.list();
      setHistory(latestHistory);
    } catch (error) {
      setLoadError(
        error instanceof Error
          ? error.message
          : "The video could not be uploaded.",
      );
    } finally {
      setIsUploading(false);
    }
  }

  function selectHistoryJob(job: VideoAnalysisJob) {
    setLoadError("");
    setSelectedFile(null);
    setLocalFileJobId("");
    setSelectedJobId(job.job_id);
  }

  return (
    <Card className="video-analysis-module" id="video-analysis">
      <SectionHeader
        title="Recorded video analysis"
        detail="Upload a short authorised clip for CPU-based person detection."
        action={<span className="video-demo-badge">RESEARCH · DEMO</span>}
      />

      <p className="video-analysis-disclaimer">
        This is generic video analysis, not a recording or measurement from a
        registered venue or area. Sampled-frame person counts are not estimates
        of total venue population, crowd density, or emergency guidance. No
        identity tracking is performed.
      </p>

      <div className="video-analysis-grid">
        <div className="video-analysis-main">
          <form className="video-upload-form" onSubmit={submitVideo}>
            <label htmlFor="analysis-video-file">Choose a recorded video</label>
            <div className="video-upload-controls">
              <input
                id="analysis-video-file"
                name="video"
                type="file"
                accept="video/mp4,video/x-m4v,video/quicktime,video/x-msvideo,video/x-matroska,video/webm,.ogv"
                onChange={handleFileChange}
                aria-describedby="video-file-help"
              />
              <button
                type="submit"
                className="video-submit-button"
                disabled={!selectedFile || isUploading}
              >
                {isUploading ? "Uploading…" : "Upload and analyse"}
              </button>
            </div>
            <small id="video-file-help">
              MP4, M4V, MOV, AVI, MKV, OGV, or WebM · up to 100 MB and{" "}
              {maximumDurationSeconds} seconds
            </small>
            {fileError && (
              <p className="video-inline-error" role="alert">
                {fileError}
              </p>
            )}
            {selectedFile && (
              <p className="video-file-selected">
                {selectedFile.name} · {(selectedFile.size / (1024 * 1024)).toFixed(1)} MB
              </p>
            )}
            <label className="video-abnormal-flow-option">
              <input
                type="checkbox"
                checked={enableAbnormalFlow}
                onChange={(e) => setEnableAbnormalFlow(e.target.checked)}
                disabled={isUploading}
              />
              <span>Enable Experimental Abnormal Flow Analysis</span>
              <small>
                Performs an additional optical-flow analysis pass. Increases processing time.
              </small>
            </label>
            {uploadProgress !== null && (
              <div className="video-upload-progress" role="status">
                <span>Upload progress</span>
                <progress value={uploadProgress} max="100">
                  {uploadProgress}%
                </progress>
                <strong>{uploadProgress}%</strong>
              </div>
            )}
          </form>

          {loadError && (
            <p className="video-inline-error" role="alert">
              {loadError}
            </p>
          )}

          {selectedJob && (
            <section className="video-job-status" aria-live="polite">
              <div className="video-job-status-heading">
                <span className={`video-status-dot ${selectedJob.status}`} />
                <strong>{statusLabel(selectedJob.status)}</strong>
                <span>{selectedJob.filename}</span>
              </div>
              {(selectedJob.status === "queued" ||
                selectedJob.status === "processing") && (
                <progress
                  className="video-processing-progress"
                  value={selectedJob.progress_percent}
                  max="100"
                  aria-label={`Processing ${selectedJob.progress_percent}%`}
                />
              )}
              {selectedJob.status === "failed" && selectedJob.error && (
                <p className="video-inline-error" role="alert">
                  {selectedJob.error}
                </p>
              )}
            </section>
          )}

          <div className="video-preview-grid">
            <section className="video-preview-card">
              <h3>Original upload</h3>
              {originalVideoUrl ? (
                <video
                  src={originalVideoUrl}
                  controls
                  preload="metadata"
                  aria-label="Original uploaded video preview"
                />
              ) : (
                <div className="video-preview-placeholder">
                  Select a recorded clip to preview it here.
                </div>
              )}
            </section>
            <section className="video-preview-card">
              <h3>Annotated sample frames</h3>
              {annotatedPreviewUrl ? (
                <video
                  src={annotatedPreviewUrl}
                  controls
                  preload="metadata"
                  aria-label="YOLO annotated video preview"
                />
              ) : (
                <div className="video-preview-placeholder">
                  {selectedJob?.status === "processing" ||
                  selectedJob?.status === "queued"
                    ? "The annotated preview will appear when processing finishes."
                    : "No annotated video is available yet."}
                </div>
              )}
            </section>
          </div>

          {result && selectedJob?.status === "completed" && (
            <section className="video-results" aria-labelledby="video-results-title">
              <h3 id="video-results-title">Observed analysis results</h3>
              <div className="video-result-summary">
                <div>
                  <span>Maximum observed in a sampled frame</span>
                  <strong>{result.summary.maximum_observed_count}</strong>
                </div>
                <div>
                  <span>Average observed per sampled frame</span>
                  <strong>{result.summary.average_observed_count.toFixed(2)}</strong>
                </div>
                <div>
                  <span>Sampled frames</span>
                  <strong>{result.summary.sampled_frames}</strong>
                </div>
                <div>
                  <span>Processing duration</span>
                  <strong>{formatVideoDuration(result.summary.processing_duration_seconds)}</strong>
                </div>
                <div>
                  <span>Average detection confidence</span>
                  <strong>
                    {formatDetectionConfidence(result.summary.average_detection_confidence)}
                  </strong>
                </div>
                <div>
                  <span>Input video duration</span>
                  <strong>{formatVideoDuration(result.summary.video_duration_seconds)}</strong>
                </div>
              </div>
              <p className="video-model-caption">
                {result.summary.model_name} · {result.summary.model_license} ·
                sampled once per second · no model accuracy claim
              </p>
              <div className="video-frame-table-wrap">
                <table className="video-frame-table">
                  <caption>Observed detections at sampled timestamps</caption>
                  <thead>
                    <tr>
                      <th scope="col">Timestamp</th>
                      <th scope="col">Observed people</th>
                      <th scope="col">Mean box confidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.frames.map((frame) => (
                      <tr key={frame.timestamp_seconds}>
                        <td>{formatVideoDuration(frame.timestamp_seconds)}</td>
                        <td>{frame.person_count}</td>
                        <td>{formatFrameDetectionConfidence(frame)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {result && selectedJob?.status === "completed" && (
            <section className="experimental-analysis-results" aria-labelledby="experimental-analysis-title">
              <h3 id="experimental-analysis-title">Experimental Analysis</h3>
              {result.experimental_spatial_concentration && (
                <SpatialConcentrationHeatmap data={result.experimental_spatial_concentration} />
              )}
              {result.experimental_abnormal_flow && (
                <AbnormalFlowAnalysis data={result.experimental_abnormal_flow} />
              )}
            </section>
          )}
        </div>

        <aside className="video-analysis-history">
          <h3>Analysis history</h3>
          {history.length ? (
            <div className="video-history-list">
              {history.map((job) => (
                <button
                  type="button"
                  key={job.job_id}
                  className={`video-history-item ${job.job_id === selectedJobId ? "selected" : ""}`}
                  onClick={() => selectHistoryJob(job)}
                  aria-pressed={job.job_id === selectedJobId}
                >
                  <span className={`video-status-dot ${job.status}`} />
                  <span className="video-history-copy">
                    <strong>{job.filename}</strong>
                    <small>
                      {new Date(job.created_at).toLocaleString()} ·{" "}
                      {job.summary
                        ? `${job.summary.sampled_frames} sampled frames`
                        : statusLabel(job.status)}
                    </small>
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <p className="video-history-empty">
              {loadError
                ? "History is unavailable until the backend can be reached."
                : "Uploaded analyses will appear here."}
            </p>
          )}
          <p className="video-retention-note">
            Local demo history is kept temporarily and is cleared after 24 hours.
          </p>
        </aside>
      </div>
    </Card>
  );
}
