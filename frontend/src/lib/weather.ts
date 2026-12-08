import type {
  EnvironmentalAssessmentResponse,
  EnvironmentalWeatherResponse,
} from "../types/videoAnalysis";

export function isWeatherStale(weather: EnvironmentalWeatherResponse): boolean {
  return Boolean(weather.is_stale || weather.data_freshness === "stale");
}

export function formatWeatherFreshnessDetail(
  weather: EnvironmentalWeatherResponse,
): string {
  if (isWeatherStale(weather)) {
    const updated = weather.fetched_at || weather.last_update;
    return updated
      ? `Cached (stale) · Last updated ${new Date(updated).toLocaleString()}`
      : "Cached (stale) · Provider temporarily unavailable";
  }
  if (weather.data_freshness === "unavailable") {
    return "Unavailable";
  }
  if (weather.provider_status === "cached") {
    const updated = weather.fetched_at || weather.last_update;
    return updated
      ? `Cached · Updated ${new Date(updated).toLocaleString()}`
      : "Cached";
  }
  return "Current conditions";
}

export function formatWeatherLastUpdated(
  weather: EnvironmentalWeatherResponse,
): string {
  const ts =
    weather.fetched_at ||
    weather.last_update ||
    weather.observed_at ||
    weather.current_conditions?.observation_time;
  return ts ? new Date(ts).toLocaleString() : "Unavailable";
}

export function toEnvironmentalAssessment(
  weather: EnvironmentalWeatherResponse,
): EnvironmentalAssessmentResponse {
  return {
    venue_id: weather.venue_id,
    venue_name: weather.venue_name,
    assessment_time: weather.fetched_at || weather.last_update || new Date().toISOString(),
    data_source: `${weather.data_source || "WeatherAPI.com"} + Committee-verified reports`,
    weather_freshness: weather.data_freshness,
    indicators: weather.indicators ?? [],
    verified_observations: weather.verified_observations ?? [],
  };
}

export function getUnavailableWeatherHelp(
  weather: EnvironmentalWeatherResponse,
): string {
  if (weather.error) {
    return weather.error;
  }
  return "Weather data is currently unavailable for this venue.";
}
