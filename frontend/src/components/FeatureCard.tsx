import type { Feature } from "../data/features";

interface FeatureCardProps {
  feature: Feature;
}

const icons = {
  signal: (
    <>
      <path d="M4 19V5" />
      <path d="M4 19h17" />
      <path d="m7 15 4-4 3 2 6-7" />
      <path d="M16 6h4v4" />
    </>
  ),
  flow: (
    <>
      <circle cx="7" cy="7" r="2" />
      <circle cx="17" cy="17" r="2" />
      <path d="M9 7h3a5 5 0 0 1 5 5v3" />
      <path d="m13 12 4 4 4-4" />
      <path d="M7 9v8" />
    </>
  ),
  map: (
    <>
      <path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3V6Z" />
      <path d="M9 3v15" />
      <path d="M15 6v15" />
      <circle cx="14" cy="10" r="2" />
    </>
  ),
};

export default function FeatureCard({ feature }: FeatureCardProps) {
  return (
    <article className="feature-card">
      <div className="feature-card-top">
        <span className="feature-icon" aria-hidden="true">
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            {icons[feature.icon]}
          </svg>
        </span>
        <span className="feature-number">{feature.number}</span>
      </div>
      <h3>{feature.title}</h3>
      <p>{feature.description}</p>
      <span className="feature-rule" aria-hidden="true" />
    </article>
  );
}
