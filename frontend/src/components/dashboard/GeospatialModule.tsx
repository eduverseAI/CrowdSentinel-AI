import { useEffect, useState } from "react";
import { divIcon, latLngBounds, type LatLngTuple } from "leaflet";
import {
  MapContainer,
  Marker,
  Polyline,
  TileLayer,
  Tooltip,
} from "react-leaflet";
import { demoVenueMapDataSource } from "../../lib/venueMapData";
import type { VenueMapRecord, VenuePathway } from "../../types/geospatial";
import { Card, SectionHeader } from "./DashboardPrimitives";
import "leaflet/dist/leaflet.css";
import "./geospatial.css";

const osmTileUrl = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const westBengalBounds = latLngBounds(
  [21.5, 85.5],
  [27.3, 89.9],
);
const metersPerSchematicUnit = 0.18;

function venuePosition(venue: VenueMapRecord): LatLngTuple {
  return [venue.coordinate.latitude, venue.coordinate.longitude];
}

function localPosition(
  [x, y]: [number, number],
  venue: VenueMapRecord,
): LatLngTuple {
  const latitude = venue.coordinate.latitude;
  const longitudeScale = 111_320 * Math.cos((latitude * Math.PI) / 180);
  return [
    latitude - ((y - 160) * metersPerSchematicUnit) / 111_320,
    venue.coordinate.longitude +
      ((x - 250) * metersPerSchematicUnit) / longitudeScale,
  ];
}

function pathwayPositions(
  pathway: VenuePathway,
  venue: VenueMapRecord,
): LatLngTuple[] {
  return pathway.points.map((point) => localPosition(point, venue));
}

function alternativePathway(
  pathway: VenuePathway,
  venue: VenueMapRecord,
): LatLngTuple[] {
  const start = pathway.points[0];
  const end = pathway.points[pathway.points.length - 1];
  const deltaX = end[0] - start[0];
  const deltaY = end[1] - start[1];
  const length = Math.hypot(deltaX, deltaY) || 1;
  const offsetX = (-deltaY / length) * 40;
  const offsetY = (deltaX / length) * 40;

  const points: [number, number][] = [
    start,
    [start[0] + deltaX / 3 + offsetX, start[1] + deltaY / 3 + offsetY],
    [start[0] + (2 * deltaX) / 3 + offsetX, start[1] + (2 * deltaY) / 3 + offsetY],
    end,
  ];
  return points.map((point) => localPosition(point, venue));
}

function mapIcon(
  kind: "venue" | "entry" | "exit" | "volunteer" | "blocked" | "arrow",
  angle = 0,
  selected = false,
) {
  const label = {
    venue: "V",
    entry: "IN",
    exit: "OUT",
    volunteer: "V",
    blocked: "×",
    arrow: "→",
  }[kind];
  const iconClassName = `geo-map-glyph geo-map-glyph-${kind}${selected ? " geo-map-glyph-selected" : ""}`;
  const style = kind === "arrow" ? ` style="transform:rotate(${angle}deg)"` : "";
  return divIcon({
    className: "geo-leaflet-icon",
    html: `<span class="${iconClassName}"${style} aria-hidden="true">${label}</span>`,
    iconSize: [36, 38],
    iconAnchor: [18, 35],
  });
}

function OverviewMap({
  venues,
  selectedVenueId,
  onSelect,
  onTileError,
}: {
  venues: VenueMapRecord[];
  selectedVenueId: string;
  onSelect: (venue: VenueMapRecord) => void;
  onTileError: () => void;
}) {
  return (
    <MapContainer
      className="geo-state-map"
      center={[23, 87.9]}
      zoom={7}
      minZoom={6}
      maxZoom={19}
      maxBounds={westBengalBounds}
      maxBoundsViscosity={0.8}
      scrollWheelZoom
    >
      <TileLayer
        url={osmTileUrl}
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
        eventHandlers={{ tileerror: onTileError }}
      />
      {venues.map((venue) => (
        <Marker
          key={venue.id}
          position={venuePosition(venue)}
          icon={mapIcon("venue", 0, venue.id === selectedVenueId)}
          title={`Sample map anchor: ${venue.name}`}
          alt={`Select sample venue ${venue.name}, ${venue.city}`}
          keyboard
          eventHandlers={{ click: () => onSelect(venue) }}
        >
          <Tooltip direction="top" offset={[0, -26]} permanent>
            {venue.city} · Sample
          </Tooltip>
        </Marker>
      ))}
    </MapContainer>
  );
}

function VenueMap({
  venue,
  selectedPathwayId,
  blockedPathwayId,
  onSelectPathway,
  onTileError,
}: {
  venue: VenueMapRecord;
  selectedPathwayId: string;
  blockedPathwayId: string | null;
  onSelectPathway: (pathway: VenuePathway) => void;
  onTileError: () => void;
}) {
  const blockedPathway = venue.pathways.find(
    (pathway) => pathway.id === blockedPathwayId,
  );
  const alternative = blockedPathway
    ? alternativePathway(blockedPathway, venue)
    : null;

  return (
    <MapContainer
      key={venue.id}
      className="geo-venue-canvas"
      center={venuePosition(venue)}
      zoom={17}
      minZoom={14}
      maxZoom={20}
      scrollWheelZoom
      zoomControl
    >
      <TileLayer
        url={osmTileUrl}
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
        eventHandlers={{ tileerror: onTileError }}
      />
      {venue.pathways.map((pathway) => {
        const isBlocked = pathway.id === blockedPathwayId;
        const isSelected = pathway.id === selectedPathwayId;
        return (
          <Polyline
            key={pathway.id}
            positions={pathwayPositions(pathway, venue)}
            pathOptions={{
              color: isBlocked
                ? "#c45d68"
                : pathway.kind === "Entry"
                  ? "#37865d"
                  : pathway.kind === "Exit"
                    ? "#3d739e"
                    : "#7657a4",
              weight: isSelected ? 8 : 5,
              opacity: isBlocked ? 0.82 : 0.9,
              dashArray: isBlocked
                ? "8 8"
                : pathway.kind === "Exit"
                  ? "10 5"
                  : pathway.kind === "Internal" || pathway.status === "Review"
                    ? "3 7"
                    : undefined,
            }}
            eventHandlers={{ click: () => onSelectPathway(pathway) }}
          >
            <Tooltip sticky>
              {pathway.name} · {isBlocked ? "Blocked · Demo" : `${pathway.status} · Demo`}
            </Tooltip>
          </Polyline>
        );
      })}
      {venue.pathways.map((pathway) => {
        const path = pathway.points;
        const previous = path[path.length - 2];
        const end = path[path.length - 1];
        const angle =
          (Math.atan2(end[1] - previous[1], end[0] - previous[0]) * 180) /
          Math.PI;
        const position = localPosition(
          [
            (previous[0] + end[0]) / 2,
            (previous[1] + end[1]) / 2,
          ],
          venue,
        );
        return (
          <Marker
            key={`${pathway.id}-direction`}
            position={position}
            icon={mapIcon("arrow", angle)}
            interactive={false}
            keyboard={false}
          />
        );
      })}
      {blockedPathway && (
        <>
          <Marker
            position={localPosition(
              blockedPathway.points[Math.floor(blockedPathway.points.length / 2)],
              venue,
            )}
            icon={mapIcon("blocked")}
            title={`${blockedPathway.name} blocked in simulation`}
            alt={`Blocked pathway marker on ${blockedPathway.name}`}
          />
          {alternative && (
            <Polyline
              positions={alternative}
              pathOptions={{
                color: "#cc8b2f",
                weight: 6,
                opacity: 0.95,
                dashArray: "3 9",
              }}
            >
              <Tooltip sticky>Alternative · Illustrative only</Tooltip>
            </Polyline>
          )}
        </>
      )}
      {venue.pathways
        .filter((pathway) => pathway.kind === "Entry" || pathway.kind === "Exit")
        .map((pathway) => {
          const point =
            pathway.kind === "Entry"
              ? pathway.points[0]
              : pathway.points[pathway.points.length - 1];
          const kind = pathway.kind.toLowerCase() as "entry" | "exit";
          return (
            <Marker
              key={`${pathway.id}-point`}
              position={localPosition(point, venue)}
              icon={mapIcon(kind)}
              title={`${pathway.kind} point · Demo`}
              alt={`${pathway.kind} point for ${pathway.name}, demo`}
            >
              <Tooltip direction="top" permanent>
                {pathway.kind} · {pathway.kind === "Entry" ? "IN" : "OUT"} · Demo
              </Tooltip>
            </Marker>
          );
        })}
      {venue.demoVolunteers.map((volunteer) => (
        <Marker
          key={volunteer.id}
          position={localPosition([volunteer.x, volunteer.y], venue)}
          icon={mapIcon("volunteer")}
          title={`${volunteer.label} · Demonstration position`}
          alt={`${volunteer.label}, demonstration position only`}
        >
          <Tooltip direction="top">{volunteer.label} · Demo</Tooltip>
        </Marker>
      ))}
    </MapContainer>
  );
}

export default function GeospatialModule() {
  const [venues, setVenues] = useState<VenueMapRecord[]>([]);
  const [loadError, setLoadError] = useState("");
  const [selectedVenueId, setSelectedVenueId] = useState(venues[0]?.id ?? "");
  const [selectedPathwayId, setSelectedPathwayId] = useState("");
  const [blockedPathwayId, setBlockedPathwayId] = useState<string | null>(null);
  const [tileError, setTileError] = useState(false);

  useEffect(() => {
    let active = true;
    demoVenueMapDataSource
      .listVenues()
      .then((records) => {
        if (!active) return;
        if (!records.length) {
          setLoadError("No venue map records are available.");
          return;
        }
        setVenues(records);
        setSelectedVenueId(records[0].id);
      })
      .catch((error: unknown) => {
        if (active) {
          setLoadError(
            error instanceof Error
              ? `Venue map data could not be loaded: ${error.message}`
              : "Venue map data could not be loaded.",
          );
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const selectedVenue = venues.find((venue) => venue.id === selectedVenueId);
  const selectedPathway = selectedVenue?.pathways.find(
    (pathway) => pathway.id === selectedPathwayId,
  );
  const blockedPathway = selectedVenue?.pathways.find(
    (pathway) => pathway.id === blockedPathwayId,
  );

  function selectVenue(venue: VenueMapRecord) {
    setSelectedVenueId(venue.id);
    setSelectedPathwayId("");
    setBlockedPathwayId(null);
  }

  function choosePathway(pathway: VenuePathway) {
    setSelectedPathwayId((current) =>
      current === pathway.id ? "" : pathway.id,
    );
  }

  function blockSelectedPathway() {
    if (!selectedPathway) return;
    setBlockedPathwayId(selectedPathway.id);
  }

  function resetSimulation() {
    setBlockedPathwayId(null);
    setSelectedPathwayId("");
  }

  if (!selectedVenue) {
    return (
      <Card className="geo-module" id="venue-map">
        <SectionHeader title="West Bengal venue map" detail="Sample venue map data." />
        <p className={loadError ? "geo-load-error" : "geo-loading"}>
          {loadError || "Loading sample venue map…"}
        </p>
      </Card>
    );
  }

  return (
    <Card className="geo-module" id="venue-map">
      <SectionHeader
        title="West Bengal venue map"
        detail="Explore sample venue locations and an illustrative pathway simulation."
        action={<span className="geo-demo-badge">SAMPLE MAP DATA</span>}
      />

      <div className="geo-map-layout">
        <div className="geo-map-column">
          <div
            className="geo-map-shell"
            role="group"
            aria-label="OpenStreetMap overview of West Bengal"
          >
            <OverviewMap
              venues={venues}
              selectedVenueId={selectedVenue.id}
              onSelect={selectVenue}
              onTileError={() => setTileError(true)}
            />
          </div>
          {tileError && (
            <p className="geo-tile-error" role="status">
              OpenStreetMap tiles could not be loaded. Check your connection;
              the sample venue and pathway details remain available.
            </p>
          )}
          <div className="geo-map-legend">
            <span><i className="geo-legend-venue" /> Sample map anchor</span>
            <span>Scroll or use map controls to zoom · drag to pan</span>
          </div>
        </div>

        <aside className="geo-venue-details" aria-live="polite">
          <span className="geo-detail-kicker">SELECTED SAMPLE VENUE</span>
          <h3>{selectedVenue.name}</h3>
          <p className="geo-venue-type">{selectedVenue.venueType}</p>
          <p className="geo-location-line">{selectedVenue.city}, {selectedVenue.district} district, West Bengal</p>
          <div className="geo-detail-row">
            <span>Capacity</span>
            <strong>
              {selectedVenue.capacity
                ? `${selectedVenue.capacity.people.toLocaleString()} (${selectedVenue.capacity.verified ? "verified" : "unverified sample"})`
                : "Not verified"}
            </strong>
          </div>
          <div className="geo-detail-row">
            <span>Entry points</span>
            <strong>{selectedVenue.entryPoints.join(", ")}</strong>
          </div>
          <div className="geo-detail-row">
            <span>Exit points</span>
            <strong>{selectedVenue.exitPoints.join(", ")}</strong>
          </div>
          <div className="geo-detail-row">
            <span>Nearby roads</span>
            <strong>{selectedVenue.nearbyRoads.join(", ")}</strong>
          </div>
          <p className="geo-venue-description">{selectedVenue.description}</p>
          <div className="geo-data-note">
            Coordinates identify a real landmark/map point, not a registered
            event venue. Pathway overlays are illustrative.
          </div>
        </aside>
      </div>

      <div className="geo-pathway-section">
        <div className="geo-pathway-heading">
          <div>
            <span className="geo-detail-kicker">VENUE PATHWAYS</span>
            <h3>Illustrative movement plan</h3>
          </div>
          <span className="geo-simulation-label">SIMULATION · NOT AN OFFICIAL EVACUATION PLAN</span>
        </div>
        <div className="geo-route-legend" aria-label="Map overlay legend">
          <span><i className="geo-marker-key entry">IN</i> Entry point</span>
          <span><i className="geo-marker-key exit">OUT</i> Exit point</span>
          <span><i className="geo-marker-key volunteer">V</i> Volunteer · Demo</span>
          <span><i className="geo-route-key entry" /> Entry pathway</span>
          <span><i className="geo-route-key exit" /> Exit pathway</span>
          <span><i className="geo-route-key internal" /> Internal pathway</span>
          <span><i className="geo-direction-key">→</i> Illustrative direction</span>
        </div>
        <div className="geo-pathway-layout">
          <div className="geo-venue-canvas-wrap">
            <VenueMap
              key={selectedVenue.id}
              venue={selectedVenue}
              selectedPathwayId={selectedPathwayId}
              blockedPathwayId={blockedPathwayId}
              onSelectPathway={choosePathway}
              onTileError={() => setTileError(true)}
            />
          </div>
          {tileError && (
            <p className="geo-tile-error" role="status">
              OpenStreetMap tiles could not be loaded. Check your connection;
              illustrative pathway controls remain available.
            </p>
          )}

          <div className="geo-pathway-controls">
            <label htmlFor="geo-pathway-select">Select a pathway</label>
            <select
              id="geo-pathway-select"
              value={selectedPathwayId}
              onChange={(event) => setSelectedPathwayId(event.target.value)}
            >
              <option value="">Choose a pathway…</option>
              {selectedVenue.pathways.map((pathway) => (
                <option key={pathway.id} value={pathway.id}>
                  {pathway.kind}: {pathway.name}
                </option>
              ))}
            </select>

            <div className="geo-pathway-list" aria-label="Pathway status list">
              {selectedVenue.pathways.map((pathway) => (
                <button
                  type="button"
                  key={pathway.id}
                  className={`geo-pathway-row ${pathway.id === selectedPathwayId ? "selected" : ""}`}
                  onClick={() => setSelectedPathwayId((current) =>
                    current === pathway.id ? "" : pathway.id,
                  )}
                  aria-pressed={pathway.id === selectedPathwayId}
                >
                  <span className={`geo-pathway-dot ${pathway.kind.toLowerCase()}`} />
                  <span><strong>{pathway.name}</strong><small>{pathway.kind} pathway</small></span>
                  <em className={pathway.id === blockedPathwayId ? "blocked" : ""}>
                    {pathway.id === blockedPathwayId
                      ? "Blocked · demo"
                      : `${pathway.status} · demo`}
                  </em>
                </button>
              ))}
            </div>

            {selectedPathway && (
              <div className="geo-selected-pathway" role="status">
                Selected: <strong>{selectedPathway.name}</strong> · {selectedPathway.kind}
                {blockedPathwayId === selectedPathway.id
                  ? " · Blocked · Demo"
                  : ` · ${selectedPathway.status} · Demo`}
              </div>
            )}
            {blockedPathway && (
              <p className="geo-alt-notice" role="status">
                An alternative illustrative line is shown. It is not a verified
                route or an official evacuation plan.
              </p>
            )}

            <div className="geo-simulation-actions">
              <button
                type="button"
                className="geo-block-button"
                disabled={!selectedPathway || Boolean(blockedPathwayId)}
                onClick={blockSelectedPathway}
              >
                Simulate temporary block
              </button>
              <button
                type="button"
                className="geo-reset-button"
                disabled={!blockedPathwayId}
                onClick={resetSimulation}
              >
                Reset simulation
              </button>
            </div>
          </div>
        </div>
        <div className="geo-volunteer-note">
          Demonstration volunteer markers only. No live location is collected or displayed.
        </div>
      </div>
    </Card>
  );
}
