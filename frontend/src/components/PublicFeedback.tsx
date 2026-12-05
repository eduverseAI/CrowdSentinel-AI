import React from "react";
import { useState } from "react";
import { videoAnalysisApi } from "../lib/videoAnalysis";
import "./PublicFeedback.css";

type ReportCategory =
  | "general_feedback"
  | "safety_concern"
  | "blocked_pathway"
  | "overcrowding"
  | "infrastructure"
  | "environmental"
  | "other";

type PublicFeedbackState =
  | "idle"
  | "submitting"
  | "submitted"
  | "error";

interface PublicFeedbackFormValues {
  venue: string;
  category: ReportCategory;
  locationArea: string;
  description: string;
  imageFile: File | null;
  contactInfo: string;
}

interface PublicFeedbackResult {
  id: string;
  status: string;
  createdAt: string;
  submissionCount: number;
}

export default function PublicFeedback() {
  const [state, setState] = useState<PublicFeedbackState>("idle");
  const [form, setForm] = useState<PublicFeedbackFormValues>({
    venue: "demo-riverfront-stadium",
    category: "general_feedback" as ReportCategory,
    locationArea: "",
    description: "",
    imageFile: null,
    contactInfo: "",
  });
  const [result, setResult] = useState<PublicFeedbackResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const categories: ReportCategory[] = [
    "general_feedback",
    "safety_concern",
    "blocked_pathway",
    "overcrowding",
    "infrastructure",
    "environmental",
    "other",
  ];

  const handleChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => {
    const { name, value, type, files } = e.target as any;
    setForm((prev) => ({
      ...prev,
      [name]:
        type === "file"
          ? files?.[0] || null
          : value === "true"
          ? true
          : value === "false"
          ? false
          : value,
    }));
  };

  const handleSubmit = async (
    e: React.FormEvent
  ) => {
    e.preventDefault();
    setState("submitting");
    setError(null);

    try {
      const payload = {
        venue_id: form.venue,
        category: form.category,
        location_area: form.locationArea || undefined,
        description: form.description,
        image_basename: form.imageFile?.name || undefined,
        contact_info: form.contactInfo || undefined,
      };

      const response = await videoAnalysisApi.publicFeedback.submit(payload);

      setResult({
        id: response.id,
        status: response.status,
        createdAt: response.created_at,
        submissionCount: response.submission_count,
      });
      setState("submitted");
    } catch (err: any) {
      setError(
        err instanceof Error ? err.message : "Failed to submit feedback. Please try again."
      );
      setState("error");
    }
  };

  return (
    <section
      className="public-feedback-section"
      aria-labelledby="public-feedback-title"
    >
      <div className="container">
        <header id="public-feedback-title">
          <h2>Report an Issue</h2>
          <p>Help us keep the venue safe and accessible.</p>
        </header>

        {(state === "idle" || state === "submitting") && (
          <form onSubmit={handleSubmit} className="public-feedback-form">
            <div className="form-row">
              <div className="form-group">
                <label htmlFor="venue">Venue</label>
                <select
                  id="venue"
                  name="venue"
                  value={form.venue}
                  onChange={handleChange}
                  required
                  disabled={state !== "idle"}
                >
                  <option value="demo-riverfront-stadium">Riverfront Stadium (Demo)</option>
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="category">Category</label>
                <select
                  id="category"
                  name="category"
                  value={form.category}
                  onChange={(e) => setForm((prev) => ({ ...prev, category: e.target.value as ReportCategory }))}
                  required
                >
                  {categories.map((cat) => (
                    <React.Fragment key={cat}>
                      <option value={cat}>
                        {cat.replace(/_/g, " ")}
                      </option>
                    </React.Fragment>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-row">
              <div className="form-group">
                <label htmlFor="location_area">Location / Area Within Venue</label>
                <input
                  type="text"
                  id="location_area"
                  name="location_area"
                  value={form.locationArea}
                  onChange={handleChange}
                  placeholder={form.locationArea ? "Leave blank if not applicable" : "e.g., Main entrance, North stand, Gate A"}
                />
              </div>
              <div className="form-group">
                <label htmlFor="description">Description</label>
                <textarea
                  id="description"
                  name="description"
                  rows={4}
                  value={form.description}
                  onChange={handleChange}
                  required
                  placeholder="Describe the issue or concern..."
                ></textarea>
              </div>
            </div>

            <div className="form-row">
              <div className="form-group">
                <label htmlFor="image">Photograph (Optional)</label>
                <input
                  type="file"
                  id="image"
                  name="image"
                  accept="image/*"
                  onChange={handleChange}
                  disabled={state !== "idle"}
                />
                <p className="form-hint">JPG, PNG. Max 5MB. Images may be displayed publicly.</p>
              </div>
              <div className="form-group">
                <label htmlFor="contact_info">Contact Information (Optional)</label>
                <input
                  type="text"
                  id="contact_info"
                  name="contact_info"
                  value={form.contactInfo}
                  onChange={handleChange}
                  placeholder="Name and email if you want a response. Never published."
                />
              </div>
            </div>

            <button
              type="submit"
              className="solid-button"
              disabled={state !== "idle"}
            >
              {state === "submitting" ? "Submitting…" : "Submit Report"}
            </button>
          </form>
        )}

        {state === "submitted" && (
          <div className="public-feedback-success">
            <h3>Thank you!</h3>
            <p>Your report has been submitted successfully.</p>
            <p>Reference ID: <strong>{result?.id}</strong></p>
            <p>
              We review all submissions and may follow up if contact information
              was provided.
            </p>
            <button
              className="solid-button"
              onClick={() => setState("idle")}
              aria-label="Submit another report"
            >
              Submit another report
            </button>
          </div>
        )}

        {state === "error" && (
          <div className="public-feedback-error">
            <h3>Submission failed</h3>
            <p>{error}</p>
            <button
              className="secondary-button"
              onClick={() => setState("idle")}
            >
              Try again
            </button>
          </div>
        )}
      </div>
    </section>
  );
}