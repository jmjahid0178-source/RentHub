/**
 * RentHub — Centralized Demo Locations Configuration
 * Verified coordinate anchors for Dhaka, Bangladesh
 */

export interface LocationAnchor {
  id: string;
  name: string;
  area: string;
  city: string;
  lat: number;
  lng: number;
  description?: string;
}

export const DHAKA_CENTER = {
  lat: 23.8103,
  lng: 90.4125,
  zoom: 12,
  city: "Dhaka",
  country: "Bangladesh",
};

export const DEMO_LOCATIONS: Record<string, LocationAnchor> = {
  BANANI: {
    id: "banani",
    name: "Banani Commercial Area",
    area: "Banani",
    city: "Dhaka",
    lat: 23.7937,
    lng: 90.4066,
    description: "Road 11, Kemal Ataturk Avenue Corridor",
  },
  GULSHAN_1: {
    id: "gulshan_1",
    name: "Gulshan 1 Circle",
    area: "Gulshan 1",
    city: "Dhaka",
    lat: 23.7806,
    lng: 90.4168,
    description: "South Avenue & Police Plaza zone",
  },
  GULSHAN_2: {
    id: "gulshan_2",
    name: "Gulshan 2 Circle",
    area: "Gulshan 2",
    city: "Dhaka",
    lat: 23.7925,
    lng: 90.4078,
    description: "Diplomatic zone & Madani Avenue",
  },
  MOHAKHALI: {
    id: "mohakhali",
    name: "Mohakhali Flyover Corridor",
    area: "Mohakhali",
    city: "Dhaka",
    lat: 23.7773,
    lng: 90.3960,
    description: "Wireless gate and flyover transit zone",
  },
  DHANMONDI: {
    id: "dhanmondi",
    name: "Dhanmondi Road 27",
    area: "Dhanmondi",
    city: "Dhaka",
    lat: 23.7461,
    lng: 90.3742,
    description: "Satmasjid Road, Shimanto Square area",
  },
  MOHAMMADPUR: {
    id: "mohammadpur",
    name: "Mohammadpur Town Hall",
    area: "Mohammadpur",
    city: "Dhaka",
    lat: 23.7650,
    lng: 90.3580,
    description: "Ring Road & Asad Avenue connector",
  },
  MIRPUR_10: {
    id: "mirpur_10",
    name: "Mirpur 10 Roundabout",
    area: "Mirpur",
    city: "Dhaka",
    lat: 23.8067,
    lng: 90.3686,
    description: "Metro Rail transit node and commercial avenue",
  },
  UTTARA: {
    id: "uttara",
    name: "Uttara Sector 7 / Jasimuddin",
    area: "Uttara",
    city: "Dhaka",
    lat: 23.8759,
    lng: 90.3795,
    description: "Dhaka-Mymensingh Highway corridor",
  },
  DHAKA_AIRPORT: {
    id: "dhaka_airport",
    name: "Hazrat Shahjalal International Airport",
    area: "Kurmitola",
    city: "Dhaka",
    lat: 23.8433,
    lng: 90.3978,
    description: "Airport Expressway Terminal",
  },
  TEJGAON: {
    id: "tejgaon",
    name: "Tejgaon Industrial Area",
    area: "Tejgaon",
    city: "Dhaka",
    lat: 23.7598,
    lng: 90.3905,
    description: "Shaheed Tajuddin Ahmed Sarani",
  },
  HATIRJHEEL: {
    id: "hatirjheel",
    name: "Hatirjheel Lakefront Expressway",
    area: "Hatirjheel",
    city: "Dhaka",
    lat: 23.7745,
    lng: 90.4150,
    description: "Amphitheater & lake overlook ring road",
  },
  KURIL: {
    id: "kuril",
    name: "Kuril Interchange Flyover",
    area: "Kuril",
    city: "Dhaka",
    lat: 23.8152,
    lng: 90.4201,
    description: "300 Feet Purbachal Express link",
  },
};

/**
 * Dense spatial landmark network for real-time map reading in Dhaka.
 * Matches road labels printed on OpenStreetMap tiles.
 */
export const DHAKA_SPATIAL_LANDMARKS: { lat: number; lng: number; name: string; area: string }[] = [
  // Banani / Mohakhali Corridor (Matches user screenshot: Chairman Bari / কড়াইল)
  { lat: 23.7937, lng: 90.4066, name: "Road 11, Banani Commercial Area", area: "Banani" },
  { lat: 23.7915, lng: 90.4052, name: "Kemal Ataturk Ave (Road 10)", area: "Banani" },
  { lat: 23.7882, lng: 90.4035, name: "Banani South Gate near Sheraton", area: "Banani" },
  { lat: 23.7850, lng: 90.4018, name: "Bir Uttam AK Khandakar Rd near Korail", area: "Mohakhali" },
  { lat: 23.7831, lng: 90.4005, name: "Chairman Bari (চেয়ারম্যান বাড়ি), Mohakhali", area: "Mohakhali" },
  { lat: 23.7800, lng: 90.3980, name: "Mohakhali Wireless Gate Corridor", area: "Mohakhali" },
  { lat: 23.7773, lng: 90.3960, name: "Mohakhali Flyover North Approach", area: "Mohakhali" },
  { lat: 23.7725, lng: 90.3982, name: "Shaheen College Overpass, Mohakhali", area: "Mohakhali" },
  { lat: 23.7681, lng: 90.4038, name: "Jahangir Gate South Corridor", area: "Tejgaon" },
  { lat: 23.7745, lng: 90.4150, name: "Hatirjheel West Ramp & Lake Promenade", area: "Hatirjheel" },
  { lat: 23.7806, lng: 90.4168, name: "Gulshan 1 South Avenue near Police Plaza", area: "Gulshan" },
  { lat: 23.7865, lng: 90.4152, name: "Gulshan Avenue Commercial Corridor", area: "Gulshan" },
  { lat: 23.7925, lng: 90.4078, name: "Gulshan 2 Circle Roundabout", area: "Gulshan" },

  // Dhanmondi Corridor (Fashion / Wedding Events)
  { lat: 23.7538, lng: 90.3762, name: "Road 27 Suite, Dhanmondi", area: "Dhanmondi" },
  { lat: 23.7512, lng: 90.3745, name: "Satmasjid Road near Shimanto Square", area: "Dhanmondi" },
  { lat: 23.7485, lng: 90.3769, name: "Dhanmondi Lake Bridge (Road 32)", area: "Dhanmondi" },
  { lat: 23.7461, lng: 90.3742, name: "White Hall Convention Center (Wedding Hall)", area: "Dhanmondi" },
  { lat: 23.7441, lng: 90.3728, name: "Abahani Field VIP Gate, Road 19", area: "Dhanmondi" },
  { lat: 23.7496, lng: 90.3812, name: "Mirpur Road near LabAid Hospital", area: "Dhanmondi" },

  // Mirpur Corridor
  { lat: 23.8067, lng: 90.3686, name: "Mirpur 10 Metro Station Roundabout", area: "Mirpur" },
  { lat: 23.8012, lng: 90.3712, name: "Rokeya Sarani South Corridor", area: "Mirpur" },
  { lat: 23.7945, lng: 90.3755, name: "Shewrapara Metro Pillar Line", area: "Mirpur" },
  { lat: 23.7891, lng: 90.3782, name: "Kazipara Commercial Arcade", area: "Mirpur" },
  { lat: 23.7834, lng: 90.3815, name: "Agargaon Metro Connector", area: "Agargaon" },
  { lat: 23.7773, lng: 90.3860, name: "Bijoy Sarani Overpass Crossing", area: "Tejgaon" },

  // Uttara & Airport Corridor
  { lat: 23.8433, lng: 90.3978, name: "Airport Road Terminal Gate", area: "Kurmitola" },
  { lat: 23.8521, lng: 90.3925, name: "Airport Elevated Expressway Ramp", area: "Uttara" },
  { lat: 23.8640, lng: 90.3882, name: "Azampur Interchange Northbound", area: "Uttara" },
  { lat: 23.8715, lng: 90.3831, name: "Jasimuddin Road Crossing", area: "Uttara" },
  { lat: 23.8759, lng: 90.3795, name: "Sector 7 Commercial Plaza", area: "Uttara" },
  { lat: 23.8785, lng: 90.3762, name: "Corporate Office Parking Bay", area: "Uttara" },
];

/**
 * Resolves current lat/lng to the most accurate real-time road/landmark label on the map.
 */
export function resolveDynamicMapLocation(
  lat: number,
  lng: number,
  fallbackLabel?: string
): string {
  if (!lat || !lng) return fallbackLabel || "Dhaka, Bangladesh";

  let closest = DHAKA_SPATIAL_LANDMARKS[0];
  let minDistance = Infinity;

  for (const lm of DHAKA_SPATIAL_LANDMARKS) {
    // Euclidean approximation for fast micro-distance
    const dLat = (lm.lat - lat) * 111.0;
    const dLng = (lm.lng - lng) * 111.0 * Math.cos((lat * Math.PI) / 180.0);
    const distKm = Math.sqrt(dLat * dLat + dLng * dLng);

    if (distKm < minDistance) {
      minDistance = distKm;
      closest = lm;
    }
  }

  // If very close to a mapped landmark/crossing (< 300 meters)
  if (minDistance <= 0.3) {
    return closest.name;
  }

  // If between 300m and 800m
  if (minDistance <= 0.8) {
    return `Near ${closest.name}, Dhaka`;
  }

  return fallbackLabel || `${closest.area}, Dhaka`;
}
