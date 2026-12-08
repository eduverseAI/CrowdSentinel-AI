"""Environmental concern assessment indicators.

This module implements understandable environmental indicators based on
weather observations and manually reported conditions.

Core principle: AI analyses. People verify. Authorities decide.

Indicators are descriptive, not predictive. They do not assign
numerical risk scores or label ordinary weather as emergencies.
"""

from dataclasses import dataclass
from typing import Optional

from app.environmental.weather import WeatherObservation


@dataclass
class EnvironmentalIndicator:
    """A single environmental concern indicator."""
    concern_type: str          # e.g., "rain", "heat", "wind", "severe_weather"
    title: str                 # Human-readable title
    description: str           # What this means in practice
    precaution: str            # Suggested precautionary action
    severity: str              # "info", "advisory", "caution"
    source: str                # "weather_observation" or "manual_report"
    details: dict              # Raw data supporting this indicator


@dataclass
class EnvironmentalAssessment:
    """Complete environmental assessment for a venue."""
    venue_id: str
    venue_name: str
    indicators: list[EnvironmentalIndicator]
    verified_observations: list[dict]  # Committee-verified manual reports
    assessment_time: str
    data_source: str
    weather_freshness: str


# Temperature thresholds (°C)
HEAT_ADVISORY_THRESHOLD = 32.0      # Advisory: ensure water/rest
HEAT_CAUTION_THRESHOLD = 38.0       # Caution: heat stress risk
HEAT_EXTREME_THRESHOLD = 42.0       # Extreme: dangerous conditions

# Wind thresholds (km/h)
WIND_ADVISORY_THRESHOLD = 40.0      # Advisory: check structures
WIND_CAUTION_THRESHOLD = 60.0       # Caution: structural risk
WIND_EXTREME_THRESHOLD = 90.0       # Extreme: dangerous

# Precipitation thresholds (mm/hr)
RAIN_LIGHT = 2.5
RAIN_MODERATE = 10.0
RAIN_HEAVY = 50.0


def assess_temperature(observation: WeatherObservation) -> list[EnvironmentalIndicator]:
    """Assess heat-related concerns from temperature observation."""
    indicators = []
    temp = observation.temperature_celsius
    apparent = observation.apparent_temperature_celsius or temp

    if apparent >= HEAT_EXTREME_THRESHOLD:
        indicators.append(EnvironmentalIndicator(
            concern_type="heat",
            title="Extreme heat",
            description=f"Apparent temperature is {apparent:.1f}°C — dangerous heat conditions.",
            precaution="Ensure ample drinking water, shaded rest areas, and medical readiness. "
                       "Consider modifying or postponing outdoor activities.",
            severity="caution",
            source="weather_observation",
            details={
                "temperature_celsius": temp,
                "apparent_temperature_celsius": apparent,
                "threshold": HEAT_EXTREME_THRESHOLD,
            },
        ))
    elif apparent >= HEAT_CAUTION_THRESHOLD:
        indicators.append(EnvironmentalIndicator(
            concern_type="heat",
            title="High heat — caution advised",
            description=f"Apparent temperature is {apparent:.1f}°C — elevated heat stress risk.",
            precaution="Provide additional water stations, shaded areas, and monitor vulnerable people. "
                       "Brief volunteers on heat illness signs.",
            severity="caution",
            source="weather_observation",
            details={
                "temperature_celsius": temp,
                "apparent_temperature_celsius": apparent,
                "threshold": HEAT_CAUTION_THRESHOLD,
            },
        ))
    elif apparent >= HEAT_ADVISORY_THRESHOLD:
        indicators.append(EnvironmentalIndicator(
            concern_type="heat",
            title="Warm conditions — advisory",
            description=f"Apparent temperature is {apparent:.1f}°C — warm conditions present.",
            precaution="Ensure drinking water is available and remind attendees to stay hydrated.",
            severity="advisory",
            source="weather_observation",
            details={
                "temperature_celsius": temp,
                "apparent_temperature_celsius": apparent,
                "threshold": HEAT_ADVISORY_THRESHOLD,
            },
        ))

    return indicators


def assess_precipitation(observation: WeatherObservation) -> list[EnvironmentalIndicator]:
    """Assess rain/precipitation concerns."""
    indicators = []
    precip = observation.precipitation_mm
    prob = observation.precipitation_probability

    if precip >= RAIN_HEAVY:
        indicators.append(EnvironmentalIndicator(
            concern_type="heavy_rain",
            title="Heavy rainfall",
            description=f"Current rainfall is {precip:.1f} mm/hr — heavy precipitation.",
            precaution="Inspect walking surfaces for slipperiness and waterlogging. "
                       "Check drainage in low-lying areas. Ensure covered walkways are accessible.",
            severity="caution",
            source="weather_observation",
            details={
                "precipitation_mm": precip,
                "probability": prob,
                "threshold": RAIN_HEAVY,
            },
        ))
    elif precip >= RAIN_MODERATE:
        indicators.append(EnvironmentalIndicator(
            concern_type="rain",
            title="Moderate rainfall",
            description=f"Current rainfall is {precip:.1f} mm/hr — moderate precipitation.",
            precaution="Monitor pathways for wet/slippery conditions. Check drainage. "
                       "Advise attendees on covered routes.",
            severity="advisory",
            source="weather_observation",
            details={
                "precipitation_mm": precip,
                "probability": prob,
                "threshold": RAIN_MODERATE,
            },
        ))
    elif precip >= RAIN_LIGHT or (prob and prob >= 60):
        indicators.append(EnvironmentalIndicator(
            concern_type="rain",
            title="Light rain or high rain probability",
            description=f"Light rainfall ({precip:.1f} mm/hr) or {prob}% chance of rain.",
            precaution="Surfaces may become slippery. Have wet-weather plans ready. "
                       "Monitor for sudden increases in precipitation.",
            severity="advisory",
            source="weather_observation",
            details={
                "precipitation_mm": precip,
                "probability": prob,
            },
        ))

    return indicators


def assess_wind(observation: WeatherObservation) -> list[EnvironmentalIndicator]:
    """Assess wind-related concerns."""
    indicators = []
    wind_speed = observation.wind_speed_kmh
    gusts = observation.wind_gusts_kmh or wind_speed

    if gusts >= WIND_EXTREME_THRESHOLD:
        indicators.append(EnvironmentalIndicator(
            concern_type="wind",
            title="Extreme wind gusts",
            description=f"Wind gusts up to {gusts:.0f} km/h — dangerous for temporary structures.",
            precaution="Ask authorised staff to inspect and secure all temporary structures, "
                       "barriers, signage, and loose objects. Consider restricting access to exposed areas.",
            severity="caution",
            source="weather_observation",
            details={
                "wind_speed_kmh": wind_speed,
                "gusts_kmh": gusts,
                "threshold": WIND_EXTREME_THRESHOLD,
            },
        ))
    elif gusts >= WIND_CAUTION_THRESHOLD:
        indicators.append(EnvironmentalIndicator(
            concern_type="wind",
            title="Strong wind — caution advised",
            description=f"Wind gusts up to {gusts:.0f} km/h — risk to temporary structures.",
            precaution="Check temporary structures, barriers, and loose objects. "
                       "Brief volunteers to report any instability.",
            severity="caution",
            source="weather_observation",
            details={
                "wind_speed_kmh": wind_speed,
                "gusts_kmh": gusts,
                "threshold": WIND_CAUTION_THRESHOLD,
            },
        ))
    elif gusts >= WIND_ADVISORY_THRESHOLD:
        indicators.append(EnvironmentalIndicator(
            concern_type="wind",
            title="Breezy conditions — advisory",
            description=f"Wind gusts up to {gusts:.0f} km/h — monitor temporary structures.",
            precaution="Periodically check temporary structures and loose items. "
                       "Ensure signage and barriers are secure.",
            severity="advisory",
            source="weather_observation",
            details={
                "wind_speed_kmh": wind_speed,
                "gusts_kmh": gusts,
                "threshold": WIND_ADVISORY_THRESHOLD,
            },
        ))

    return indicators


def assess_severe_weather(observation: WeatherObservation) -> list[EnvironmentalIndicator]:
    """Assess severe weather codes (thunderstorm, etc.)."""
    indicators = []
    code = observation.weather_code

    # WeatherAPI.com thunder/storm condition codes (and fallback description match)
    thunder_codes = {
        1087: "Thundery outbreaks possible",
        1273: "Patchy light rain with thunder",
        1276: "Moderate or heavy rain with thunder",
        1279: "Patchy light snow with thunder",
        1282: "Moderate or heavy snow with thunder",
    }
    desc_lower = (observation.weather_description or "").lower()
    if code in thunder_codes or "thunder" in desc_lower:
        title = thunder_codes.get(code, observation.weather_description or "Severe weather")
        indicators.append(EnvironmentalIndicator(
            concern_type="severe_weather",
            title=title,
            description=f"Weather condition ({code}): {observation.weather_description}. "
                        "Lightning and severe conditions present.",
            precaution="Follow official weather warnings. Move attendees from exposed areas. "
                       "Ensure event authorities are aware. Do not shelter under isolated trees or metal structures.",
            severity="caution",
            source="weather_observation",
            details={
                "weather_code": code,
                "description": observation.weather_description,
            },
        ))

    return indicators


def assess_from_manual_reports(reports: list[dict]) -> list[EnvironmentalIndicator]:
    """Assess environmental concerns from committee-verified manual reports.

    Reports should have been verified by committee (status = 'verified').
    """
    indicators = []

    for report in reports:
        category = report.get("category", "").lower()
        description = report.get("description", "")
        location = report.get("location_area", "unspecified location")

        if category in ("waterlogging", "poor_drainage", "slippery_pathway"):
            indicators.append(EnvironmentalIndicator(
                concern_type=category,
                title=category.replace("_", " ").title(),
                description=f"Verified report at {location}: {description}",
                precaution="Inspect the reported area. Ensure drainage is cleared. "
                           "Place warning signs if surfaces are slippery. "
                           "Consider rerouting foot traffic if needed.",
                severity="advisory",
                source="manual_report",
                details={
                    "report_id": report.get("id"),
                    "location": location,
                    "description": description,
                },
            ))
        elif category in ("excessive_heat",):
            indicators.append(EnvironmentalIndicator(
                concern_type="heat",
                title="Reported excessive heat",
                description=f"Verified report at {location}: {description}",
                precaution="Provide additional water and shade. Monitor vulnerable attendees. "
                           "Brief volunteers on heat illness signs.",
                severity="advisory",
                source="manual_report",
                details={
                    "report_id": report.get("id"),
                    "location": location,
                    "description": description,
                },
            ))
        elif category in ("strong_wind", "fallen_object", "unstable_structure"):
            indicators.append(EnvironmentalIndicator(
                concern_type=category,
                title=category.replace("_", " ").title(),
                description=f"Verified report at {location}: {description}",
                precaution="Ask authorised staff to inspect immediately. "
                           "Secure or remove hazardous objects. "
                           "Restrict access to affected areas if needed.",
                severity="caution",
                source="manual_report",
                details={
                    "report_id": report.get("id"),
                    "location": location,
                    "description": description,
                },
            ))
        elif category == "other":
            # Generic environmental hazard
            indicators.append(EnvironmentalIndicator(
                concern_type="environmental_hazard",
                title="Environmental hazard reported",
                description=f"Verified report at {location}: {description}",
                precaution="Review the report details and take appropriate precautions. "
                           "Consult with event authorities if needed.",
                severity="advisory",
                source="manual_report",
                details={
                    "report_id": report.get("id"),
                    "location": location,
                    "description": description,
                },
            ))

    return indicators


def build_environmental_assessment(
    venue_id: str,
    venue_name: str,
    observation: Optional[WeatherObservation],
    verified_reports: list[dict],
    weather_freshness: str,
) -> EnvironmentalAssessment:
    """Build a complete environmental assessment for a venue."""
    indicators = []

    if observation:
        indicators.extend(assess_temperature(observation))
        indicators.extend(assess_precipitation(observation))
        indicators.extend(assess_wind(observation))
        indicators.extend(assess_severe_weather(observation))

    if verified_reports:
        indicators.extend(assess_from_manual_reports(verified_reports))

    from datetime import datetime, timezone
    return EnvironmentalAssessment(
        venue_id=venue_id,
        venue_name=venue_name,
        indicators=indicators,
        verified_observations=verified_reports,
        assessment_time=datetime.now(timezone.utc).isoformat(),
        data_source="WeatherAPI.com (weather) + Committee-verified reports (manual)",
        weather_freshness=weather_freshness,
    )