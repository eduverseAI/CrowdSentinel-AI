interface BrandMarkProps {
  compact?: boolean;
  href?: string;
}

export default function BrandMark({
  compact = false,
  href = "#",
}: BrandMarkProps) {
  return (
    <a className="brand" href={href} aria-label="CrowdSentinel AI home">
      <span className="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 40 40" fill="none">
          <path
            d="M20 3.5 34 9v9.2c0 8.6-5.8 15-14 18.3C11.8 33.2 6 26.8 6 18.2V9l14-5.5Z"
            stroke="currentColor"
            strokeWidth="2"
          />
          <path
            d="M12 21h4l2.2-5 4 9 2.2-4H28"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
      {!compact && (
        <span className="brand-name">
          Crowd<span>Sentinel</span>
          <small>AI</small>
        </span>
      )}
    </a>
  );
}
