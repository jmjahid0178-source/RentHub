import React from "react";
import {
  Sparkles,
  ShieldCheck,
  Award,
  Tag,
  Wind,
  Check,
  CheckCircle2,
  Settings,
  Fuel,
  Users,
  Wifi,
  Shield,
  Camera,
  Satellite,
  Video,
  Battery,
  Layers,
  Eye,
  Move3d,
  Cpu,
  Zap,
  Home,
  Utensils,
  Trophy,
  Feather,
  Package,
  Box,
  BookOpen,
  Book,
  Shirt,
  Scissors,
} from "lucide-react";

export interface HighlightItem {
  label: string;
  icon: React.ReactNode;
  keywords?: string[];
}

export type CategoryKey =
  | "fashion"
  | "vehicles"
  | "cameras"
  | "electronics"
  | "apartments"
  | "sports"
  | "furniture"
  | "books"
  | "general";

export const CATEGORY_HIGHLIGHT_PRESETS: Record<CategoryKey, HighlightItem[]> = {
  fashion: [
    { label: "Dry Cleaned", icon: <Sparkles size={14} />, keywords: ["dry clean", "dry-cleaned", "wash", "fresh", "clean"] },
    { label: "Premium Fabric", icon: <Tag size={14} />, keywords: ["silk", "fabric", "cotton", "velvet", "wool", "material", "pure raw", "banarasi", "chiffon"] },
    { label: "Designer Wear", icon: <Award size={14} />, keywords: ["designer", "zardosi", "bridal", "handcrafted", "boutique", "couture", "tuxedo", "lehenga", "suit", "raymond"] },
    { label: "Hand Embroidered", icon: <Scissors size={14} />, keywords: ["embroider", "zari", "thread", "embroidery", "dabka", "pearl", "sequin"] },
    { label: "Sanitized & Sealed", icon: <ShieldCheck size={14} />, keywords: ["sanitize", "hygiene", "sterile", "sealed", "box", "moisture-proof"] },
    { label: "True to Size Fit", icon: <CheckCircle2 size={14} />, keywords: ["size", "fit", "fitting", "tailored", "measure", "margin"] },
    { label: "Wrinkle Free", icon: <Shirt size={14} />, keywords: ["wrinkle", "ironed", "crease", "pressed", "steamed"] },
    { label: "Breathable Comfort", icon: <Wind size={14} />, keywords: ["breathable", "lightweight", "comfort", "soft", "lining"] },
  ],
  vehicles: [
    { label: "Automatic", icon: <Settings size={14} />, keywords: ["automatic", "auto transmission", "at"] },
    { label: "Fuel Efficient", icon: <Fuel size={14} />, keywords: ["fuel", "mileage", "octane", "hybrid", "efficient", "km/l", "vvt-i"] },
    { label: "Air Conditioned", icon: <Wind size={14} />, keywords: ["ac", "air condition", "climate", "dual-zone"] },
    { label: "Bluetooth Audio", icon: <Wifi size={14} />, keywords: ["bluetooth", "audio", "sound", "carplay", "android auto", "speakers"] },
    { label: "Well Maintained", icon: <Check size={14} />, keywords: ["maintained", "serviced", "pristine", "clean", "inspected"] },
    { label: "GPS Protected", icon: <Satellite size={14} />, keywords: ["gps", "tracker", "tracking", "geofence", "satellite"] },
    { label: "Reverse Camera", icon: <Camera size={14} />, keywords: ["camera", "reverse", "parking sensor", "360-degree"] },
    { label: "ABS Braking", icon: <Shield size={14} />, keywords: ["abs", "brake", "disc", "safety", "traction"] },
    { label: "Spacious Seating", icon: <Users size={14} />, keywords: ["5 seats", "7 seats", "seat", "passenger", "cabin", "leather"] },
  ],
  cameras: [
    { label: "4K / 6K Video", icon: <Video size={14} />, keywords: ["4k", "6k", "8k", "video", "prores", "fps", "cinema", "bmpcc", "raw"] },
    { label: "Full-Frame Sensor", icon: <Camera size={14} />, keywords: ["full-frame", "full frame", "sensor", "cmos", "megapixel", "mp", "33mp"] },
    { label: "Image Stabilization", icon: <Move3d size={14} />, keywords: ["stabilization", "ibis", "gimbal", "steady", "stabilizer"] },
    { label: "Batteries Included", icon: <Battery size={14} />, keywords: ["battery", "batteries", "charger", "power", "np-f", "v-mount"] },
    { label: "Fast Autofocus", icon: <Eye size={14} />, keywords: ["autofocus", "af", "eye af", "focus", "tracking", "dual pixel"] },
    { label: "High-Speed Memory Card", icon: <Layers size={14} />, keywords: ["sd card", "card", "ssd", "storage", "sandisk", "v90", "128gb"] },
    { label: "Weather Sealed", icon: <Shield size={14} />, keywords: ["weather", "sealed", "dustproof", "waterproof", "magnesium"] },
    { label: "Clean Optics & Sensor", icon: <Sparkles size={14} />, keywords: ["lens", "clean", "scratch-free", "filter", "glass", "g master"] },
  ],
  electronics: [
    { label: "High Performance", icon: <Cpu size={14} />, keywords: ["m3", "cpu", "gpu", "intel", "amd", "performance", "fast", "processor", "ram", "max", "36gb"] },
    { label: "Fast Charging", icon: <Zap size={14} />, keywords: ["charge", "charging", "watt", "140w", "quick", "power adapter"] },
    { label: "Long Battery Life", icon: <Battery size={14} />, keywords: ["battery", "hours", "battery health", "all-day", "100%"] },
    { label: "Original Charger", icon: <Zap size={14} />, keywords: ["charger", "cable", "adapter", "power", "magsafe"] },
    { label: "Wi-Fi & Bluetooth", icon: <Wifi size={14} />, keywords: ["wifi", "wi-fi", "bluetooth", "wireless"] },
    { label: "Ultra-Fast SSD", icon: <Layers size={14} />, keywords: ["ssd", "nvme", "storage", "1tb", "512gb", "256gb"] },
    { label: "Retina / 4K Display", icon: <Eye size={14} />, keywords: ["display", "retina", "screen", "oled", "120hz", "hz", "xdr", "liquid"] },
    { label: "Sanitized & Tested", icon: <ShieldCheck size={14} />, keywords: ["clean", "sanitized", "mint", "tested", "hygiene"] },
  ],
  apartments: [
    { label: "Fully Furnished", icon: <Home size={14} />, keywords: ["furnished", "sofa", "bed", "furniture", "king-size", "luxury"] },
    { label: "High-Speed Wi-Fi", icon: <Wifi size={14} />, keywords: ["wifi", "wi-fi", "internet", "fiber", "100 mbps"] },
    { label: "Full Generator Backup", icon: <Zap size={14} />, keywords: ["generator", "backup", "electricity", "ips", "100% backup", "uninterrupted"] },
    { label: "24/7 Security & CCTV", icon: <Shield size={14} />, keywords: ["security", "guard", "cctv", "safe", "diplomatic", "surveillance"] },
    { label: "Air Conditioned", icon: <Wind size={14} />, keywords: ["ac", "air condition", "inverter", "climate"] },
    { label: "Equipped Kitchen", icon: <Utensils size={14} />, keywords: ["kitchen", "microwave", "refrigerator", "oven", "stove", "cookware", "espresso"] },
    { label: "Balcony / Scenic View", icon: <Eye size={14} />, keywords: ["lake", "view", "balcony", "terrace", "rooftop", "garden"] },
    { label: "Elevator / Lift Access", icon: <Layers size={14} />, keywords: ["lift", "elevator", "parking", "garage"] },
  ],
  sports: [
    { label: "Professional Grade", icon: <Trophy size={14} />, keywords: ["professional", "pro", "grade", "tournament", "league", "players", "reserve"] },
    { label: "Weatherproof Build", icon: <ShieldCheck size={14} />, keywords: ["waterproof", "weatherproof", "rain", "tent", "outdoor", "inflatable", "drop-stitch"] },
    { label: "Safety Certified", icon: <Shield size={14} />, keywords: ["helmet", "safety", "certified", "leash", "lock", "u-lock", "first aid"] },
    { label: "Lightweight Material", icon: <Feather size={14} />, keywords: ["alloy", "carbon", "lightweight", "weight", "grams", "butted", "sram"] },
    { label: "Ergonomic Grip", icon: <CheckCircle2 size={14} />, keywords: ["grip", "handle", "ergonomic", "balance", "cane", "sarawak"] },
    { label: "Complete Accessories Kit", icon: <Package size={14} />, keywords: ["included", "kit", "bag", "pump", "case", "accessories", "paddle"] },
  ],
  furniture: [
    { label: "Solid Hardwood", icon: <Box size={14} />, keywords: ["wood", "teak", "segun", "mahogany", "hardwood", "solid"] },
    { label: "Ergonomic Support", icon: <CheckCircle2 size={14} />, keywords: ["ergonomic", "posture", "lumbar", "mesh", "aeron", "pellicle"] },
    { label: "Genuine Leather", icon: <Award size={14} />, keywords: ["leather", "upholstery", "chesterfield", "tufted", "cowhide"] },
    { label: "Stain & Heat Resistant", icon: <Shield size={14} />, keywords: ["finish", "lacquer", "stain", "heat", "scratch", "polyurethane"] },
    { label: "Pre-Assembled", icon: <Package size={14} />, keywords: ["assembled", "setup", "ready"] },
    { label: "Heavy Duty Build", icon: <Layers size={14} />, keywords: ["heavy duty", "sturdy", "commercial", "10-seater", "conference"] },
  ],
  books: [
    { label: "Pristine Unmarked Pages", icon: <BookOpen size={14} />, keywords: ["pages", "clean", "unmarked", "non-annotated", "highlight"] },
    { label: "Hardcover Collector Edition", icon: <Book size={14} />, keywords: ["hardcover", "deluxe", "collector", "slipcase", "illustrated"] },
    { label: "Complete Study Set", icon: <CheckCircle2 size={14} />, keywords: ["complete", "bundle", "set", "volumes", "curriculum", "schweser"] },
    { label: "Exam Ready", icon: <Award size={14} />, keywords: ["exam", "prep", "mock", "practice", "formula"] },
    { label: "Protective Packaging", icon: <Package size={14} />, keywords: ["box", "case", "protective", "cover", "slipcase"] },
  ],
  general: [
    { label: "Verified Listing", icon: <ShieldCheck size={14} />, keywords: ["verified", "authentic"] },
    { label: "Pristine Condition", icon: <Sparkles size={14} />, keywords: ["clean", "mint", "excellent"] },
    { label: "Carefully Inspected", icon: <CheckCircle2 size={14} />, keywords: ["inspected", "checked"] },
    { label: "Original Accessories", icon: <Package size={14} />, keywords: ["original", "accessories", "box"] },
    { label: "Ready to Rent", icon: <Check size={14} />, keywords: ["ready", "available"] },
    { label: "Support Included", icon: <Shield size={14} />, keywords: ["support", "guarantee"] },
  ],
};

/**
 * Identify canonical category key from slug, name, or title text.
 */
export function resolveCategoryKey(
  categorySlug?: string,
  categoryName?: string,
  title?: string
): CategoryKey {
  const text = `${categorySlug || ""} ${categoryName || ""} ${title || ""}`.toLowerCase();

  if (
    text.includes("fash") ||
    text.includes("cloth") ||
    text.includes("wear") ||
    text.includes("dress") ||
    text.includes("lehenga") ||
    text.includes("tuxedo") ||
    text.includes("saree") ||
    text.includes("suit") ||
    text.includes("panjabi") ||
    text.includes("sherwani")
  ) {
    return "fashion";
  }

  if (
    text.includes("cam") ||
    text.includes("photo") ||
    text.includes("drone") ||
    text.includes("lens") ||
    text.includes("gimbal") ||
    text.includes("bmpcc") ||
    text.includes("sony a7") ||
    text.includes("canon")
  ) {
    return "cameras";
  }

  if (
    text.includes("elect") ||
    text.includes("laptop") ||
    text.includes("phone") ||
    text.includes("tech") ||
    text.includes("macbook") ||
    text.includes("ps5") ||
    text.includes("vr") ||
    text.includes("console") ||
    text.includes("quest")
  ) {
    return "electronics";
  }

  if (
    text.includes("apart") ||
    text.includes("flat") ||
    text.includes("room") ||
    text.includes("house") ||
    text.includes("studio") ||
    text.includes("space") ||
    text.includes("rooftop") ||
    text.includes("venue")
  ) {
    return "apartments";
  }

  if (
    text.includes("sport") ||
    text.includes("outdoor") ||
    text.includes("camp") ||
    text.includes("cycle") ||
    text.includes("bike") ||
    text.includes("cricket") ||
    text.includes("paddle") ||
    text.includes("trek")
  ) {
    return "sports";
  }

  if (
    text.includes("furn") ||
    text.includes("chair") ||
    text.includes("table") ||
    text.includes("sofa") ||
    text.includes("desk") ||
    text.includes("seating")
  ) {
    return "furniture";
  }

  if (
    text.includes("book") ||
    text.includes("novel") ||
    text.includes("prep") ||
    text.includes("exam") ||
    text.includes("study") ||
    text.includes("curriculum") ||
    text.includes("cfa")
  ) {
    return "books";
  }

  if (
    text.includes("vehic") ||
    text.includes("car") ||
    text.includes("motor") ||
    text.includes("sedan") ||
    text.includes("suv") ||
    text.includes("premio") ||
    text.includes("scooter") ||
    text.includes("truck")
  ) {
    return "vehicles";
  }

  return "general";
}

/**
 * Return tailored highlights for a product dynamically based on:
 * 1. Explicit owner-defined highlights in the description (e.g. `### Key Highlights` or bullet list)
 * 2. Semantic keywords found inside the description
 * 3. Fallback to appropriate category defaults (never car features for non-vehicles!)
 */
export function getDynamicHighlights(
  description: string = "",
  categorySlug?: string,
  categoryName?: string,
  title?: string
): HighlightItem[] {
  const catKey = resolveCategoryKey(categorySlug, categoryName, title);
  const categoryPresets = CATEGORY_HIGHLIGHT_PRESETS[catKey] || CATEGORY_HIGHLIGHT_PRESETS.general;

  // 1. Check for explicit `### Key Highlights` or `### Highlights` markdown section
  const customSectionMatch = description.match(
    /(?:### Key Highlights|### Highlights|### Features|Key Highlights:)([\s\S]*?)(?:\n###|$)/i
  );
  if (customSectionMatch && customSectionMatch[1]) {
    const lines = customSectionMatch[1]
      .split("\n")
      .map((l) => l.replace(/^[\s*•\-]+/, "").trim())
      .filter((l) => l.length > 2 && l.length < 50);

    if (lines.length > 0) {
      return lines.slice(0, 8).map((label) => {
        // Find matching icon from presets if available
        const matchedPreset = categoryPresets.find(
          (p) => p.label.toLowerCase() === label.toLowerCase() || label.toLowerCase().includes(p.label.toLowerCase())
        );
        return {
          label,
          icon: matchedPreset ? matchedPreset.icon : <CheckCircle2 size={14} />,
        };
      });
    }
  }

  // 2. Semantic matching from description text against category presets
  const descLower = description.toLowerCase();
  const matched = categoryPresets.filter((item) => {
    // Check if label matches directly
    if (descLower.includes(item.label.toLowerCase())) return true;
    // Check if any keyword matches
    if (item.keywords && item.keywords.some((kw) => descLower.includes(kw.toLowerCase()))) {
      return true;
    }
    return false;
  });

  // 3. If at least 3 matched, combine with category defaults to make a rich 6-item highlight strip
  const seen = new Set(matched.map((m) => m.label));
  const result = [...matched];

  for (const preset of categoryPresets) {
    if (result.length >= 6) break;
    if (!seen.has(preset.label)) {
      result.push(preset);
      seen.add(preset.label);
    }
  }

  return result.slice(0, 6);
}

/**
 * Return the full suite of features for the "Features" tab on product detail page.
 */
export function getCategoryFeatures(
  categorySlug?: string,
  categoryName?: string,
  title?: string
): HighlightItem[] {
  const catKey = resolveCategoryKey(categorySlug, categoryName, title);
  return CATEGORY_HIGHLIGHT_PRESETS[catKey] || CATEGORY_HIGHLIGHT_PRESETS.general;
}

/**
 * Return a category-appropriate default customer request message
 * when a customer hasn't provided a specific note.
 */
export function getCategoryBookingMessage(
  categorySlug?: string,
  categoryName?: string,
  title?: string
): string {
  const catKey = resolveCategoryKey(categorySlug, categoryName, title);

  switch (catKey) {
    case "fashion":
      return "Hi, I would love to rent this outfit for an upcoming wedding / event. Please let me know if it's available for these dates and ready for pickup.";
    case "cameras":
      return "Hi, I need this camera equipment for an upcoming photo/video shoot. Please let me know if it's available on these dates with all listed accessories.";
    case "electronics":
      return "Hi, I need this device for an upcoming work project / gaming session. Please let me know if it's available on these dates in good working condition.";
    case "apartments":
      return "Hi, looking to book this space for a comfortable stay during these dates. Please confirm availability and check-in details.";
    case "sports":
      return "Hi, I'd like to rent this gear for an upcoming match / outdoor activity. Please let me know if it's available on these dates.";
    case "furniture":
      return "Hi, I'm interested in renting this furniture for my home / office setup. Please let me know if it's available on these dates.";
    case "books":
      return "Hi, I need this study material / book for exam preparation. Please confirm if it's available on these dates.";
    case "vehicles":
      return "Hi, I need this vehicle for a personal / business trip. Please let me know if it's available on these dates.";
    default:
      return "Hi, I am interested in renting this item. Please let me know if it is available on these dates.";
  }
}

/**
 * Return a category-tailored placeholder for the customer note textarea during booking.
 */
export function getCategoryBookingPlaceholder(
  categorySlug?: string,
  categoryName?: string,
  title?: string
): string {
  const catKey = resolveCategoryKey(categorySlug, categoryName, title);

  switch (catKey) {
    case "fashion":
      return "e.g. Wedding/event date, preferred fitting time, or size details...";
    case "cameras":
      return "e.g. Photo/video project details, specific lens preference, or pickup time...";
    case "electronics":
      return "e.g. Work/project needs, software requirements, or pickup timing...";
    case "apartments":
      return "e.g. Number of guests, expected check-in time, or special requests...";
    case "sports":
      return "e.g. Match/tournament date, pickup schedule, or gear sizing...";
    case "furniture":
      return "e.g. Delivery location details, setup preferences, or timing...";
    case "books":
      return "e.g. Exam/study dates, edition requirements, or pickup timing...";
    case "vehicles":
      return "e.g. Destination, pickup timing, or special trip requests...";
    default:
      return "Add an optional message or special instructions for the owner...";
  }
}

/**
 * Extract or generate a realistic, category-accurate customer message for owner booking review.
 */
export function getCustomerMessage(booking: any): string {
  if (!booking) return "";

  // 1. If bargain_notes exists and contains customer pitch
  if (booking.bargain_notes && typeof booking.bargain_notes === "string" && booking.bargain_notes.trim()) {
    const cleanBargain = booking.bargain_notes.split("|")[0].trim();
    if (cleanBargain && !cleanBargain.startsWith("(") && !cleanBargain.toLowerCase().startsWith("coupon")) {
      return cleanBargain;
    }
  }

  // 2. If booking.notes exists and is a genuine customer note (not system coupon or escrow log)
  if (booking.notes && typeof booking.notes === "string" && booking.notes.trim()) {
    // If notes has "|", extract customer message part
    const parts = booking.notes.split("|").map((p: string) => p.trim());
    const candidate = parts.find((p: string) => {
      const lower = p.toLowerCase();
      return (
        !lower.startsWith("coupon ") &&
        !lower.startsWith("paid via escrow") &&
        !lower.startsWith("rhbc-") &&
        !lower.startsWith("#rhbc-") &&
        !lower.includes("admin initiated refund") &&
        !lower.includes("cancelled by customer")
      );
    });

    if (candidate && candidate.length > 0) {
      return candidate;
    }
  }

  // 3. Fallback to category-appropriate customer request message
  const catSlug = booking.product?.category?.slug || booking.product?.category_slug;
  const catName = booking.product?.category?.name || booking.product?.category;
  const title = booking.product?.title || "";

  return getCategoryBookingMessage(catSlug, catName, title);
}
