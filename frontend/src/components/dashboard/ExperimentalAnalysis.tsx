import type {
  ExperimentalAbnormalFlowResult,
  ExperimentalSpatialConcentrationResult,
} from "../../types/videoAnalysis";
import {
  formatAbnormalFlowMagnitude,
  formatAbnormalFlowEntropy,
  formatAbnormalFlowDirection,
  formatPairsPerSecond,
  getAbnormalFlowStatusLabel,
  getAbnormalFlowStatusColor,
  getAbnormalFlowStatusDescription,
  getAbnormalFlowFailureDescription,
  getDirectionArrow,
} from "../../lib/videoAnalysis";
import "./ExperimentalAnalysis.css";

interface SpatialConcentrationProps {
  data: ExperimentalSpatialConcentrationResult | null;
}

export function SpatialConcentrationHeatmap({ data }: SpatialConcentrationProps) {
  if (!data) return null;

  return (
    <section className="experimental-spatial-concentration">
      <h4>Experimental Spatial Concentration</h4>
      <p className="experimental-disclaimer">
        This represents relative 2D image-space spatial concentration across the camera frame;
        it DOES NOT calculate physical crowd density (people/m²), physical venue area, or total population.
      </p>

      <div className="spatial-concentration-grid">
        <div className="heatmap-container">
          <div
            className="heatmap-grid"
            style={{
              gridTemplateColumns: `repeat(${data.relative_concentration[0].length}, 1fr)`,
              gridTemplateRows: `repeat(${data.relative_concentration.length}, 1fr)`,
            } as React.CSSProperties}
          >
            {data.relative_concentration.map((row, rowIndex) =>
              row.map((value, colIndex) => (
                <div
                  key={`${rowIndex}-${colIndex}`}
                  className="heatmap-cell"
                  style={{
                    backgroundColor: `rgba(95, 131, 172, ${Math.max(
                      0.1,
                      value / Math.max(...data.relative_concentration.flat(), 0.001)
                    )})`,
                  } as React.CSSProperties}
                  title={`Row ${rowIndex}, Col ${colIndex}: ${(value * 100).toFixed(1)}%`}
                >
                  {value > 0.05 && (
                    <span className="heatmap-value">
                      {(value * 100).toFixed(1)}%
                    </span>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        <div className="heatmap-legend">
          <div className="legend-gradient" />
          <div className="legend-labels">
            <span>Low</span>
            <span>High</span>
          </div>
        </div>

        <div className="spatial-meta">
          <div className="meta-item">
            <span className="meta-label">Total Frames Analyzed</span>
            <span className="meta-value">{data.total_frames_analyzed}</span>
          </div>
          <div className="meta-item">
            <span className="meta-label">Frames with Detections</span>
            <span className="meta-value">{data.frames_with_detections}</span>
          </div>
          <div className="meta-item">
            <span className="meta-label">Frames Used for Averaging</span>
            <span className="meta-value">{data.frames_used_for_averaging}</span>
          </div>
          {data.peak_cell && (
            <div className="meta-item">
              <span className="meta-label">Peak Concentration Cell</span>
              <span className="meta-value">
                Row {data.peak_cell[0]}, Col {data.peak_cell[1]}
              </span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

interface AbnormalFlowProps {
  data: ExperimentalAbnormalFlowResult | null;
}

export function AbnormalFlowAnalysis({ data }: AbnormalFlowProps) {
  if (!data) return null;

  return (
    <section className="experimental-abnormal-flow">
      <div className="abnormal-flow-header">
        <h4>Experimental Abnormal Flow Analysis</h4>
        <span
          className="flow-status-badge"
          style={{ backgroundColor: getAbnormalFlowStatusColor(data.status) }}
        >
          {getAbnormalFlowStatusLabel(data.status)}
        </span>
      </div>

      <p className="experimental-disclaimer">
        Experimental dense optical flow motion indicators only. Does not detect panic, stampede,
        emergencies, or abnormal crowd behaviour. Does not compensate for camera motion, lighting
        changes, occlusions, or low texture. Results are motion indicators, not behavioural
        classifications or risk scores.
      </p>

      <p className="status-description">{getAbnormalFlowStatusDescription(data.status)}</p>

      {data.status === "failed" && (
        <div className="flow-error">
          <strong>Error:</strong> {data.error_message || "Unknown error"}
          <br />
          <small>Failure code: {data.failure_code}</small>
          <br />
          <small>{getAbnormalFlowFailureDescription(data.failure_code)}</small>
        </div>
      )}

      {data.status === "insufficient_frames" && (
        <div className="flow-warning">
          <strong>Insufficient Frames:</strong>{" "}
          {data.error_message ||
            "The video is too short to produce optical flow measurements at the requested sampling rate."}
        </div>
      )}

      {data.status === "completed" && (
        <div className="flow-results">
          <div className="flow-metrics-grid">
            <div className="flow-metric">
              <span className="metric-label">Frame Pairs Analyzed</span>
              <span className="metric-value">{data.pairs_analyzed}</span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Mean Flow Magnitude</span>
              <span className="metric-value">{formatAbnormalFlowMagnitude(data.mean_magnitude)} px/frame</span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Directional Entropy</span>
              <span className="metric-value">{formatAbnormalFlowEntropy(data.mean_directional_entropy)}</span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Dominant Direction</span>
              <span className="metric-value">
                {data.dominant_direction_deg !== null ? (
                  <>
                    <span className="direction-arrow">{getDirectionArrow(data.dominant_direction_deg)}</span>{" "}
                    {formatAbnormalFlowDirection(data.dominant_direction_deg)}
                    <span className="direction-deg">({data.dominant_direction_deg.toFixed(1)}°)</span>
                  </>
                ) : (
                  <span className="undetermined">Undetermined (stationary or isotropic motion)</span>
                )}
              </span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Temporal Magnitude Variation</span>
              <span className="metric-value">
                {(data.temporal_magnitude_variation ?? 0).toFixed(3)}
              </span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Temporal Entropy Variation</span>
              <span className="metric-value">
                {(data.temporal_entropy_variation ?? 0).toFixed(3)}
              </span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Effective Pair Rate</span>
              <span className="metric-value">
                {formatPairsPerSecond(data.effective_pairs_per_second)}
              </span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Analysis Resolution</span>
              <span className="metric-value">
                {data.analysis_width}×{data.analysis_height}
              </span>
            </div>
            <div className="flow-metric">
              <span className="metric-label">Processing Duration</span>
              <span className="metric-value">
                {(data.processing_duration_seconds ?? 0).toFixed(2)} sec
              </span>
            </div>
          </div>

          {data.magnitude_grid && (
            <div className="flow-magnitude-grid">
              <h5>Flow Magnitude Grid (4×4)</h5>
              <div className="magnitude-grid">
                {(() => {
                  const maxMagnitude = Math.max(...data.magnitude_grid!.flat(), 0.001);
                  return data.magnitude_grid!.map((row, rowIndex) =>
                    row.map((value, colIndex) => (
                      <div
                        key={`${rowIndex}-${colIndex}`}
                        className="magnitude-cell"
                        style={{
                          backgroundColor: `rgba(76, 152, 112, ${Math.min(
                            1,
                            value / (maxMagnitude * 1.5)
                          )})`,
                        } as React.CSSProperties}
                      >
                        <span className="magnitude-value">
                          {value.toFixed(3)}
                        </span>
                      </div>
                    ))
                  );
                })()}
              </div>
            </div>
          )}

          {data.per_pair_results && data.per_pair_results.length > 0 && (
            <details className="per-pair-details">
              <summary>Per-Pair Details ({data.per_pair_results.length} pairs)</summary>
              <div className="per-pair-table">
                <table>
                  <thead>
                    <tr>
                      <th>Timestamp (s)</th>
                      <th>Mean Magnitude</th>
                      <th>Dominant Direction</th>
                      <th>Entropy</th>
                      <th>Valid Pixels</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.per_pair_results.map((pair, index) => (
                      <tr key={index}>
                        <td>{pair.timestamp_seconds.toFixed(3)}</td>
                        <td>{pair.mean_magnitude.toFixed(3)}</td>
                        <td>
                          {pair.dominant_direction_deg !== null ? (
                            <>
                              <span className="direction-arrow">{getDirectionArrow(pair.dominant_direction_deg)}</span>{" "}
                              {formatAbnormalFlowDirection(pair.dominant_direction_deg)}
                            </>
                          ) : (
                            <span className="undetermined">Undetermined</span>
                          )}
                        </td>
                        <td>{pair.directional_entropy.toFixed(3)}</td>
                        <td>
                          {pair.valid_pixels} / {pair.total_pixels}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
        </div>
      )}
    </section>
  );
}