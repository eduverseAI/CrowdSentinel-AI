import "./PublicSafetyGuide.css";

const TOPICS = [
  "Understanding crowd movement and density",
  "Safe movement through crowded pathways",
  "What to do when movement becomes difficult",
  "Keeping children and family members close",
  "Exits, pathways and weather precautions",
  "Emergency contacts and official instructions",
];

export default function PublicSafetyGuide() {
  return (
    <section className="safety-guide-page" id="safety-guide" aria-labelledby="safety-guide-title">
      <div className="safety-guide-breadcrumb">
        <a className="cs-btn-glass safety-guide-back" href="/">
          ← Back to home
        </a>
      </div>

      <div className="section-heading">
        <div>
          <span className="section-kicker">FOR EVENT ATTENDEES</span>
          <h1 id="safety-guide-title">A public safety guide you can keep.</h1>
        </div>
        <p>
          Twelve plain-language sections on crowd safety, emergency
          preparedness and weather precautions — free to view, download, print
          and share.
        </p>
      </div>

      <div className="safety-guide-panel glass-surface">
        <div className="safety-guide-lead">
          <span className="safety-guide-badge">PDF · A4 · PRINTABLE</span>
          <h2>Public Safety Guide</h2>
          <p>
            Written for anyone attending a concert, festival, stadium event or
            public gathering. Read it before you go, and keep it on your phone
            for the day itself.
          </p>
          <div className="safety-guide-actions">
            <a
              className="cs-btn-primary safety-guide-download"
              href="/public-safety-guide.pdf"
              download
            >
              Download the guide <span aria-hidden="true">↓</span>
            </a>
            <a
              className="cs-btn-glass"
              href="/public-safety-guide.pdf"
              target="_blank"
              rel="noopener noreferrer"
            >
              Open PDF in new tab <span aria-hidden="true">↗</span>
            </a>
          </div>
          <p className="safety-guide-note">
            General information only. In an emergency, contact local emergency
            services directly.
          </p>
        </div>

        <ol className="safety-guide-topics">
          {TOPICS.map((topic, index) => (
            <li key={topic}>
              <span className="safety-guide-index">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span>{topic}</span>
            </li>
          ))}
          <li className="safety-guide-more">
            <span className="safety-guide-index" aria-hidden="true">+</span>
            <span>Full checklist and disclaimers included</span>
          </li>
        </ol>
      </div>

      <div className="safety-guide-viewer glass-surface">
        <div className="safety-guide-viewer-header">
          <div>
            <span className="section-kicker">DOCUMENT PREVIEW</span>
            <h3>Public Safety Guide (PDF)</h3>
          </div>
          <a
            className="cs-btn-glass"
            href="/public-safety-guide.pdf"
            download
          >
            Download PDF ↓
          </a>
        </div>
        <iframe
          className="safety-guide-iframe"
          src="/public-safety-guide.pdf"
          title="CrowdSentinel Public Safety Guide PDF"
        />
      </div>
    </section>
  );
}
