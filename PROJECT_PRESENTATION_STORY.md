# RentHub — Project Presentation Story & Demo Script

---

## 1. Opening Story: The Problem We Solve

Imagine **Rafi**, a university student and freelance filmmaker in Dhaka. Next weekend, he needs a mirrorless camera and a MacBook Pro for a 3-day client shoot. Buying both costs over **৳2,50,000**—far too expensive for a short project. He checks Facebook Marketplace and local groups, finds someone offering a camera, and messages them—only to face **zero price transparency**, **no clear deposit rules**, and **no proof that the account isn't a scam**.

Now imagine **Nadia**, a working professional who owns a DSLR camera, a motorbike, and spare photography gear sitting unused in her closet 25 days a month. She would love to earn **extra monthly income** by renting them out—but she hesitates for one huge reason: ***"How can I trust a stranger online with my ৳1,50,000 camera?"***

### Why Existing Solutions Fail
- **Buying everything** wastes money on items used only a few days a year.
- **Informal social-media renting** has **no identity verification**, **no structured booking/deposit workflow**, **no price negotiation tracking**, and **no admin dispute resolution**.

### Our Solution: **RentHub**
**RentHub** is a trust-first peer-to-peer rental marketplace built for Bangladesh where **renters** get affordable access to high-value items (cameras, vehicles, laptops, outfits) and **owners** earn safely—backed by **5-step Bangladesh NID + live anti-spoof video verification**, **admin-reviewed approvals**, **structured bookings with bargaining**, and **real-time communication**.

---

## 2. Full Presentation Workflow (Live Demo Script: Login → Core Features)

> **Demo Tip:** Keep two browser profiles ready—one for a **Customer / Owner** and one for the **Admin**—so you can switch cleanly during the live demo.

---

### Scene 1: Onboarding & Authentication (`/register`, `/login`)
1. Open **`/register`** or **`/login`**.
2. Show the dual account options: **Renter (Customer)** and **Asset Owner (Lister)**, plus two ways to join:
   - Standard Email & Password registration
   - **One-click Google Sign-In (`Continue with Google`)** backed by server-side Google token verification.
3. Log in with a new Google account and land on **`/dashboard`**.
4. **Key Talking Point:** Notice that even after signing in with Google, the user immediately sees an **"Identity Verification Required"** banner—**no one is automatically verified** just by having an email or Google account.

---

### Scene 2: 5-Step Bangladesh NID & Live Selfie Verification (`/verify-identity`)
Click **Verify Identity Now** from the dashboard banner (or try checking out from `/cart` to show the verification gate). Walk through all 5 steps:

1. **Step 1 — Consent (`/verify-identity/consent`):**
   - User reviews what data is collected (NID front/back + silent live video) and explicitly consents.
2. **Step 2 — Free Email OTP Verification (`/verify-identity/email`):**
   - User clicks **Send Verification Code**, receives a 6-digit OTP in their Gmail inbox, and verifies it. *(NID upload stays locked until Step 2 passes.)*
3. **Step 3 — NID Front & Back Upload (`/verify-identity/document`):**
   - Upload front and back photos (supports JPEG, PNG, WebP, and **iPhone HEIC**, plus client-side **Rotate 90°**).
   - Photos save privately right away and return a `draft_id`, launching background **Bangla + English Tesseract OCR** without blocking the browser.
4. **Step 4 — Recheck & Correct Details (`/verify-identity/review-info`):**
   - Shows front and back card images side-by-side next to editable fields (**English & Bangla Name, NID Number, Date of Birth, Father/Mother Name, Address, Blood Group**).
   - Original OCR output is preserved separately from user corrections so admins can audit both.
5. **Step 5 — Guided Live Selfie Video (`/verify-identity/selfie`):**
   - Backend issues a fresh, expiring randomized challenge (e.g., **blink** + **turn left/right** in random order).
   - User records one continuous silent clip; backend facial landmarks verify it is a **real live person** (a static photo held to the camera fails).
   - Submission moves status to **Pending Review** (`MANUAL_REVIEW`)—never auto-approved.

---

### Scene 3: Admin Review & Privacy-First Rejection (`/admin/identity-verifications`)
Switch to the **Admin** browser window:
1. Open **`/admin/identity-verifications`** and select the pending submission.
2. Show the admin evidence panel:
   - NID front & back images
   - Original OCR values vs. user-confirmed edits
   - Playable private selfie video beside the NID portrait
3. Explain both admin outcomes:
   - **Approve:** Unlocks rental bookings and displays the **Identity Verified** badge across the user's profile, navbar, and listings.
   - **Reject with Reason:** Immediately **purges** all submitted NID images, extracted info, and selfie video from the database & private storage, sends an email with the reason, and pops up a **Try Verification Again** alert on the user's dashboard restarting from Step 1 (Consent).

---

### Scene 4: Marketplace Discovery & Owner Listing (`/dashboard`, `/search`, `/nearby`, `/products/new`)
1. **Renter Discovery:**
   - Show the **Customer Dashboard** (`/dashboard`): hero offer banners, category grid, Bangladesh city explorer, trending & recommended items, and live search (`/search`).
   - Show **`/nearby`** for location-based browsing and **`/wishlist`** for saving items.
2. **Owner Listing Creation:**
   - Switch to **Owner Mode** in the sidebar and open **`/products/new`**.
   - Add item title, category, city/area, daily rate, security deposit, condition, and photos—publishing a live rental listing in seconds.

---

### Scene 5: Cart, Price Bargaining & Booking Lifecycle (`/products/[slug]`, `/cart`, `/owner/bookings`, `/bookings`)
1. **Product Detail & Cart (`/products/[slug]`, `/cart`):**
   - Renter selects rental dates, delivery option, applies a promo code, or proposes a **Bargain Offer** (`offered_daily_rate`), and submits the booking request.
   - RentHub automatically calculates subtotal, days, platform service fee, delivery fee, and security deposit.
2. **Owner Approval & Calendar (`/owner/bookings`, `/calendar`):**
   - Owner reviews the incoming request (including any bargain price), accepts or rejects it, and views upcoming bookings on **`/calendar`**.

---

### Scene 6: Real-Time Chat, Earnings, AI Offer Studio & Admin Control
Close the demo by highlighting the supporting operational features:
- **Booking Chat & Notifications (`/messages`, `/notifications`):** Real-time WebSocket-powered messaging between renter and owner plus instant booking/verification alerts.
- **Owner Financials (`/earnings`, `/payouts`):** Tracks gross/net revenue, platform commission deductions, and payout withdrawal requests.
- **AI Offer Studio (`/admin/offer-studio`, `/offers`):** Admins generate promotional campaign banners and discount rules that go live on the storefront.
- **Admin Governance (`/admin/users`, `/admin/reports`, `/admin/cms`, `/admin/settings`):** Full User 360 inspection, revenue/category analytics, CMS management, audit logs, backups, and **Platform Maintenance Mode**.

---

## 3. Closing Summary (30-Second Wrap-Up)

1. **Solves a Real Local Problem:** Unlocks affordable access for renters and passive income for owners in Bangladesh.
2. **Built on Real Trust & Privacy:** Every user completes Consent → Email OTP → Bilingual NID OCR → Live Anti-Spoof Video → Manual Admin Review, with automatic data purge on rejection.
3. **Complete End-to-End Platform:** Covers discovery, bargaining, bookings, chat, payouts, AI promotions, and full admin governance in one cohesive web app.
