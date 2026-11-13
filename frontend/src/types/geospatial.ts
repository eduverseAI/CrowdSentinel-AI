export interface GeoCoordinate {
  latitude: number;
  longitude: number;
}

export interface VenuePathway {
  id: string;
  name: string;
  kind: "Entry" | "Exit" | "Internal";
  status: "Open" | "Review";
  points: [number, number][];
}

export interface VenueMapRecord {
  id: string;
  name: string;
  venueType: string;
  city: string;
  district: string;
  description: string;
  coordinate: GeoCoordinate;
  capacity?: {
    people: number;
    verified: boolean;
  };
  entryPoints: string[];
  exitPoints: string[];
  nearbyRoads: string[];
  pathways: VenuePathway[];
  demoVolunteers: {
    id: string;
    label: string;
    x: number;
    y: number;
  }[];
}

export interface VenueMapDataSource {
  listVenues(): Promise<VenueMapRecord[]>;
}
