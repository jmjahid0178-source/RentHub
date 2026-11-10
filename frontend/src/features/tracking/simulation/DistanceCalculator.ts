/**
 * RentHub — Distance, Heading, and Interpolation Utilities
 *
 * Provides accurate geographic calculations:
 * - Haversine distance in kilometers and meters
 * - Forward azimuth (bearing / heading in degrees)
 * - 8-point cardinal direction converter
 * - Linear coordinate interpolation for smooth animation
 */

import { LatLng } from "../types/tracking";

/**
 * Calculates great-circle distance between two coordinates in kilometers using Haversine formula.
 */
export function haversineKm(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  if (lat1 === lat2 && lng1 === lng2) return 0;

  const R = 6371.0; // Earth radius in km
  const dLat = ((lat2 - lat1) * Math.PI) / 180.0;
  const dLng = ((lng2 - lng1) * Math.PI) / 180.0;
  const radLat1 = (lat1 * Math.PI) / 180.0;
  const radLat2 = (lat2 * Math.PI) / 180.0;

  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(radLat1) * Math.cos(radLat2) * Math.sin(dLng / 2) * Math.sin(dLng / 2);

  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
  return Math.round(R * c * 1000) / 1000;
}

/**
 * Calculates great-circle distance in meters.
 */
export function haversineMeters(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  return haversineKm(lat1, lng1, lat2, lng2) * 1000;
}

/**
 * Calculates initial forward azimuth (heading) in degrees [0, 360) from point 1 to point 2.
 */
export function calculateBearing(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  if (lat1 === lat2 && lng1 === lng2) return 0;

  const radLat1 = (lat1 * Math.PI) / 180.0;
  const radLat2 = (lat2 * Math.PI) / 180.0;
  const dLng = ((lng2 - lng1) * Math.PI) / 180.0;

  const y = Math.sin(dLng) * Math.cos(radLat2);
  const x =
    Math.cos(radLat1) * Math.sin(radLat2) -
    Math.sin(radLat1) * Math.cos(radLat2) * Math.cos(dLng);

  const angle = (Math.atan2(y, x) * 180.0) / Math.PI;
  return Math.round(((angle + 360.0) % 360.0) * 10) / 10;
}

/**
 * Converts a compass heading in degrees to an 8-point cardinal abbreviation.
 */
export function getCardinalDirection(degrees: number): string {
  const normalized = (degrees + 360.0) % 360.0;
  const directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  const index = Math.round(normalized / 45) % 8;
  return directions[index];
}

/**
 * Interpolates between two coordinates given fraction t in [0, 1].
 */
export function interpolateLatLng(
  p1: LatLng,
  p2: LatLng,
  t: number
): LatLng {
  const clampedT = Math.max(0, Math.min(1, t));
  return {
    lat: p1.lat + (p2.lat - p1.lat) * clampedT,
    lng: p1.lng + (p2.lng - p1.lng) * clampedT,
  };
}

/**
 * Sums total distance of a coordinate path.
 */
export function calculatePathDistance(path: LatLng[]): number {
  if (path.length < 2) return 0;
  let total = 0;
  for (let i = 0; i < path.length - 1; i++) {
    total += haversineKm(path[i].lat, path[i].lng, path[i + 1].lat, path[i + 1].lng);
  }
  return Math.round(total * 100) / 100;
}
