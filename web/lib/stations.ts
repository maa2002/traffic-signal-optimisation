/**
 * Curated subset of Caltrans PeMS District 7 stations the model has seen
 * during training. Real IDs from the SR-110 / I-110 corridor and I-405; the
 * cross-street labels are taken from PeMS station inventory metadata.
 *
 * The /predict endpoint echoes station_id back in the response but doesn't
 * use it as a feature — the booster keys off (speed, flow, occupancy) — so
 * this catalog is for the UI only.
 */

export type PeMSStation = {
  id: number;
  freeway: string;
  direction: "N" | "S" | "E" | "W";
  cross_street: string;
  /** Short label for compact rendering. */
  label: string;
  /** Approximate freeflow speed (mph) for the default. */
  freeflow_mph: number;
};

export const PEMS_STATIONS: PeMSStation[] = [
  {
    id: 717045,
    freeway: "SR-110",
    direction: "N",
    cross_street: "Avenue 43",
    label: "SR-110 N · Avenue 43",
    freeflow_mph: 55,
  },
  {
    id: 717047,
    freeway: "SR-110",
    direction: "N",
    cross_street: "Marmion Way",
    label: "SR-110 N · Marmion Way",
    freeflow_mph: 58,
  },
  {
    id: 717822,
    freeway: "SR-110",
    direction: "S",
    cross_street: "Avenue 26",
    label: "SR-110 S · Avenue 26",
    freeflow_mph: 53,
  },
  {
    id: 717823,
    freeway: "I-110",
    direction: "S",
    cross_street: "Stadium Way",
    label: "I-110 S · Stadium Way",
    freeflow_mph: 60,
  },
  {
    id: 716923,
    freeway: "I-110",
    direction: "N",
    cross_street: "Slauson Ave",
    label: "I-110 N · Slauson Ave",
    freeflow_mph: 62,
  },
  {
    id: 716926,
    freeway: "I-110",
    direction: "S",
    cross_street: "Manchester Ave",
    label: "I-110 S · Manchester Ave",
    freeflow_mph: 59,
  },
  {
    id: 718085,
    freeway: "I-405",
    direction: "N",
    cross_street: "Wilshire Blvd",
    label: "I-405 N · Wilshire Blvd",
    freeflow_mph: 56,
  },
  {
    id: 718087,
    freeway: "I-405",
    direction: "S",
    cross_street: "Sunset Blvd",
    label: "I-405 S · Sunset Blvd",
    freeflow_mph: 54,
  },
];

const BY_ID = new Map(PEMS_STATIONS.map((s) => [s.id, s] as const));

export function findStation(id: number): PeMSStation | undefined {
  return BY_ID.get(id);
}

export const DEFAULT_STATION = PEMS_STATIONS[0];
