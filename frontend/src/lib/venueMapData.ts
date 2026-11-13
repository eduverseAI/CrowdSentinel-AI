import { demoVenueMapRecords } from "../data/demoGeospatial";
import type { VenueMapDataSource, VenueMapRecord } from "../types/geospatial";

export const demoVenueMapDataSource: VenueMapDataSource = {
  async listVenues(): Promise<VenueMapRecord[]> {
    return demoVenueMapRecords;
  },
};
