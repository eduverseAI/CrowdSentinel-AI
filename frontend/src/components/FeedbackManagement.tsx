import { useEffect, useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
import "./FeedbackManagement.css";

type ReportStatus = "submitted" | "under_review" | "in_progress" | "resolved" | "rejected";
type ReportStatusFilter = ReportStatus | "all";
type ReportCategory =
  | "general_feedback"
  | "safety_concern"
  | "blocked_pathway"
  | "overcrowding"
  | "infrastructure"
  | "environmental"
  | "other";

interface FeedbackReport {
  id: string;
  venue_id: string;
  category: ReportCategory;
  location_area: string | null;
  description: string;
  image_url: string | null;
  contact_info: string | null;
  status: ReportStatus;
  created_at: string;
  updated_at: string | null;
  submission_count: number;
  internal_notes: string | null;
  resolution_info: string | null;
}

interface FeedbackManagementState {
  reports: FeedbackReport[];
  statusFilter: ReportStatusFilter;
  categoryFilter: ReportCategory | "all";
  searchQuery: string;
  selectedReportId: string | null;
  error: string | null;
}

const INITIAL_STATE: FeedbackManagementState = {
  reports: [],
  statusFilter: "submitted",
  categoryFilter: "all",
  searchQuery: "",
  selectedReportId: null,
  error: null,
};

export default function FeedbackManagement({
  venueId,
}: { venueId: string }) {
  const [state, setState] = useState<FeedbackManagementState>(INITIAL_STATE);

  useEffect(() => {
    void loadReports();
  }, [venueId]);

  const loadReports = async () => {
    try {
      const result = await videoAnalysisApi.publicFeedback.list();
      const reports: FeedbackReport[] = (result || []).map((report) => ({
        id: report.id,
        venue_id: report.venue_id,
        category: report.category as ReportCategory,
        location_area: report.location_area,
        description: report.description,
        image_url: report.image_url,
        contact_info: report.contact_info,
        status: report.status as ReportStatus,
        created_at: report.created_at,
        updated_at: report.updated_at,
        submission_count: report.submission_count,
        internal_notes: report.internal_notes,
        resolution_info: report.resolution_info,
      }));
      setState({
        ...INITIAL_STATE,
        reports,
        statusFilter: "submitted",
        categoryFilter: "all",
      });
    } catch (err: any) {
      setState({
        ...INITIAL_STATE,
        error: err instanceof Error ? err.message : "Failed to load reports.",
      });
    }
  };

  const handleStatusFilter = (status: ReportStatus) => {
    setState((prev) => ({ ...prev, statusFilter: status }));
  };

  const handleCategoryFilter = (category: ReportCategory) => {
    setState((prev) => ({ ...prev, categoryFilter: category }));
  };

  const handleSearch = (query: string) => {
    setState((prev) => ({ ...prev, searchQuery: query }));
  };

  const openReport = (reportId: string) => {
    setState((prev) => ({ ...prev, selectedReportId: reportId }));
  };

  const closeReport = () => {
    setState((prev) => ({ ...prev, selectedReportId: null }));
  };

  if (state.reports.length === 0 && !state.selectedReportId) {
    return null;
  }

  const filteredReports = state.reports.filter(
    (report) =>
      (state.statusFilter === "all" || report.status === state.statusFilter) &&
      (state.categoryFilter === "all" || report.category === state.categoryFilter) &&
      (state.searchQuery === "" ||
        report.description.toLowerCase().includes(state.searchQuery.toLowerCase()) ||
        report.id.toLowerCase().includes(state.searchQuery.toLowerCase()))
  );

  return (
    <section
      className="feedback-management-section"
      aria-labelledby="feedback-management-title"
    >
      <div className="container">
        <header id="feedback-management-title">
          <h2>Feedback Management</h2>
          <p>Manage submitted reports for {venueId || "your venue"}.</p>
        </header>

        <div className="filters-bar">
          <select
            onChange={(e) => handleStatusFilter(e.target.value as ReportStatus)}
            value={state.statusFilter}
          >
            <option value="all">All statuses</option>
            <option value="submitted">Submitted</option>
            <option value="under_review">Under Review</option>
            <option value="in_progress">In Progress</option>
            <option value="resolved">Resolved</option>
            <option value="rejected">Rejected</option>
          </select>

          <select
            onChange={(e) => handleCategoryFilter(e.target.value as ReportCategory)}
            value={state.categoryFilter}
          >
            <option value="all">All categories</option>
            <option value="general_feedback">General Feedback</option>
            <option value="safety_concern">Safety Concern</option>
            <option value="blocked_pathway">Blocked Pathway</option>
            <option value="overcrowding">Overcrowding</option>
            <option value="infrastructure">Infrastructure</option>
            <option value="environmental">Environmental</option>
            <option value="other">Other</option>
          </select>

          <input
            type="text"
            placeholder="Search descriptions…"
            value={state.searchQuery}
            onChange={(e) => handleSearch(e.target.value)}
          />
        </div>

        {state.selectedReportId && (
          <div className="selected-report">
            <strong>Report:</strong> {state.selectedReportId}
            <button onClick={closeReport}>Close</button>
          </div>
        )}

        <div className="reports-list">
          {filteredReports.length === 0 && (
            <p>No reports match the current filters.</p>
          )}

          {filteredReports.length > 0 && (
            <ul>
              {filteredReports.map((report) => (
                <li key={report.id} className="report-item">
                  <span className="report-status">{report.status}</span>
                  <span className="report-desc">
                    {report.description.substring(0, 60)}{report.description.length > 60 ? "…" : ""}
                  </span>
                  <span className="report-id">ID: {report.id}</span>
                  <button
                    className="report-action"
                    onClick={() => openReport(report.id)}
                  >
                    View
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}