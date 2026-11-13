export type VideoAnalysisStatus =
  | "queued"
  | "processing"
  | "completed"
  | "failed";

export interface VideoAnalysisSummary {
  video_duration_seconds: number;
  sampled_frames: number;
  maximum_observed_count: number;
  average_observed_count: number;
  average_detection_confidence: number | null;
  processing_duration_seconds: number;
  model_name: string;
  model_license: string;
}

export interface VideoPersonDetection {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  confidence: number;
}

export interface VideoFrameAnalysis {
  timestamp_seconds: number;
  person_count: number;
  detections: VideoPersonDetection[];
}

export interface VideoAnalysisResult {
  summary: VideoAnalysisSummary;
  frames: VideoFrameAnalysis[];
}

export interface VideoAnalysisJob {
  job_id: string;
  filename: string;
  status: VideoAnalysisStatus;
  progress_percent: number;
  created_at: string;
  updated_at: string;
  duration_seconds: number;
  error: string | null;
  summary: VideoAnalysisSummary | null;
}
