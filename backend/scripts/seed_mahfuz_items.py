"""
Seed script to create 24 rich demo rental items for mahfuzOwner@gmail.com
"""

import asyncio
import re
import uuid
from decimal import Decimal
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.models.user import User
from app.models.category import Category
from app.models.product import Product, ProductImage
from app.services.gps_locations import resolve_coordinates

ITEMS_DATA = [
    # ── Category 1: Vehicles (High GPS Value) ──────────────────────────────────
    {
        "category_slug": "vehicles",
        "title": "Toyota Premio F 2021 Luxury Sedan (Self-Drive or Chauffeur)",
        "slug": "toyota-premio-f-2021-luxury-sedan-dhaka",
        "price_per_day": 4500.0,
        "security_deposit": 15000.0,
        "condition": "Excellent",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Gulshan 2",
        "avg_rating": 4.95,
        "review_count": 28,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 10,
        "offer_title": "Weekend Gateway Special - 10% Off",
        "offer_active": True,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 30.0,
        "description": """### Toyota Premio F 2021 — Premium Executive Sedan

Enjoy seamless business trips or family getaways in Dhaka with this pristine **Toyota Premio F Package (2021)**. 

#### Highlights & Amenities:
* **Engine:** 1.5L VVT-i Fuel-Efficient Engine (Octane Driven)
* **Interior:** Plush Beige Leather Seating, Dual-zone Climate Control AC
* **Technology:** Android Auto / Apple CarPlay touch infotainment, 360-degree reverse camera
* **Safety:** Automatic Emergency Braking, Traction Control, 6 Airbags, Anti-Lock Braking System
* **GPS Tracking:** Real-time platform tracking & geofencing protection included

#### Rental Requirements:
* Valid Bangladeshi Driving License & NID verification required for self-drive.
* Fuel policy: Return with same level of octane.
* Chauffeur service available upon request (+৳800/day).""",
        "images": [
            "https://images.unsplash.com/photo-1549399542-7e3f8b79c341?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "vehicles",
        "title": "Honda CB150R Streetster Cafe Racer Edition",
        "slug": "honda-cb150r-streetster-cafe-racer-banani",
        "price_per_day": 1600.0,
        "security_deposit": 6000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Banani",
        "avg_rating": 4.90,
        "review_count": 19,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 25.0,
        "description": """### Honda CB150R Streetster — Modern Neo Sports Café

Navigate Dhaka traffic with unmatched agility and style. The CB150R Streetster is lightweight, powerful, and remarkably smooth.

#### Key Features:
* **Engine:** 149cc DOHC 4-valve liquid-cooled engine with 6-speed transmission
* **Brakes:** Dual-channel ABS with Nissin radial-mount caliper
* **Lighting:** Full LED headlight and digital multifunction LCD meter
* **Suspension:** 41mm Showa upside-down (USD) front forks
* **Complimentary:** 2x Certified Helmets, smartphone handlebar mount, disc lock

#### Rental Terms:
* Minimum 21 years old with valid Motorcycle Driving License.
* Helmets must be worn at all times.""",
        "images": [
            "https://images.unsplash.com/photo-1558981403-c5f9899a28bc?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1568772585407-9361f9bf3a87?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1609630875171-b1321377ee65?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "vehicles",
        "title": "Yamaha FZ-S Version 3.0 FI ABS (Matte Dark Navy)",
        "slug": "yamaha-fzs-v3-fi-abs-dhanmondi",
        "price_per_day": 1300.0,
        "security_deposit": 5000.0,
        "condition": "Excellent",
        "delivery_option": "pickup",
        "city": "Dhaka",
        "area": "Dhanmondi",
        "avg_rating": 4.88,
        "review_count": 14,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 20.0,
        "description": """### Yamaha FZ-S Version 3.0 FI ABS

The most popular commuter street-fighter bike in Bangladesh, offering comfortable upright ergonomic seating and fantastic 45+ km/L mileage.

#### Equipment & Specs:
* **Engine:** 149cc Blue Core Fuel Injection Engine
* **Braking:** Single-Channel Bosch ABS with Front & Rear Disc
* **Tires:** Wide 140/60 radial rear tyre for superior road grip
* **Included:** 1 Studds Full-Face Helmet, rain cover, cable lock

Ideal for daily commutes, university runs, or exploring Dhaka city.""",
        "images": [
            "https://images.unsplash.com/photo-1591637333184-19aa84b3e01f?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1449426468159-d96dbf08f19f?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "vehicles",
        "title": "Hyundai Santa Fe 7-Seater Turbo AWD SUV",
        "slug": "hyundai-santa-fe-7-seater-turbo-awd-uttara",
        "price_per_day": 7500.0,
        "security_deposit": 25000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Uttara",
        "avg_rating": 4.98,
        "review_count": 32,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 15,
        "offer_title": "Family Holiday Special - 15% Off",
        "offer_active": True,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 50.0,
        "description": """### Hyundai Santa Fe 7-Seater All-Wheel Drive (AWD)

Travel anywhere across Bangladesh in complete comfort. Perfect for Sylhet tea garden tours, Cox's Bazar road trips, or airport VIP family pickups.

#### Vehicle Specs:
* **Capacity:** 7 Full Adults with generous luggage compartment
* **Drivetrain:** HTRAC All-Wheel Drive with Sand/Mud/Snow drive modes
* **Roof:** Panoramic sliding glass sunroof
* **Audio:** Harman Kardon 12-speaker premium surround sound system
* **Convenience:** Wireless smartphone charging, power tailgate, ventilated front seats
* **Security:** Real-time satellite GPS tracking with automated geofencing

Chauffeur service available or self-drive with verified credentials.""",
        "images": [
            "https://images.unsplash.com/photo-1533473359331-0135ef1b58bf?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1542282088-72c9c27ed0cd?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1502877338535-766e1452684a?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 2: Cameras & Production ──────────────────────────────────────
    {
        "category_slug": "cameras",
        "title": "Sony Alpha A7 IV Full-Frame Camera + 24-70mm f/2.8 GM Lens",
        "slug": "sony-a7iv-full-frame-24-70mm-gm-gulshan",
        "price_per_day": 3200.0,
        "security_deposit": 12000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Gulshan 1",
        "avg_rating": 4.96,
        "review_count": 41,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Sony Alpha A7 IV + Sony FE 24-70mm F2.8 GM Lens

The industry standard hybrid workhorse for wedding cinematographers, commercial photographers, and content creators.

#### Kit Includes:
* Sony A7 IV 33MP Full-Frame Mirrorless Body (4K 60p 10-bit 4:2:2)
* Sony FE 24-70mm f/2.8 G Master constant aperture lens
* 2x Original Sony NP-FZ100 Batteries + Dual Bay Fast Charger
* 1x 128GB SanDisk Extreme PRO V90 SDXC Card (300 MB/s)
* Peak Design Slide Camera Strap & Padded Carry Bag
* Sensor cleaning kit & Polarizing UV Filter

Ready for high-end client commercial shoots and documentaries.""",
        "images": [
            "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1502920917128-1aa500764cbd?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1617005082133-548c4dd27f35?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "cameras",
        "title": "DJI Mavic 3 Pro Cine Drone with DJI RC Pro Screen Controller",
        "slug": "dji-mavic-3-pro-cine-drone-banani",
        "price_per_day": 4800.0,
        "security_deposit": 20000.0,
        "condition": "Like New",
        "delivery_option": "pickup",
        "city": "Dhaka",
        "area": "Banani",
        "avg_rating": 4.97,
        "review_count": 23,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 10,
        "offer_title": "Aerial Filmmakers Discount",
        "offer_active": True,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 30.0,
        "description": """### DJI Mavic 3 Pro Cine Drone — Triple Camera System

Capture Hollywood-grade aerial footage with the flagship DJI Mavic 3 Pro Cine with Apple ProRes support.

#### Camera Array:
* **Hasselblad Main Camera:** 4/3 CMOS 20MP, 5.1K/50fps, D-Log M & ProRes 422 HQ
* **Medium Tele Camera:** 70mm, 1/1.3-inch CMOS, 4K/60fps
* **Tele Camera:** 166mm, 1/2-inch CMOS, 7x Optical Zoom

#### Package Inclusions:
* 3x DJI Intelligent Flight Batteries (up to 43 min flight time each)
* Battery Charging Hub + 65W Car Charger
* Full ND Filter Set (ND8/16/32/64)
* DJI RC Pro Ultra-Bright 1000-nit Screen Controller
* Hard Shell Waterproof Travel Case & 1TB Internal SSD storage""",
        "images": [
            "https://images.unsplash.com/photo-1508614589041-895b88991e3e?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1527977966376-1c8408f9f108?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1473968512647-3e447244af8f?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "cameras",
        "title": "Canon EOS R6 Mark II + RF 50mm f/1.2L USM Portrait Kit",
        "slug": "canon-eos-r6-mark-ii-rf-50mm-f12l-dhanmondi",
        "price_per_day": 2800.0,
        "security_deposit": 10000.0,
        "condition": "Excellent",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Dhanmondi",
        "avg_rating": 4.92,
        "review_count": 18,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Canon EOS R6 Mark II + Legendary Canon RF 50mm f/1.2L

The dream setup for portraits, bridal pre-shoots, low-light fashion, and cinematic YouTube productions.

#### Features:
* 24.2 MP Full-Frame CMOS Sensor with Dual Pixel CMOS AF II
* 40 fps electronic shutter burst shooting
* 6K oversampled uncropped 4K 60p video with Canon Log 3
* Legendary f/1.2 dreamlike shallow depth of field with razor-sharp center sharpness
* 2x Canon LP-E6NH batteries, 128GB high-speed SD card, Canon shoulder bag.""",
        "images": [
            "https://images.unsplash.com/photo-1512790182412-b19e6d62bc39?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "cameras",
        "title": "Blackmagic Pocket Cinema Camera 6K Pro + Sigma 18-35mm Art Lens",
        "slug": "blackmagic-bmpcc-6k-pro-sigma-18-35-art",
        "price_per_day": 3000.0,
        "security_deposit": 12000.0,
        "condition": "Excellent",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Mohakhali",
        "avg_rating": 4.91,
        "review_count": 16,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Blackmagic Pocket Cinema Camera 6K Pro (BMPCC 6K Pro)

True cinema camera with Super 35 HDR sensor, Gen 5 color science, and built-in motorized ND filters (2, 4, 6 stops).

#### Package Inclusions:
* BMPCC 6K Pro Body with Tilta Full Camera Cage
* Sigma 18-35mm f/1.8 DC HSM Art Lens (Canon EF Mount)
* Samsung T7 Shield 1TB SSD mounted with USB-C cable
* 4x NP-F570 high-capacity batteries + quad charger
* Tilta V-Mount Battery Plate & 98Wh V-Mount Battery for all-day power.""",
        "images": [
            "https://images.unsplash.com/photo-1589872766857-2110abb95a08?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1526170375885-4d8ecf77b99f?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 3: Electronics & Tech ─────────────────────────────────────────
    {
        "category_slug": "electronics",
        "title": "Apple MacBook Pro 16\" M3 Max (36GB RAM / 1TB SSD Space Black)",
        "slug": "apple-macbook-pro-16-m3-max-space-black",
        "price_per_day": 2500.0,
        "security_deposit": 15000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Gulshan 2",
        "avg_rating": 4.98,
        "review_count": 35,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Apple MacBook Pro 16\" — M3 Max Powerhouse

The pinnacle of mobile computing power for 3D artists, DaVinci Resolve colorists, Flutter/iOS mobile developers, and machine learning researchers.

#### System Specifications:
* **Chip:** Apple M3 Max with 14-core CPU and 30-core GPU
* **Unified Memory:** 36GB high-bandwidth RAM
* **Storage:** 1TB ultra-fast NVMe SSD
* **Display:** 16.2\" Liquid Retina XDR display (120Hz ProMotion, 1600 nits peak HDR)
* **Battery Health:** 100% capacity (up to 22 hours battery life)
* **Accessories:** 140W USB-C Power Adapter & MagSafe 3 braided cable, Incase neoprene sleeve.""",
        "images": [
            "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1611186871348-b1ce696e52c9?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1525547719571-a2d4ac8945e2?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "electronics",
        "title": "DJI RS 3 Pro Gimbal Stabilizer Combo with LiDAR Autofocus",
        "slug": "dji-rs3-pro-gimbal-stabilizer-combo-lidar",
        "price_per_day": 1500.0,
        "security_deposit": 6000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Banani",
        "avg_rating": 4.90,
        "review_count": 22,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### DJI RS 3 Pro Gimbal Stabilizer — Professional Production Combo

Carbon fiber motorized 3-axis gimbal capable of balancing cinema payloads up to 4.5 kg (10 lbs).

#### Includes:
* Extended carbon fiber axis arms with automated axis locks
* DJI LiDAR Range Finder (Autofocus assistant for manual lenses)
* DJI Focus Motor (2022) with gear ring belts
* RavenEye Image Transmission system for wireless phone monitoring
* Briefcase handle for easy low-angle cinematic tracking shots
* Quick release plates (Arca-Swiss / Manfrotto compatible).""",
        "images": [
            "https://images.unsplash.com/photo-1589872766857-2110abb95a08?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1527977966376-1c8408f9f108?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "electronics",
        "title": "Sony PlayStation 5 Disc Edition + 2 Controllers + 5 AAA Games",
        "slug": "sony-playstation-5-disc-edition-bundle-dhanmondi",
        "price_per_day": 1200.0,
        "security_deposit": 8000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Dhanmondi",
        "avg_rating": 4.94,
        "review_count": 48,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 15,
        "offer_title": "Gaming Weekend Special - 15% Off",
        "offer_active": True,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Sony PlayStation 5 (PS5) Disc Edition Console

Host the ultimate weekend gaming party or relax after a demanding work week.

#### Included in Bundle:
* 1x Sony PS5 Disc Edition Console (825GB ultra-fast SSD)
* 2x DualSense Wireless Controllers with haptic feedback & charging dock
* HDMI 2.1 4K 120Hz braided cable + power cable
* 5 Installed Top Games:
  1. EA Sports FC 24 (FIFA 24)
  2. God of War Ragnarök
  3. Marvel's Spider-Man 2
  4. Mortal Kombat 1
  5. Gran Turismo 7.""",
        "images": [
            "https://images.unsplash.com/photo-1606813907291-d86efa9b94db?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1607604276583-eef5d076aa5f?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "electronics",
        "title": "Meta Quest 3 VR Headset (512GB) with BoboVR M3 Pro Battery Strap",
        "slug": "meta-quest-3-vr-headset-512gb-bashundhara",
        "price_per_day": 1400.0,
        "security_deposit": 7000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Bashundhara",
        "avg_rating": 4.93,
        "review_count": 27,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Meta Quest 3 Breakthrough Mixed Reality Headset

Experience high-resolution color Passthrough mixed reality, pancake lenses with crystal clarity, and double the graphical processing power of Quest 2.

#### Package Details:
* Meta Quest 3 Headset (512GB top-tier storage version)
* BoboVR M3 Pro Ergonomic Halo Strap with magnetic hot-swappable battery
* 2x Touch Plus Controllers with lanyard grips
* Pre-loaded titles: Beat Saber, Superhot VR, Eleven Table Tennis, Resident Evil 4 VR
* Clean silicone hygiene face cover + sanitized after every booking.""",
        "images": [
            "https://images.unsplash.com/photo-1622979135225-d2ba269bc1df?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1593508512255-86ab42a8e620?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 4: Apartments & Spaces ───────────────────────────────────────
    {
        "category_slug": "apartments",
        "title": "Modern 3BHK Furnished Luxury Flat in Gulshan 2 (Diplomatic Zone)",
        "slug": "modern-3bhk-furnished-luxury-flat-gulshan-2",
        "price_per_day": 8500.0,
        "security_deposit": 20000.0,
        "condition": "Excellent",
        "delivery_option": "pickup",
        "city": "Dhaka",
        "area": "Gulshan 2",
        "avg_rating": 4.99,
        "review_count": 39,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 10,
        "offer_title": "Corporate Expat Long Stay - 10% Off",
        "offer_active": True,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 15.0,
        "description": """### Gulshan 2 Diplomatic Zone — 2,400 sq.ft Premium Residence

A tranquil, elegantly decorated 3-bedroom, 4-bathroom apartment located in the safest and most prestigious residential enclave of Dhaka.

#### Accommodation & Amenities:
* **Bedrooms:** 3 King-size beds with imported orthopedic mattresses and en-suite marble bathrooms
* **Living & Dining:** 6-person Italian dining table, 65\" Samsung QLED 4K TV with Netflix
* **Kitchen:** Fully fitted with microwave, oven, espresso machine, refrigerator, water purifier
* **Climate:** Inverter AC in all rooms, 100% full electricity backup generator
* **Security:** 24/7 building guards, CCTV surveillance, private elevator access
* **Connectivity:** 100 Mbps fiber optic Wi-Fi.""",
        "images": [
            "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1484154218962-a197022b5858?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "apartments",
        "title": "Studio Serviced Apartment with Lake View in Banani",
        "slug": "studio-serviced-apartment-lake-view-banani",
        "price_per_day": 3800.0,
        "security_deposit": 10000.0,
        "condition": "Like New",
        "delivery_option": "pickup",
        "city": "Dhaka",
        "area": "Banani",
        "avg_rating": 4.92,
        "review_count": 29,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 15.0,
        "description": """### Banani Lakefront Boutique Studio

Wake up to serene water views and morning breeze right in the center of Dhaka's most vibrant lifestyle district. Walking distance to 11th Street cafes and restaurants.

#### Amenities:
* Queen size bed with high thread count cotton linens
* Dedicated ergonomic workspace with high-speed fiber internet
* Kitchenette with induction cooker, mini-fridge, electric kettle, and cookware
* Smart TV with streaming apps
* Daily housekeeping and laundry service available upon request.""",
        "images": [
            "https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1507089947368-19c1da9775ae?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "apartments",
        "title": "Fully Equipped Soundproof Podcast & YouTube Studio",
        "slug": "soundproof-podcast-youtube-studio-dhanmondi",
        "price_per_day": 3500.0,
        "security_deposit": 8000.0,
        "condition": "Like New",
        "delivery_option": "pickup",
        "city": "Dhaka",
        "area": "Dhanmondi",
        "avg_rating": 4.97,
        "review_count": 34,
        "is_featured": True,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 20.0,
        "description": """### Professional Creator Studio — Audio & Video Production Ready

Save weeks of equipment setup. Book this acoustic studio space by the day for interview podcasts, YouTube series, voiceovers, or webinars.

#### Included Gear:
* 4x Shure SM7B Broadcast Microphones with Cloudlifters & boom arms
* RØDECaster Pro II Integrated Audio Production Studio
* 3x Sony FX30 / A7C Cinema Cameras with continuous power adapters
* Amaran 200d & 100x studio key and fill lights with softboxes
* RGB background tube lights & acoustic wall treatment
* Soundproof door and ultra-quiet air conditioning.""",
        "images": [
            "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1598488035139-bdbb2231ce04?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "apartments",
        "title": "Rooftop Garden Event & Barbecue Space in Uttara Sector 4",
        "slug": "rooftop-garden-event-bbq-space-uttara-sector-4",
        "price_per_day": 6000.0,
        "security_deposit": 12000.0,
        "condition": "Excellent",
        "delivery_option": "pickup",
        "city": "Dhaka",
        "area": "Uttara",
        "avg_rating": 4.89,
        "review_count": 21,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 10,
        "offer_title": "Party & Get-Together Special",
        "offer_active": True,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 20.0,
        "description": """### Uttara Sector 4 — 2,000 sq.ft Open Rooftop Garden

An idyllic outdoor venue for intimate birthday parties, family reunions, startup networking mixers, or barbecue evenings under fairy lights.

#### Highlights:
* Lush green potted plants and natural wooden pergola
* Commercial outdoor charcoal BBQ grill with skewers and tools
* Seating for up to 35 guests with ambient string fairy lighting
* Modern restroom and covered kitchenette prep counter
* Bluetooth PA speaker system with wireless microphones.""",
        "images": [
            "https://images.unsplash.com/photo-1519741497674-611481863552?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1533105079780-92b9be482077?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 5: Sports & Outdoor ──────────────────────────────────────────
    {
        "category_slug": "sports",
        "title": "Specialized Rockhopper Expert 29\" Mountain Bike",
        "slug": "specialized-rockhopper-expert-29-mountain-bike",
        "price_per_day": 950.0,
        "security_deposit": 4000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Gulshan 1",
        "avg_rating": 4.91,
        "review_count": 15,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": True,
        "gps_geofence_radius_km": 25.0,
        "description": """### Specialized Rockhopper Expert 29er Mountain Bike

Engineered for off-road trails and Dhaka urban exploration alike. Premium alloy frame with top-shelf components.

#### Specifications:
* **Frame:** A1 Premium Butted Alloy, internal cable routing
* **Suspension:** RockShox Judy TK with Solo Air spring and turnkey lockout
* **Drivetrain:** SRAM SX Eagle 1x12 speed with wide gear ratio
* **Brakes:** Shimano BR-MT200 hydraulic disc brakes with 180/160mm rotors
* **Wheels:** 29-inch tubeless-ready rims with Ground Control tires
* **Included:** Specialized cycling helmet, bottle cage, high-pressure pump, heavy-duty U-lock.""",
        "images": [
            "https://images.unsplash.com/photo-1485965120184-e220f721d03e?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1532298229144-0ec0c57515c7?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "sports",
        "title": "Complete 4-Person Wilderness Camping & Trekking Expedition Kit",
        "slug": "4-person-wilderness-camping-trekking-kit",
        "price_per_day": 1200.0,
        "security_deposit": 4500.0,
        "condition": "Excellent",
        "delivery_option": "both",
        "city": "Chattogram",
        "area": "Nasirabad",
        "avg_rating": 4.95,
        "review_count": 26,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 30.0,
        "description": """### 4-Person Camping Expedition Set (Bandarban / Sajek Ready)

Everything you need for trekking in Bandarban, Keokradong, or Sajek Valley without purchasing expensive gear.

#### Full Inventory:
* 1x Quechua Waterproof 4-Person Blackout Tent (Double Layer)
* 4x Compact Mummy Sleeping Bags (rated to 5°C)
* 4x Self-inflatable ground sleeping mats
* 2x High-power LED rechargeable camping lanterns (1000 lumens)
* 1x Portable butane gas cooking stove with pot/pan set
* 1x First aid safety kit & tactical water filtration bottle.""",
        "images": [
            "https://images.unsplash.com/photo-1504280390367-361c6d9f38f4?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1510312305653-8ed496efae75?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "sports",
        "title": "SS Ton Reserve Edition Players Grade English Willow Cricket Bat",
        "slug": "ss-ton-reserve-edition-english-willow-cricket-bat",
        "price_per_day": 650.0,
        "security_deposit": 2500.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Mirpur",
        "avg_rating": 4.88,
        "review_count": 17,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 20.0,
        "description": """### SS Ton Reserve Edition Grade 1 English Willow Bat

Hand-crafted Grade 1 air-dried English willow. Pre-knocked and ready for competitive corporate leagues or tournament cricket matches in Dhaka.

#### Bat Details:
* **Weight:** 2 lbs 8 oz (1140 grams) — balanced feather-light pickup
* **Grains:** 9-11 straight, even grains with zero blemishes
* **Edge:** Massive 40mm contoured edges for tremendous hitting power
* **Handle:** 12-piece Sarawak cane handle with octopus grip
* **Bonus:** Padded bat cover included.""",
        "images": [
            "https://images.unsplash.com/photo-1531415074968-036ba1b575da?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "sports",
        "title": "Aqua Marina 10'6\" Inflatable Stand Up Paddleboard (SUP) Set",
        "slug": "aqua-marina-inflatable-stand-up-paddleboard-sup",
        "price_per_day": 1500.0,
        "security_deposit": 5000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Sylhet",
        "area": "Zindabazar",
        "avg_rating": 4.96,
        "review_count": 14,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Aqua Marina Fusion 10'6\" All-Around Inflatable SUP

Explore Kaptai Lake, Ratargul Swamp Forest, or Cox's Bazar calm waters with this complete stand-up paddleboard package.

#### In the Bag:
* Aqua Marina Fusion 10'6\" Inflatable Board (Drop-stitch technology, holds up to 150 kg)
* 3-piece adjustable aluminum sports paddle
* Double action high-pressure air pump with pressure gauge (inflates in 7 mins)
* Safety coil leash & slide-in center fin
* Heavy-duty zip backpack and waterproof phone case pouch.""",
        "images": [
            "https://images.unsplash.com/photo-1544551763-46a013bb70d5?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 6: Furniture ──────────────────────────────────────────────────
    {
        "category_slug": "furniture",
        "title": "Vintage Chesterfield 3-Seater Distressed Tan Leather Sofa",
        "slug": "vintage-chesterfield-3-seater-tan-leather-sofa",
        "price_per_day": 1800.0,
        "security_deposit": 8000.0,
        "condition": "Excellent",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Gulshan 1",
        "avg_rating": 4.97,
        "review_count": 22,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Iconic Chesterfield 3-Seater Sofa in Antique Tan Leather

An exquisite centerpiece for commercial photo shoots, film productions, high-end bridal sets, or executive corporate events.

#### Craftsmanship:
* Deep hand-tufted buttoning across rolled arms and backrest
* 100% Genuine distressed top-grain cowhide leather with natural patina
* Solid mahogany hardwood internal frame and hand-turned wooden bun feet
* High-density pocket sprung seat cushions for superior comfort.""",
        "images": [
            "https://images.unsplash.com/photo-1555041469-a586c61ea9bc?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1493663284031-b7e3aefcae8e?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "furniture",
        "title": "Herman Miller Aeron Ergonomic Chair (Size B, Fully Loaded)",
        "slug": "herman-miller-aeron-ergonomic-chair-fully-loaded",
        "price_per_day": 800.0,
        "security_deposit": 4000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Banani",
        "avg_rating": 4.95,
        "review_count": 31,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 20.0,
        "description": """### Herman Miller Aeron Chair (Graphite / Size B)

The world's gold standard ergonomic office chair. Perfect for remote tech professionals working long project sprints or pop-up executive offices in Dhaka.

#### Ergonomic Adjustments:
* PostureFit SL adjustable dual-pad lumbar support
* 8Z Pellicle breathable suspension mesh (eliminates pressure points and body heat)
* Fully adjustable 3D armrests (height, depth, and pivot angle)
* Harmonic 2 Tilt with forward tilt limiter and multi-position recline lock.""",
        "images": [
            "https://images.unsplash.com/photo-1580481077195-c3a821a58875?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1505797149-43b0069ec26b?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "furniture",
        "title": "Chittagong Teak Wood 10-Seater Executive Conference Table",
        "slug": "chittagong-teak-10-seater-conference-table",
        "price_per_day": 2500.0,
        "security_deposit": 10000.0,
        "condition": "Excellent",
        "delivery_option": "delivery",
        "city": "Dhaka",
        "area": "Tejgaon",
        "avg_rating": 4.88,
        "review_count": 12,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Solid Chittagong Teak 10-Seater Meeting & Boardroom Table

Impress visiting international partners or host pivotal stakeholder board meetings with this majestic handcrafted solid teak table.

#### Dimensions & Specifications:
* **Length:** 10 feet (305 cm) | **Width:** 4 feet (122 cm)
* **Wood:** 100% Seasoned Chittagong Segun (Teak) with rich natural grain
* **Finish:** Matte polyurethane heat and moisture-resistant lacquer
* **Cable Management:** Built-in dual brushed aluminum pop-up power/HDMI grommets.""",
        "images": [
            "https://images.unsplash.com/photo-1577140917170-285929fb55b7?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1497366216548-37526070297c?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 7: Fashion ────────────────────────────────────────────────────
    {
        "category_slug": "fashion",
        "title": "Handcrafted Bridal Zardosi Silk Lehenga (Emerald Green & Gold)",
        "slug": "bridal-zardosi-silk-lehenga-emerald-green-gold",
        "price_per_day": 3500.0,
        "security_deposit": 12000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Dhanmondi",
        "avg_rating": 4.98,
        "review_count": 27,
        "is_featured": True,
        "is_trending": True,
        "discount_percentage": 10,
        "offer_title": "Wedding Season Special - 10% Off",
        "offer_active": True,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 25.0,
        "description": """### Designer Bridal Zardosi Silk Lehenga — Emerald & Gold

Dazzle on your Holud, Mehendi, or Wedding reception without spending lakhs on an outfit you'll only wear once.

#### Detailed Workmanship:
* Pure raw Banarasi silk skirt with comprehensive hand Zardosi, dabka, and pearl embroidery
* Flattering sweetheart neck padded designer blouse (fits bust 34-38 with generous margin)
* Dual Dupattas: Lightweight net head dupatta and embroidered velvet shoulder drape
* Dry-cleaned, sanitized, and stored in a specialized moisture-proof garment box.""",
        "images": [
            "https://images.unsplash.com/photo-1610030469983-98e550d6193c?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1583391733956-3750e0ff4e8b?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "fashion",
        "title": "Raymond Made-to-Measure 3-Piece Tuxedo (Midnight Navy, Size 38-40)",
        "slug": "raymond-3-piece-tuxedo-midnight-navy",
        "price_per_day": 1800.0,
        "security_deposit": 6000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Gulshan 2",
        "avg_rating": 4.92,
        "review_count": 19,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 20.0,
        "description": """### Raymond Pure Italian Wool 3-Piece Tuxedo Suit

The quintessential formal attire for corporate galas, groom wear, awards ceremonies, and embassy receptions.

#### Ensemble Components:
* Shawl-lapel dinner jacket in Midnight Navy with black silk satin trim
* Tailored matching vest with adjustable back buckle
* Flat-front trousers with satin side piping (waist 32-34)
* Included: Black silk bow tie, matching pocket square, and wooden hanger travel bag.""",
        "images": [
            "https://images.unsplash.com/photo-1594938298603-c8148c4dae35?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1507679799987-c73779587ccf?auto=format&fit=crop&w=1200&q=80",
        ],
    },

    # ── Category 8: Books & Education ──────────────────────────────────────────
    {
        "category_slug": "books",
        "title": "Complete CFA Exam Prep Curriculum & SchweserNotes Bundle (Level I & II)",
        "slug": "cfa-exam-prep-curriculum-schwesernotes-bundle",
        "price_per_day": 120.0,
        "security_deposit": 2000.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Dhanmondi",
        "avg_rating": 4.94,
        "review_count": 18,
        "is_featured": False,
        "is_trending": False,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 20.0,
        "description": """### Complete Chartered Financial Analyst (CFA) Study Package

Don't spend ৳40,000+ purchasing physical prep sets. Rent the complete curriculum for your intensive study semester.

#### What You Get:
* 5-Volume Kaplan SchweserNotes (Corporate Issuers, Fixed Income, Derivatives, Equity, Portfolio)
* 2x Full-length Mock Exam Practice Workbooks
* QuickSheet formula companion card
* Clean, non-annotated pages ready for your study sprint.""",
        "images": [
            "https://images.unsplash.com/photo-1497633762265-9d179a990aa6?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1457369804613-52c61a468e7d?auto=format&fit=crop&w=1200&q=80",
        ],
    },
    {
        "category_slug": "books",
        "title": "Collector's First Edition Illustrated Harry Potter & Middle-Earth Box Set",
        "slug": "collectors-illustrated-harry-potter-middle-earth-boxset",
        "price_per_day": 200.0,
        "security_deposit": 2500.0,
        "condition": "Like New",
        "delivery_option": "both",
        "city": "Dhaka",
        "area": "Uttara",
        "avg_rating": 4.98,
        "review_count": 22,
        "is_featured": False,
        "is_trending": True,
        "discount_percentage": 0,
        "offer_title": None,
        "offer_active": False,
        "gps_tracking_enabled": False,
        "gps_geofence_radius_km": 20.0,
        "description": """### Deluxe Illustrated Hardcover Fantasy Literature Collection

Breathtaking full-color illustrated hardcover editions by Jim Kay and Alan Lee. Perfect for book clubs, photo shoots, or a cozy holiday reading retreat.

#### Set Contents:
* Harry Potter Books 1-4 Deluxe Jim Kay Illustrated Edition
* The Lord of the Rings & The Hobbit Illustrated Hardcover Edition with fold-out maps
* Ribbon bookmarks and custom protective slipcases.""",
        "images": [
            "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?auto=format&fit=crop&w=1200&q=80",
            "https://images.unsplash.com/photo-1512820790803-83ca734da794?auto=format&fit=crop&w=1200&q=80",
        ],
    },
]


async def seed_products():
    async with AsyncSessionLocal() as session:
        # 1. Fetch user
        res = await session.execute(select(User).where(User.email.ilike("mahfuzOwner@gmail.com")))
        user = res.scalar_one_or_none()
        if not user:
            print("ERROR: User mahfuzOwner@gmail.com not found!")
            return

        print(f"Seeding items for Owner: {user.full_name} ({user.email}) [ID: {user.id}]")

        # 2. Fetch categories map
        cats_res = await session.execute(select(Category))
        cats = cats_res.scalars().all()
        cat_map = {c.slug.lower(): c.id for c in cats}
        print(f"Loaded {len(cat_map)} categories: {list(cat_map.keys())}")

        created_count = 0

        for item_data in ITEMS_DATA:
            cat_id = cat_map.get(item_data["category_slug"].lower())
            if not cat_id:
                print(f"Warning: Category slug {item_data['category_slug']} not found, skipping...")
                continue

            # Ensure unique slug
            base_slug = item_data["slug"]
            unique_slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"

            # Resolve coordinates
            lat, lng = resolve_coordinates(city=item_data["city"], area=item_data["area"])

            # Generate tracker ID if GPS enabled
            tracker_id = None
            if item_data.get("gps_tracking_enabled"):
                tracker_id = f"TRK-{uuid.uuid4().hex[:8].upper()}"

            product = Product(
                owner_id=user.id,
                category_id=cat_id,
                title=item_data["title"],
                slug=unique_slug,
                description=item_data["description"].strip(),
                price_per_day=Decimal(str(item_data["price_per_day"])),
                security_deposit=Decimal(str(item_data["security_deposit"])),
                condition=item_data["condition"],
                delivery_option=item_data["delivery_option"],
                status="APPROVED",
                is_active=True,
                view_count=item_data.get("review_count", 10) * 8 + 42,
                city=item_data["city"],
                area=item_data["area"],
                avg_rating=Decimal(str(item_data["avg_rating"])),
                review_count=item_data["review_count"],
                is_featured=item_data.get("is_featured", False),
                is_trending=item_data.get("is_trending", False),
                discount_percentage=item_data.get("discount_percentage", 0),
                offer_title=item_data.get("offer_title"),
                offer_active=item_data.get("offer_active", False),
                gps_tracking_enabled=item_data.get("gps_tracking_enabled", False),
                gps_tracker_id=tracker_id,
                gps_home_lat=Decimal(str(round(lat, 6))) if lat else None,
                gps_home_lng=Decimal(str(round(lng, 6))) if lng else None,
                gps_geofence_radius_km=Decimal(str(item_data.get("gps_geofence_radius_km", 25.0))),
            )

            session.add(product)
            await session.flush()  # Flush to get product.id

            # Add images
            for idx, img_url in enumerate(item_data["images"]):
                img = ProductImage(
                    product_id=product.id,
                    url=img_url,
                    sort_order=idx,
                    is_primary=(idx == 0),
                )
                session.add(img)

            created_count += 1
            gps_marker = " [GPS Active]" if item_data.get("gps_tracking_enabled") else ""
            print(f"  + Added: '{product.title}' (৳{product.price_per_day}/day){gps_marker}")

        await session.commit()
        print(f"\nSUCCESS! Created {created_count} items for {user.email}.")


if __name__ == "__main__":
    asyncio.run(seed_products())
