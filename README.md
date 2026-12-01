Live Link: [https://rent-hub-5awp.vercel.app/](https://rent-hub-flax.vercel.app/)
# RentHub — GPS Asset Tracking & Simulation System

A real-time GPS asset tra
cking and realistic simulation system built for **RentHub Owner Portal**.

---

## 1. Feature Overview & Architecture

The GPS Asset Tracking feature allows item owners to monitor where their rented items currently are, whether they are moving or stationary, their starting point, travelled route, speed, direction, and distance.

### Privacy-Preserving Asset Tracking Concept
- **Asset-Centric, Not Customer Destination Tracking**: The system tracks the item itself during authorized rental periods.
- **Strict Privacy Rule**: The system **never** displays, infers, or exposes the customer's personal destination, future route segments, or destination ETAs.
- The map progressively reveals **only** the segments and coordinates that the item has **already travelled**.

---

## 2. Key Capabilities

| Capability | Description |
| :--- | :--- |
| **Interactive Dhaka Map** | Full Leaflet map centered on Dhaka (Banani, Gulshan, Mohakhali, Dhanmondi, Mirpur, Uttara) with zoom, center, and camera follow modes. |
| **Free-First Map Tiles** | Uses 100% free OpenStreetMap tiles (`tile.openstreetmap.org`) by default without requiring an API key. Includes street and satellite switcher. |
| **Start & Current Markers** | Green starting point badge + dynamic category marker (cars, bikes, cameras, apparel, laptops) with radar pulse and heading rotation. |
| **Progressive Travelled Trail**| Glowing electric blue trail showing historical points already traversed. |
| **Movement & Stationary Detection** | Distinguishes between `MOVING` (>3 km/h), `STATIONARY` (with real-time stationary duration counter), `GPS_SIGNAL_LOST` (>45s no updates), `PAUSED`, and `COMPLETED`. |
| **Horizontal Movement Timeline** | Interactive stepper showing tracking milestones (`Started`, `Movement Recorded`, `Currently Here`, `Still Moving`). Clicking checkpoints jumps to that location on map. |
| **Multi-Item Fleet Switching** | Supports switching between vehicles, motorcycles, apparel, cameras, and laptops while preserving simulation state and history. |
| **Simulation Controls** | Start, pause, resume, single-step forward, reset, speed multipliers (`1x`, `2x`, `5x`, `10x`), and movement mode (`Realistic` vs `Fast Demo`). |
| **History & Route Playback** | Interactive scrubber modal to replay historical routes step-by-step. |
| **Hardware-Ready Provider** | Abstracted tracking provider architecture (`ITrackingProvider`) with `SimulationTrackingProvider` and `RealGpsTrackingProvider` for physical GPS hardware. |

---

## 3. Demo Simulation Scenarios

1. **Banani → Mohakhali Expressway Cruise**:
   - Item: BMW M5 (Marina Bay Blue)
   - Route: Starts at Banani Road 11, cruises along Kemal Ataturk Avenue, Chairman Bari, and Mohakhali Flyover.
2. **Dhanmondi Event Stop & Resume**:
   - Item: Handcrafted Bridal Zardosi Silk Lehenga
   - Route: Starts at Dhanmondi 27, travels down Satmasjid Road, halts at White Hall Convention Center (triggers stationary duration timer), and resumes transit.
3. **Mirpur Signal Loss & Recovery**:
   - Item: Honda CBR 650R SuperSport
   - Route: Travels along Rokeya Sarani, enters underground ramp where telemetry updates drop (triggers `GPS SIGNAL LOST` with last known location), and recovers at Agargaon.
4. **Uttara Expressway & Parking**:
   - Item: Toyota Premio F Package
   - Route: High-speed cruising from Airport Elevated Expressway to Uttara Sector 7, then enters parked state.
5. **Stationary Studio Asset**:
   - Item: Sony Alpha A7 IV Cinema Camera / MacBook Pro M3 Max
   - Route: Verified stationary location inside production soundstage / co-working suite with continuous sensor health heartbeats.

---

## 4. Technology Stack

- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS, Leaflet, Lucide Icons, Zustand.
- **Backend**: FastAPI, Python 3.13, SQLAlchemy 2, PostgreSQL, Redis, Alembic.
- **Mapping**: Leaflet + OpenStreetMap tiles (`https://tile.openstreetmap.org/{z}/{x}/{y}.png`) + Esri World Imagery fallback.

---

## 5. Map Configuration & Environment Variables

### Frontend (`frontend/.env.local`)
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_APP_URL=http://localhost:3000
NEXT_PUBLIC_MAP_PROVIDER=osm
# Optional MapTiler key for custom styling (falls back cleanly to OSM if empty)
NEXT_PUBLIC_MAPTILER_KEY=
```

---

## 6. Running the System

### Start Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Start Frontend
```bash
cd frontend
npm install
npm run dev
```
Access the tracking page at: `http://localhost:3000/owner/tracking`.

---

## 7. API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/gps/owner/active` | Get all active tracked items for the authenticated owner. |
| `GET` | `/api/v1/gps/bookings/{id}` | Get real-time session telemetry and breadcrumb history. |
| `POST` | `/api/v1/gps/bookings/{id}/simulate` | Control simulation (`start`, `pause`, `resume`, `step`, `reset`, `scenario`). |
| `GET` | `/api/v1/gps/demo/scenarios` | Get available simulation scenarios and road profiles. |
| `POST` | `/api/v1/gps/webhook/{tracker_id}` | Hardware ingestion endpoint for physical GPS devices (`X-GPS-Device-Secret`). |

---

## 8. Automated Testing

### Backend Unit Tests
```bash
cd backend && .venv/bin/pytest --no-cov tests/test_gps.py tests/test_gps_simulation.py
```
*(All 10 tests passed)*

### Frontend Simulation Engine Unit Tests
```bash
node frontend/scripts/test_tracking_engine.mjs
```
*(All 5 tests passed: Haversine distance, bearing, cardinal directions, movement status evaluation, and privacy trail verification)*

### TypeScript Verification
```bash
cd frontend && npx tsc --noEmit
```
*(0 errors)*
