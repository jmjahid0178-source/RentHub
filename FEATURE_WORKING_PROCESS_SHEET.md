# RentHub — Complete Feature Working Process Sheet

This document describes every feature in RentHub: **what it does** and **how it works end-to-end** across the Next.js frontend and FastAPI backend.

---

## 1. Authentication, Accounts & Role Access

### 1.1 Email & Password Registration + Login
- **What it does:** Lets users create a `customer` (Renter) or `owner` (Asset Owner / Lister) account, sign in with email/password, refresh JWT sessions silently, reset forgotten passwords, and sign out.
- **How it works:**
  1. **Registration (`/register` → `POST /api/v1/auth/register`):** Validates email format, password strength, and role (`customer` or `owner`), checks email uniqueness case-insensitively (`UserRepository.get_by_email`), hashes the password with bcrypt, creates the `User` with `identity_verification_status="NOT_STARTED"`, assigns the selected role, and dispatches a verification/welcome email via `EmailService`.
  2. **Login (`/login` → `POST /api/v1/auth/login`):** Checks credentials, enforces active status and platform maintenance mode (`_check_maintenance_mode` allows only `admin` during maintenance), issues a short-lived JWT access token (stored in client `localStorage` + Zustand `authStore`), and sets a SHA-256 hashed refresh token in an `httpOnly` cookie (`REFRESH_COOKIE_PARAMS`).
  3. **Auto-Refresh & Logout:** Axios response interceptor (`frontend/src/lib/axios.ts`) intercepts `401` on protected API calls (skipping public `/auth/*` endpoints), queues concurrent requests, refreshes via `POST /api/v1/auth/refresh`, or clears auth on failure. `POST /api/v1/auth/logout` revokes the refresh token in the database.
  4. **Password Recovery (`/forgot-password`, `/reset-password`):** Generates a 1-hour reset token, emails the reset link, and revokes active refresh tokens upon password change.
- **Key Files:** `backend/app/api/v1/auth.py`, `backend/app/services/auth.py`, `backend/app/auth/jwt.py`, `frontend/src/features/auth/authStore.ts`, `frontend/src/lib/axios.ts`

### 1.2 Google OAuth Sign-In & Account Creation
- **What it does:** Lets users sign in or create a RentHub account (`customer` or `owner`) using Google's native account picker.
- **How it works:**
  1. `GoogleAuthButton` resolves `GOOGLE_CLIENT_ID` from `NEXT_PUBLIC_GOOGLE_CLIENT_ID` or `GET /api/v1/auth/google/config` and loads Google Identity Services (`https://accounts.google.com/gsi/client`).
  2. Clicking **Continue with Google** opens Google's OAuth2 `select_account` popup (or falls back to Google's rendered One Tap/button credential flow if popups are blocked) and sends `access_token` or `credential` (`id_token`) plus `role` to `POST /api/v1/auth/google`.
  3. `AuthService._verify_google_identity` verifies the token directly with Google (`oauth2.googleapis.com/tokeninfo` and `googleapis.com/oauth2/v3/userinfo`), validates `email_verified` and `aud`/`azp` against `GOOGLE_CLIENT_ID`, and rejects unverified or raw email-only requests (`401`).
  4. Existing users are logged in; new users are created with `identity_verification_status="NOT_STARTED"` (still required to complete full identity verification before booking).
- **Key Files:** `frontend/src/components/auth/GoogleAuthButton.tsx`, `backend/app/api/v1/auth.py`, `backend/app/services/auth.py`

### 1.3 Multi-Role Switching & Lister Onboarding
- **What it does:** Supports `customer`, `owner`, and `admin` roles; lets customers apply to become an Asset Owner (`/become-lister`) and switch between Customer and Owner modes.
- **How it works:**
  1. Customers submit a lister application (`POST /api/v1/lister-applications/apply`) and check status (`GET /api/v1/lister-applications/my-status`).
  2. Admins review applications in `/admin/listers` (`GET /api/v1/lister-applications/admin/list`) and approve or reject them.
  3. Users holding both `customer` and `owner` roles toggle `activeRole` in `DashboardSidebar` / `Navbar` to switch views at `/dashboard`.
- **Key Files:** `backend/app/api/v1/endpoints/lister_applications.py`, `frontend/src/app/become-lister/page.tsx`, `frontend/src/app/(dashboard)/admin/listers/page.tsx`

---

## 2. Identity Verification & Transactional Email Delivery

### 2.1 5-Step Bangladesh NID + Live Video Verification (User Flow)
- **What it does:** Verifies every user's identity (including Google-created accounts) through consent, email OTP confirmation, Bangladesh NID OCR extraction with manual recheck, and a live anti-spoof selfie video before manual admin approval.
- **How it works:**
  1. **Entry & Routing (`/verify-identity` → `GET /api/v1/identity-verification/status`):** Redirects users to `consent`, `email`, `document`, `review-info`, `selfie`, or `result` based on server state. Unverified users also see `IdentityVerificationBanner` on Customer and Owner dashboards.
  2. **Step 1 — Consent (`/verify-identity/consent`):** Calls `POST /start` and `POST /consent` to record explicit user consent (`consent_given=True`).
  3. **Step 2 — Email Verification (`/verify-identity/email`):**
     - `POST /email/send-code` generates a cryptographic 6-digit OTP, stores its SHA-256 hash (`email_otp_hash`) with a 10-minute expiry (`email_otp_expires_at`), and emails it via `EmailService.send_identity_verification_otp_email`.
     - `POST /email/verify-code` validates the 6-digit code (max 5 attempts) using constant-time comparison and sets `email_verified_for_identity=True`.
     - Step 3 NID upload is blocked (`400`) until Step 2 email verification succeeds.
  4. **Step 3 — NID Front & Back Upload + Background OCR (`/verify-identity/document`):**
     - Accepts JPEG, PNG, WebP, and iPhone HEIC/HEIF (`pillow-heif`), normalizes orientation, allows manual 90° rotation, saves images privately (`PrivateStorageService` + DB persistence for restart recovery), returns a `draft_id` immediately, and dispatches independent front/back Tesseract OCR jobs (`eng` + `ben`, handled via `nid_extractor.py`).
     - Supports Bangla/English names, 10/13/17-digit NID numbers (preserving leading zeros and Bangla digits), DOB, parents' names, blood group, and multiline back-side addresses.
  5. **Step 4 — Recheck & Confirm Info (`/verify-identity/review-info`):**
     - Polls `GET /drafts/{draft_id}` while OCR runs, shows card previews side-by-side, allows live manual edits (`PUT /drafts/{draft_id}/fields`) without overwriting `original_extracted_info_json`, supports per-side retry/rotation (`POST /drafts/{draft_id}/retry-ocr`), and locks confirmation via `PUT /review-info`.
  6. **Step 5 — Guided Live Selfie Video (`/verify-identity/selfie`):**
     - `POST /selfie/challenge` issues a fresh, expiring randomized challenge (`nonce`, turn `LEFT`/`RIGHT`, randomized order of `BLINK` and `TURN`).
     - Frontend records one continuous silent front-camera video (`useCamera`) with real-time browser landmark hints (`useFaceLandmarks`).
     - `POST /selfie` evaluates the video on the backend (`liveness.py` with local YuNet/MediaPipe/OpenCV landmarks) checking: single continuously tracked face, blink (`open -> closed -> open`), requested turn (`forward -> direction -> center`), correct action sequence, and non-static liveness. Failed checks return specific retry guidance while preserving NID uploads/fields.
     - Passed captures save the private video clip and transition status to `MANUAL_REVIEW` (*Pending review*).
- **Key Files:** `backend/app/api/v1/endpoints/identity_verification.py`, `backend/app/services/identity_verification/verification_service.py`, `nid_extractor.py`, `liveness.py`, `private_storage.py`, `frontend/src/app/verify-identity/**`

### 2.2 Manual Admin Review, Rejection Purge & Booking Gate
- **What it does:** Lets authorized admins inspect submitted NID evidence + selfie video, approve or reject applications with a reason, and blocks unverified users from making bookings.
- **How it works:**
  1. **Admin Queue & Evidence Viewer (`/admin/identity-verifications` & `[id]`):** Lists `MANUAL_REVIEW` and historical submissions (`GET /api/v1/admin/identity-verifications`), displays both NID images, original OCR vs. user-confirmed fields, and streams the private selfie video (`GET /api/v1/admin/identity-verifications/{id}/selfie-video`).
  2. **Approve (`PATCH .../review` with `APPROVE`):** Sets `status="VERIFIED"`, syncs `User.identity_verification_status="VERIFIED"`, and creates an approval notification.
  3. **Reject (`PATCH .../review` with `REJECT` + required reason):** Purges all submitted NID images, extracted/original JSON, masked/encrypted NID numbers, selfie frames/video, consent, and email OTP state (`_purge_submitted_identity_data`), creates an in-app `Notification` (triggering `VerificationRejectionPopup` on the user's dashboard), and emails the rejection reason (`send_identity_verification_rejected_email`) so the user restarts cleanly from Step 1 (Consent).
  4. **Booking Enforcement (`IdentityVerificationPolicyService`):** `POST /api/v1/bookings` and `POST /api/v1/bookings/multi` reject unverified users when `IDENTITY_VERIFICATION_REQUIRED=True`.
- **Key Files:** `backend/app/api/v1/endpoints/admin_identity_verification.py`, `backend/app/services/identity_verification/policy.py`, `frontend/src/app/(dashboard)/admin/identity-verifications/**`, `frontend/src/features/identity-verification/components/VerificationRejectionPopup.tsx`

### 2.3 Transactional Email Delivery (SMTP + HTTPS Webhook Bridge)
- **What it does:** Delivers verification OTPs, rejection notices, welcome emails, and password resets.
- **How it works:**
  1. In `development` mode, `EmailService.send` logs emails locally (`email_dev_mode`) without external network calls.
  2. In `production` mode, if `EMAIL_WEBHOOK_URL` is set (e.g., Google Apps Script Web App for hosts like Render Free Tier that block SMTP ports `25/465/587`), it sends an HTTPS `POST` with `EMAIL_WEBHOOK_SECRET` over port `443` (`follow_redirects=True`).
  3. Otherwise, it sends via TLS SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`).
- **Key Files:** `backend/app/services/email.py`, `backend/app/core/config.py`

---

## 3. Marketplace Discovery, Listings & Storefront

### 3.1 Homepage, Search, Categories & Nearby Discovery
- **What it does:** Lets renters browse featured hero slides, categories, city explorers, deals, top owners, live search, and nearby items.
- **How it works:**
  1. Public storefront endpoints (`/api/v1/cms/hero-slides`, `/cms/categories`, `/cms/cities`, `/cms/deals`, `/cms/top-owners`, `/cms/top-performers`, `/offer-studio/active`) populate `/` and `CustomerDashboard`.
  2. `/search` and `ProductSearchDropdown` query `GET /api/v1/products` with keyword, category, city, price, and sorting filters.
  3. `/nearby` uses browser geolocation (or selected Dhaka neighborhoods) to calculate distance to listings.
  4. `GET /api/v1/users/me/recently-viewed` tracks recently viewed products per authenticated user.
- **Key Files:** `backend/app/api/v1/endpoints/cms.py`, `backend/app/api/v1/endpoints/products.py`, `backend/app/api/v1/categories.py`, `frontend/src/app/page.tsx`, `search/page.tsx`, `nearby/page.tsx`, `categories/**`

### 3.2 Product Listings & Media Upload
- **What it does:** Lets owners create, edit, and manage rental listings (`/products/new`, `/listings`, `/listings/[slug]`, `/products/[slug]`) with photos, daily rates, security deposits, condition, delivery options, and city/area coordinates.
- **How it works:**
  1. Images upload via `POST /api/v1/upload` or `POST /api/v1/upload/multiple` (local storage, S3, or Cloudinary depending on `STORAGE_BACKEND`).
  2. `POST /api/v1/products` generates a unique slug, stores product metadata, and resolves home coordinates (`resolve_coordinates`).
  3. Public owner profiles (`/owner/[id]`, `/owners/[id]`) display an owner's listings, verification badges, and reviews via `GET /api/v1/users/{id}/public`.
- **Key Files:** `backend/app/api/v1/endpoints/products.py`, `backend/app/api/v1/endpoints/upload.py`, `frontend/src/app/products/**`, `frontend/src/app/listings/**`

### 3.3 Wishlist & Cart
- **What it does:** Lets renters save favorite items (`/wishlist`) and stage items with rental dates, delivery options, and promo codes before checkout (`/cart`).
- **How it works:**
  1. `useWishlistStore` syncs wishlisted items with user storage/server on sign-in.
  2. `/cart` calculates rental days, daily rate, security deposit, platform service fee, delivery fee, and promo/coupon discounts, and redirects unverified users to `/verify-identity?returnUrl=/cart`.
- **Key Files:** `frontend/src/app/cart/page.tsx`, `frontend/src/app/wishlist/page.tsx`, `frontend/src/store/wishlistStore.ts`

---

## 4. Bookings, Bargaining, Calendar & Payments

### 4.1 Single & Multi-Item Bookings + Price Bargaining
- **What it does:** Enables renters to request bookings (at list price or with a custom bargain `offered_daily_rate`) and owners to accept, reject, complete, or manage them (`/bookings`, `/bookings/[id]`, `/owner/bookings`, `/calendar`).
- **How it works:**
  1. `POST /api/v1/bookings` and `POST /api/v1/bookings/multi` enforce self-booking prevention and `IdentityVerificationPolicyService`, compute `subtotal`, `service_fee` (`get_platform_fee_rates`), `security_deposit`, and `delivery_fee`, and persist `Booking` rows.
  2. Owners view incoming requests in `/owner/bookings` and accept/reject via `PUT /api/v1/bookings/{id}/status`.
  3. `/calendar` visualizes upcoming booking schedules.
- **Key Files:** `backend/app/api/v1/endpoints/bookings.py`, `backend/app/services/fees.py`, `frontend/src/app/bookings/**`, `frontend/src/app/owner/bookings/page.tsx`, `frontend/src/app/calendar/page.tsx`

### 4.2 Payments, Invoices, Owner Earnings & Payouts
- **What it does:** Tracks rental payments, refunds, downloadable/viewable invoices (`/payments`, `/payments/invoice/[id]`), owner earnings breakdown (`/earnings`), and owner payout requests (`/payouts`).
- **How it works:**
  1. Admins inspect payment records and process refunds via `/api/v1/payments` (`POST /{id}/refund`).
  2. Owners view net/gross earnings and commission deductions in `/earnings` (`GET /api/v1/analytics/owner-stats`) and request withdrawals via `POST /api/v1/payouts/request` (with approve/reject/retry/cancel endpoints).
- **Key Files:** `backend/app/api/v1/endpoints/payments.py`, `backend/app/api/v1/endpoints/payouts.py`, `frontend/src/app/earnings/page.tsx`, `payouts/page.tsx`, `payments/**`

---

## 5. Communication, Notifications, Reviews & Support

### 5.1 Real-Time Messaging & WebSockets
- **What it does:** Provides booking-scoped chat between renters and owners (`/messages`) plus real-time updates via WebSockets.
- **How it works:**
  1. Messages are fetched and posted per booking via `GET /api/v1/messages/{booking_id}` and `POST /api/v1/messages`.
  2. `/api/v1/ws` (`WebSocketProvider`) pushes live notifications/messages to connected clients.
  3. Admins moderate reported/dispute/support threads at `/admin/messages` (`GET /api/v1/messages/admin/conversations`, `POST /admin/reply`, `POST /admin/action`).
- **Key Files:** `backend/app/api/v1/endpoints/messages.py`, `backend/app/api/v1/endpoints/websockets.py`, `frontend/src/app/(dashboard)/messages/page.tsx`, `frontend/src/providers/WebSocketProvider.tsx`

### 5.2 Notifications, Reviews & Help/Disputes
- **What it does:** Delivers in-app notifications (`/notifications`), collects item/user reviews (`/reviews`, `/admin/reviews`), handles support tickets (`/support`, `/admin/help`), and resolves booking disputes (`/admin/disputes`).
- **How it works:**
  1. Notifications are queried via `GET /api/v1/notifications`, marked read (`PUT /{id}/read`, `PUT /read-all`), or broadcast by admins (`POST /notifications/admin/broadcast`).
  2. Reviews are moderated by admins (`PATCH /api/v1/reviews/{id}/status`, `POST /api/v1/reviews/{id}/action`).
  3. Disputes are listed and resolved by admins (`GET /api/v1/bookings/admin/disputes/list`, `POST /api/v1/bookings/admin/disputes/{id}/resolve`).
- **Key Files:** `backend/app/api/v1/endpoints/notifications.py`, `reviews.py`, `frontend/src/app/notifications/page.tsx`, `reviews/page.tsx`, `support/page.tsx`

---

## 6. AI Offer Studio & Promotions

### 6.1 AI Offer Studio & Storefront Offers
- **What it does:** Generates promotional campaign designs, copy, and discount rules for storefront banners and `/offers`, and manages promo codes (`/admin/offer-studio`, `/admin/promotions`).
- **How it works:**
  1. Admins prompt `POST /api/v1/offer-studio/generate` (`ai_offer_engine.py`) and refine layouts via `POST /api/v1/offer-studio/tweak`.
  2. Campaigns are saved (`POST /campaigns`), published (`POST /campaigns/{id}/publish`), or paused (`POST /campaigns/{id}/pause`).
  3. Published campaigns appear dynamically via `GET /api/v1/offer-studio/active` on `CustomerDashboard` and `/offers`.
- **Key Files:** `backend/app/api/v1/endpoints/offer_studio.py`, `backend/app/services/ai_offer_engine.py`, `frontend/src/app/(dashboard)/admin/offer-studio/page.tsx`, `frontend/src/app/offers/page.tsx`

---

## 7. Admin Operations & Platform Governance

### 7.1 User 360, Staff RBAC & Verification Management
- **What it does:** Lets admins inspect any user's full profile/activity, assign roles, suspend/activate accounts, invite staff (`admin`), and override verification status (`/admin/users`, `/admin/staff`, `/admin/verifications`).
- **How it works:** Backed by `/api/v1/users/admin/users`, `/admin/staff`, `/admin/users/{id}/360`, and `/admin/users/{id}/verification`.

### 7.2 Analytics, Reports, CMS, Settings, Audit Logs & Backups
- **What it does:** Gives admins platform KPIs (`/admin/reports`), CMS management for cities/banners/deals (`/admin/cms`, `/admin/locations`, `/admin/categories`), global commission & maintenance mode toggles (`/admin/settings`), audit trail (`/admin/logs`), and database backup snapshots (`/admin/backup`).
- **How it works:**
  1. `analytics.py` serves `/admin-stats`, `/reports/overview`, revenue/category/user-growth charts, `/admin/logs`, `/admin/backups`, and `/admin/omni-search`.
  2. `cms.py` manages `SystemSetting` (including `maintenance_mode` checked on login and displayed via `PlatformMaintenanceBanner`), cities, hero slides, and promotions.
- **Key Files:** `backend/app/api/v1/endpoints/analytics.py`, `backend/app/api/v1/endpoints/cms.py`, `frontend/src/app/(dashboard)/admin/**`

### 7.3 User Profile & Saved Addresses
- **What it does:** Lets users edit profile info, avatar, business info, view real-time identity verification status, and manage saved addresses (`/profile`, `/profile/addresses`, `/settings`).
- **How it works:** Uses `/api/v1/users/me` and `/api/v1/users/me/addresses` CRUD + default-address endpoints.
- **Key Files:** `backend/app/api/v1/users.py`, `frontend/src/app/(dashboard)/profile/page.tsx`, `frontend/src/app/profile/addresses/page.tsx`

---

## 8. Temporarily Hidden Feature (Kept in Backend)

### 8.1 Simulated GPS Asset Tracking & Geofencing
- **What it does (when enabled):** Lets owners opt listings/bookings into simulated GPS tracking (`+7%` surcharge), view live coordinates/routes/geofence alerts (`/owner/tracking`), and ingest hardware telemetry (`POST /api/v1/gps/webhook/{tracker_id}`).
- **Current status:** **Hidden from all frontend UI** (`DashboardSidebar`, `/products/new`, `/products/[slug]`, `/listings`, `/owner/bookings`, `/earnings`, `/admin/settings`, and `/owner/tracking` redirects to `/dashboard`), while backend models/endpoints (`gps.py`, `gps_service.py`, `gps_simulator.py`) remain intact for future re-enablement.
