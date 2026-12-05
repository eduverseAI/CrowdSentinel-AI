import { useEffect, useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
import type { PublicCrowdStatusResponse, PublicCrowdStatusStatus } from "../types/videoAnalysis";
import "./PublicCrowdStatus.css";

function statusLabel(status: PublicCrowdStatusStatus | null): string {
  if (!status) return "Not assessed";
  switch (status) {
    case "APPROVED":
      return "Yes — Unusual movement observed";
    case "REJECTED":
      return "No — No unusual movement";
    case "NOT_ASSESSED":
    case "PENDING_REVIEW":
    case "WITHDRAWN":
    default:
      return "Not assessed";
  }
}

function statusColor(status: PublicCrowdStatusStatus | null): string {
  if (!status) return "#9c96a3";
  switch (status) {
    case "APPROVED":
      return "#c45d68"; // Red for unusual movement
    case "REJECTED":
      return "#4c9870"; // Green for no unusual movement
    case "NOT_ASSESSED":
    case "PENDING_REVIEW":
    case "WITHDRAWN":
    default:
      return "#9c96a3";
  }
}

type PublicCrowdStatusState = "loading" | "available" | "empty" | "unavailable";

export default function PublicCrowdStatus({ venueId }: { venueId: string }) {
  const [data, setData] = useState<PublicCrowdStatusResponse | null>(null);
  const [state, setState] = useState<PublicCrowdStatusState>("loading");
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    let active = true;
    videoAnalysisApi.publicCrowdStatus.get(venueId)
      .then((result) => {
        if (active) {
          setData(result);
          const hasData = result && (
            result.crowd_count !== null ||
            result.crowd_density_per_m2 !== null ||
            result.unusual_movement_status !== null ||
            result.pathway_area_m2 !== null ||
            result.pathway_width_m !== null
          );
          setState(hasData ? "available" : "empty");
        }
      })
      .catch((error) => {
        if (active) {
          const message = error instanceof Error ? error.message : "Failed to load crowd status.";
          setErrorMessage(message);
          // Check if it's a 503 Service Unavailable error
          if (message.includes("503") || message.toLowerCase().includes("temporarily unavailable")) {
            setState("unavailable");
          } else {
            setState("empty"); // Other errors show empty state with error message
          }
        }
      });
    return () => { active = false; };
  }, [venueId]);

  if (state === "loading") {
    return (
      <section className="public-crowd-status-section" aria-labelledby="public-crowd-status-title">
        <div className="public-crowd-status-loading">
          <span className="loading-spinner" aria-hidden="true" />
          <span>Loading crowd status…</span>
        </div>
      </section>
    );
  }

  if (state === "unavailable") {
    return (
      <section className="public-crowd-status-section" aria-labelledby="public-crowd-status-title">
        <div className="public-crowd-status-unavailable" role="alert">
          <p>Crowd information is temporarily unavailable. Please try again later.</p>
          <button
            type="button"
            className="retry-button"
            onClick={() => window.location.reload()}
          >
            Retry
          </button>
        </div>
      </section>
    );
  }

  if (state === "empty") {
    return (
      <section className="public-crowd-status-section" aria-labelledby="public-crowd-status-title">
        <div className="public-crowd-status-empty">
          <h2 id="public-crowd-status-title">Crowd Status</h2>
          <p>No reviewed crowd information is currently available for this venue.</p>
          {errorMessage && <p className="error-detail">{errorMessage}</p>}
          <p className="disclaimer">{data?.disclaimer}</p>
        </div>
      </section>
    );
  }

  return (
    <section className="public-crowd-status-section" aria-labelledby="public-crowd-status-title">
      <h2 id="public-crowd-status-title">Crowd Status</h2>
      <div className="public-crowd-status-grid">
        <div className="public-crowd-status-card">
          <span className="card-label">Crowd Count</span>
          <strong className="card-value">{data!.crowd_count !== null ? data!.crowd_count : "Unavailable"}</strong>
        </div>
        <div className="public-crowd-status-card">
          <span className="card-label">Crowd Density</span>
          <strong className="card-value">
            {data!.crowd_density_per_m2 !== null
              ? `${data!.crowd_density_per_m2.toFixed(2)} people/m²`
              : "Unavailable"}
          </strong>
        </div>
        <div className="public-crowd-status-card">
          <span className="card-label">Unusual Movement</span>
          <strong className="card-value" style={{ color: statusColor(data!.unusual_movement_status ?? null) }}>
            {statusLabel(data!.unusual_movement_status ?? null)}
          </strong>
        </div>
        <div className="public-crowd-status-card">
          <span className="card-label">Pathway Area</span>
          <strong className="card-value">
            {data!.pathway_area_m2 !== null
              ? `${data!.pathway_area_m2} m²`
              : "Unavailable"}
          </strong>
        </div>
        <div className="public-crowd-status-card">
          <span className="card-label">Pathway Width</span>
          <strong className="card-value">
            {data!.pathway_width_m !== null
              ? `${data!.pathway_width_m} m`
              : "Unavailable"}
          </strong>
        </div>
      </div>
      <p className="public-crowd-status-disclaimer">
        {data!.disclaimer} Crowd count reflects the maximum number of people detected in any
        single sampled frame; it is not an estimate of total venue population.
      </p>
    </section>
  );
}