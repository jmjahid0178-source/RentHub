/**
 * RentHub — Realistic Demo Simulation Scenarios & Fleet Data
 * Verified road coordinates for Dhaka, Bangladesh
 */

import { SimulationScenario, TrackingSessionItem } from "../types/tracking";
import { DEMO_LOCATIONS } from "./demoLocations";

export const DEMO_SCENARIOS: Record<string, SimulationScenario> = {
  // Scenario 1: Cruising Vehicle along Banani -> Mohakhali -> Gulshan corridor
  SCENARIO_1_BANANI_CRUISE: {
    id: "scenario-1-banani-cruise",
    name: "Banani → Mohakhali Expressway Cruise",
    description: "Realistic driving along Kemal Ataturk Avenue & Mohakhali flyover corridor",
    category: "vehicles",
    default_speed_kmh: 42,
    waypoints: [
      { lat: 23.7937, lng: 90.4066, name: "Road 11, Banani, Dhaka", speed_kmh: 0 },
      { lat: 23.7915, lng: 90.4052, name: "Kemal Ataturk Ave & Road 10 Crossing", speed_kmh: 28 },
      { lat: 23.7882, lng: 90.4035, name: "Banani South Gate near Sheraton", speed_kmh: 36 },
      { lat: 23.7831, lng: 90.4005, name: "Chairman Bari Transit Crossing", speed_kmh: 44 },
      { lat: 23.7773, lng: 90.3960, name: "Mohakhali Flyover North Approach", speed_kmh: 52 },
      { lat: 23.7725, lng: 90.3982, name: "Shaheen College Overpass, Mohakhali", speed_kmh: 48 },
      { lat: 23.7681, lng: 90.4038, name: "Jahangir Gate South Corridor", speed_kmh: 41 },
      { lat: 23.7745, lng: 90.4150, name: "Hatirjheel West Ramp Link", speed_kmh: 39 },
      { lat: 23.7806, lng: 90.4168, name: "Gulshan 1 South Avenue Crossing", speed_kmh: 32 },
      { lat: 23.7865, lng: 90.4152, name: "Gulshan Avenue Commercial Link", speed_kmh: 24 },
      { lat: 23.7925, lng: 90.4078, name: "Gulshan 2 Circle Link, Dhaka", speed_kmh: 18 },
      { lat: 23.7937, lng: 90.4066, name: "Safely Returned to Banani Hub", speed_kmh: 0 },
    ],
  },

  // Scenario 2: Dhanmondi stop & resume (Wedding event stop with stationary timer)
  SCENARIO_2_DHANMONDI_STOP: {
    id: "scenario-2-dhanmondi-stop",
    name: "Dhanmondi Event Stop & Resume",
    description: "Item travels along Satmasjid Road, halts at venue, then resumes transit",
    category: "fashion",
    default_speed_kmh: 18,
    stops_along_way: [
      { stop_index: 3, duration_ticks: 6 }, // Halts at White Hall Convention Center
    ],
    waypoints: [
      { lat: 23.7538, lng: 90.3762, name: "Road 27 Hub, Dhanmondi, Dhaka", speed_kmh: 0 },
      { lat: 23.7512, lng: 90.3745, name: "Satmasjid Road near Shimanto Square", speed_kmh: 18 },
      { lat: 23.7485, lng: 90.3769, name: "Dhanmondi Lake Bridge Promenade", speed_kmh: 14 },
      { lat: 23.7461, lng: 90.3742, name: "White Hall Convention Center (Event Hall)", speed_kmh: 0 },
      { lat: 23.7441, lng: 90.3728, name: "Abahani Field VIP Gate, Road 19", speed_kmh: 12 },
      { lat: 23.7496, lng: 90.3812, name: "Mirpur Road crossing near LabAid Hospital", speed_kmh: 22 },
      { lat: 23.7538, lng: 90.3762, name: "Road 27 Suite, Dhanmondi, Dhaka", speed_kmh: 0 },
    ],
  },

  // Scenario 3: Mirpur signal loss & recovery (Simulates basement parking / flyover tunnel)
  SCENARIO_3_MIRPUR_SIGNAL_LOSS: {
    id: "scenario-3-mirpur-signal-loss",
    name: "Mirpur Signal Loss & Recovery",
    description: "Item enters underground parking; triggers GPS Signal Lost, then recovers",
    category: "motorcycles",
    default_speed_kmh: 38,
    signal_loss_segment: { start_index: 2, end_index: 4 },
    waypoints: [
      { lat: 23.8067, lng: 90.3686, name: "Mirpur 10 Metro Station Plaza", speed_kmh: 0 },
      { lat: 23.8012, lng: 90.3712, name: "Rokeya Sarani South Corridor", speed_kmh: 35 },
      { lat: 23.7945, lng: 90.3755, name: "Shewrapara Metro Underground Ramp (Signal Weak)", speed_kmh: 15 },
      { lat: 23.7891, lng: 90.3782, name: "Kazipara Basement Parking (Signal Lost)", speed_kmh: 0 },
      { lat: 23.7834, lng: 90.3815, name: "Agargaon Metro Connector (Signal Recovered)", speed_kmh: 32 },
      { lat: 23.7773, lng: 90.3860, name: "Bijoy Sarani Overpass Crossing", speed_kmh: 40 },
      { lat: 23.8067, lng: 90.3686, name: "Mirpur 10 Hub, Dhaka", speed_kmh: 0 },
    ],
  },

  // Scenario 4: Uttara Airport Expressway & Parking
  SCENARIO_4_UTTARA_PARK: {
    id: "scenario-4-uttara-park",
    name: "Uttara Expressway & Parking",
    description: "High speed highway cruising from Airport corridor into parked state",
    category: "vehicles",
    default_speed_kmh: 56,
    stops_along_way: [{ stop_index: 5, duration_ticks: 999 }],
    waypoints: [
      { lat: 23.8433, lng: 90.3978, name: "Airport Road Terminal Gate, Dhaka", speed_kmh: 0 },
      { lat: 23.8521, lng: 90.3925, name: "Airport Elevated Expressway Ramp", speed_kmh: 58 },
      { lat: 23.8640, lng: 90.3882, name: "Azampur Interchange Northbound", speed_kmh: 62 },
      { lat: 23.8715, lng: 90.3831, name: "Jasimuddin Road Crossing, Uttara", speed_kmh: 45 },
      { lat: 23.8759, lng: 90.3795, name: "Sector 7 Commercial Plaza, Uttara", speed_kmh: 20 },
      { lat: 23.8785, lng: 90.3762, name: "Corporate Office Parking Bay (Parked)", speed_kmh: 0 },
    ],
  },

  // Scenario 5: Stationary Studio Asset (Camera / Photography equipment)
  SCENARIO_5_STATIONARY: {
    id: "scenario-5-stationary",
    name: "Banani Soundstage & Shoot Transit",
    description: "Asset rests inside verified studio geofence, with periodic transit to photoshoot locations",
    category: "cameras",
    default_speed_kmh: 18,
    waypoints: [
      { lat: 23.7937, lng: 90.4066, name: "Studio 9 Soundstage, Road 11, Banani, Dhaka", speed_kmh: 0 },
      { lat: 23.7915, lng: 90.4052, name: "Kemal Ataturk Ave Crossing, Banani", speed_kmh: 20 },
      { lat: 23.7925, lng: 90.4078, name: "Gulshan 2 Lake Park Promenade (Outdoor Shoot)", speed_kmh: 0 },
      { lat: 23.7937, lng: 90.4066, name: "Studio 9 Soundstage, Road 11, Banani, Dhaka", speed_kmh: 0 },
    ],
  },

  // Scenario 6: Tech / Electronics Co-Working & Desk Station
  SCENARIO_6_TECH_COWORKING: {
    id: "scenario-6-tech-coworking",
    name: "Gulshan Tech Hub & Office Desk",
    description: "High-value tech asset resting safely on verified office workstation, with transit between meetings",
    category: "electronics",
    default_speed_kmh: 18,
    waypoints: [
      { lat: 23.7806, lng: 90.4168, name: "Silicon Tower Workstation, Gulshan 1, Dhaka", speed_kmh: 0 },
      { lat: 23.7745, lng: 90.4150, name: "Police Plaza Link, Gulshan 1", speed_kmh: 22 },
      { lat: 23.7773, lng: 90.3960, name: "Mohakhali Meeting Suite Corridor", speed_kmh: 18 },
      { lat: 23.7806, lng: 90.4168, name: "Silicon Tower Workstation, Gulshan 1, Dhaka", speed_kmh: 0 },
    ],
  },
};

/**
 * Pre-configured demo fleet items representing different categories
 */
export const INITIAL_DEMO_FLEET: TrackingSessionItem[] = [
  // 1. Fashion & Apparel: Handcrafted Bridal Lehenga
  {
    id: "session-fashion-lehenga",
    booking_id: "bk-fashion-lehenga-01",
    product_id: "prod-bridal-lehenga",
    product_title: "Handcrafted Bridal Zardosi Silk Lehenga (Emerald Green & Gold)",
    product_image: "https://images.unsplash.com/photo-1610030469983-98e550d6193c?auto=format&fit=crop&w=800&q=80",
    category: "fashion",
    renter_name: "Shohidul Islam",
    rental_period: "24 Sep – 27 Sep, 2026",
    start_lat: 23.7538,
    start_lng: 90.3762,
    start_location_name: "Dhanmondi Road 27 Studio",
    start_time: "11:00 AM",
    current_lat: 23.7461,
    current_lng: 90.3742,
    current_location_name: "White Hall Convention Center, Dhanmondi",
    speed_kmh: 0.0,
    heading_deg: 0.0,
    heading_cardinal: "S",
    distance_travelled_km: 2.1,
    movement_status: "STATIONARY",
    stationary_duration_seconds: 720, // 12 minutes
    last_updated: "2 mins ago",
    signal_status: "EXCELLENT",
    battery_pct: 94,
    battery_label: "Discreet CR2032 Micro Asset Tag",
    scenario_id: "scenario-2-dhanmondi-stop",
    travelled_path: [
      { lat: 23.7538, lng: 90.3762 },
      { lat: 23.7512, lng: 90.3745 },
      { lat: 23.7485, lng: 90.3769 },
      { lat: 23.7461, lng: 90.3742 },
    ],
    breadcrumbs: [],
    timeline: [
      {
        id: "tl-leh-1",
        time: "11:00 AM",
        title: "Dispatched from Studio",
        location_name: "Dhanmondi 27",
        status: "MOVING",
        lat: 23.7538,
        lng: 90.3762,
      },
      {
        id: "tl-leh-2",
        time: "11:15 AM",
        title: "Stationary at Venue",
        location_name: "White Hall Convention Center",
        status: "STATIONARY",
        lat: 23.7461,
        lng: 90.3742,
        is_current: true,
      },
    ],
  },

  // 2. Vehicles: BMW M5 Competition
  {
    id: "session-bmw-m5",
    booking_id: "bk-bmw-m5-dhaka",
    product_id: "prod-bmw-m5",
    product_title: "BMW M5 Competition (F90) — Marina Bay Blue",
    product_image: "https://images.unsplash.com/photo-1555215695-3004980ad54e?auto=format&fit=crop&w=800&q=80",
    category: "vehicles",
    renter_name: "Rafsan Ahmed",
    rental_period: "20 Sep – 23 Sep, 2026",
    start_lat: 23.7937,
    start_lng: 90.4066,
    start_location_name: "Banani Hub, Dhaka",
    start_time: "09:00 AM",
    current_lat: 23.7773,
    current_lng: 90.3960,
    current_location_name: "Mohakhali, Dhaka",
    speed_kmh: 42.0,
    heading_deg: 45.0,
    heading_cardinal: "NE",
    distance_travelled_km: 8.6,
    movement_status: "MOVING",
    stationary_duration_seconds: 0,
    last_updated: "Just now",
    signal_status: "EXCELLENT",
    battery_pct: 98,
    battery_label: "12V OBD-II Constant Power",
    scenario_id: "scenario-1-banani-cruise",
    travelled_path: [
      { lat: 23.7937, lng: 90.4066 },
      { lat: 23.7915, lng: 90.4052 },
      { lat: 23.7882, lng: 90.4035 },
      { lat: 23.7831, lng: 90.4005 },
      { lat: 23.7773, lng: 90.3960 },
    ],
    breadcrumbs: [
      {
        lat: 23.7937,
        lng: 90.4066,
        timestamp: "2026-09-20T09:00:00Z",
        speed_kmh: 0,
        heading_deg: 0,
        location_name: "Banani Commercial Area",
        status: "STATIONARY",
      },
      {
        lat: 23.7882,
        lng: 90.4035,
        timestamp: "2026-09-20T09:05:00Z",
        speed_kmh: 36,
        heading_deg: 210,
        location_name: "Kemal Ataturk Avenue",
        status: "MOVING",
      },
      {
        lat: 23.7773,
        lng: 90.3960,
        timestamp: "2026-09-20T09:12:00Z",
        speed_kmh: 42,
        heading_deg: 45,
        location_name: "Mohakhali Flyover Corridor",
        status: "MOVING",
      },
    ],
    timeline: [
      {
        id: "tl-1",
        time: "09:00 AM",
        title: "Tracking Started",
        location_name: "Banani",
        status: "MOVING",
        lat: 23.7937,
        lng: 90.4066,
      },
      {
        id: "tl-2",
        time: "09:05 AM",
        title: "Movement Recorded",
        location_name: "Tejgaon Links",
        status: "MOVING",
        lat: 23.7882,
        lng: 90.4035,
      },
      {
        id: "tl-3",
        time: "09:12 AM",
        title: "Currently Here",
        location_name: "Mohakhali",
        status: "MOVING",
        lat: 23.7773,
        lng: 90.3960,
        is_current: true,
      },
    ],
  },

  // 3. Motorcycles: Honda CBR 650R
  {
    id: "session-honda-cbr",
    booking_id: "bk-honda-cbr-650",
    product_id: "prod-honda-cbr",
    product_title: "Honda CBR 650R SuperSport — Grand Prix Red",
    product_image: "https://images.unsplash.com/photo-1568772585407-9361f9bf3a87?auto=format&fit=crop&w=800&q=80",
    category: "motorcycles",
    renter_name: "Tanvir Hossain",
    rental_period: "22 Sep – 25 Sep, 2026",
    start_lat: 23.8067,
    start_lng: 90.3686,
    start_location_name: "Mirpur 10 Terminal",
    start_time: "10:15 AM",
    current_lat: 23.8012,
    current_lng: 90.3712,
    current_location_name: "Rokeya Sarani, Mirpur",
    speed_kmh: 35.0,
    heading_deg: 160.0,
    heading_cardinal: "SE",
    distance_travelled_km: 3.4,
    movement_status: "MOVING",
    stationary_duration_seconds: 0,
    last_updated: "Just now",
    signal_status: "EXCELLENT",
    battery_pct: 95,
    battery_label: "Under-Seat Waterproof GPS Tag",
    scenario_id: "scenario-3-mirpur-signal-loss",
    travelled_path: [
      { lat: 23.8067, lng: 90.3686 },
      { lat: 23.8012, lng: 90.3712 },
    ],
    breadcrumbs: [],
    timeline: [
      {
        id: "tl-cbr-1",
        time: "10:15 AM",
        title: "Tracking Started",
        location_name: "Mirpur 10",
        status: "MOVING",
        lat: 23.8067,
        lng: 90.3686,
      },
      {
        id: "tl-cbr-2",
        time: "10:20 AM",
        title: "Currently Here",
        location_name: "Rokeya Sarani",
        status: "MOVING",
        lat: 23.8012,
        lng: 90.3712,
        is_current: true,
      },
    ],
  },

  // 4. Cameras & Cinema Equipment: Sony Alpha A7 IV
  {
    id: "session-camera-sony",
    booking_id: "bk-sony-alpha-a7",
    product_id: "prod-sony-a7iv",
    product_title: "Sony Alpha A7 IV Cinema Camera + 24-70mm G Master",
    product_image: "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=800&q=80",
    category: "cameras",
    renter_name: "Nusrat Jahan",
    rental_period: "23 Sep – 24 Sep, 2026",
    start_lat: 23.7937,
    start_lng: 90.4066,
    start_location_name: "Banani Production House",
    start_time: "07:30 AM",
    current_lat: 23.7937,
    current_lng: 90.4066,
    current_location_name: "Studio 9 Soundstage, Banani, Dhaka",
    speed_kmh: 0.0,
    heading_deg: 0.0,
    heading_cardinal: "N",
    distance_travelled_km: 0.0,
    movement_status: "STATIONARY",
    stationary_duration_seconds: 3600, // 1 hour
    last_updated: "30 seconds ago",
    signal_status: "EXCELLENT",
    battery_pct: 88,
    battery_label: "Pelican Case Cellular BLE Sensor",
    scenario_id: "scenario-5-stationary",
    travelled_path: [{ lat: 23.7937, lng: 90.4066 }],
    breadcrumbs: [],
    timeline: [
      {
        id: "tl-cam-1",
        time: "07:30 AM",
        title: "Checked into Studio",
        location_name: "Banani Studio 9",
        status: "STATIONARY",
        lat: 23.7937,
        lng: 90.4066,
        is_current: true,
      },
    ],
  },

  {
    id: "session-macbook-pro",
    booking_id: "bk-macbook-m3-pro",
    product_id: "prod-macbook-m3",
    product_title: "Apple MacBook Pro 16\" M3 Max (36GB RAM, 1TB SSD)",
    product_image: "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?auto=format&fit=crop&w=800&q=80",
    category: "electronics",
    renter_name: "Asif Karim",
    rental_period: "19 Sep – 29 Sep, 2026",
    start_lat: 23.7806,
    start_lng: 90.4168,
    start_location_name: "Gulshan 1 Tech Hub",
    start_time: "09:30 AM",
    current_lat: 23.7806,
    current_lng: 90.4168,
    current_location_name: "Silicon Tower, Gulshan 1, Dhaka",
    speed_kmh: 0.0,
    heading_deg: 0.0,
    heading_cardinal: "N",
    distance_travelled_km: 0.0,
    movement_status: "STATIONARY",
    stationary_duration_seconds: 2400,
    last_updated: "Just now",
    signal_status: "EXCELLENT",
    battery_pct: 96,
    battery_label: "Hardware Encrypted Beacon",
    scenario_id: "scenario-6-tech-coworking",
    travelled_path: [{ lat: 23.7806, lng: 90.4168 }],
    breadcrumbs: [],
    timeline: [
      {
        id: "tl-mb-1",
        time: "09:30 AM",
        title: "Office Co-Working Verified",
        location_name: "Silicon Tower, Gulshan 1",
        status: "STATIONARY",
        lat: 23.7806,
        lng: 90.4168,
        is_current: true,
      },
    ],
  },
];

/**
 * Returns the best-style simulation scenario automatically for a category.
 */
export function getCategoryDefaultScenario(category: string): string {
  switch (category) {
    case "fashion":
      return "scenario-2-dhanmondi-stop";
    case "motorcycles":
      return "scenario-3-mirpur-signal-loss";
    case "cameras":
      return "scenario-5-stationary";
    case "electronics":
      return "scenario-6-tech-coworking";
    case "vehicles":
    default:
      return "scenario-1-banani-cruise";
  }
}
