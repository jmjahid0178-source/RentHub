"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import AuthService from "@/features/auth/authService";
import { useAuthStore } from "@/features/auth/authStore";
import { Loader2, X, KeyRound, AlertCircle } from "lucide-react";

interface GoogleAuthButtonProps {
  role?: "customer" | "owner";
  className?: string;
  label?: string;
  onSuccess?: () => void;
  /** Called with the redirect destination so the parent can show a loading screen */
  onShowLoader?: (destination: string) => void;
}

const GSI_SCRIPT_SRC = "https://accounts.google.com/gsi/client";

function ensureGsiScriptLoaded(): Promise<any> {
  if (typeof window === "undefined") {
    return Promise.resolve(null);
  }
  const existing = (window as any).google;
  if (existing?.accounts?.oauth2 || existing?.accounts?.id) {
    return Promise.resolve(existing);
  }

  return new Promise((resolve) => {
    let script = document.querySelector<HTMLScriptElement>(
      `script[src="${GSI_SCRIPT_SRC}"]`
    );
    if (!script) {
      script = document.createElement("script");
      script.src = GSI_SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }

    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      const g = (window as any).google;
      if (g?.accounts?.oauth2 || g?.accounts?.id) {
        window.clearInterval(timer);
        resolve(g);
      } else if (Date.now() - startedAt > 5000) {
        window.clearInterval(timer);
        resolve(null);
      }
    }, 100);
  });
}

export function GoogleAuthButton({
  role = "customer",
  className = "",
  label = "Google",
  onSuccess,
  onShowLoader,
}: GoogleAuthButtonProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const returnUrl = searchParams.get("returnUrl");

  const { loginWithGoogle } = useAuthStore();
  const [modalOpen, setModalOpen] = useState(false);
  const [customRole, setCustomRole] = useState<"customer" | "owner">(role);
  const [authError, setAuthError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [googleClientId, setGoogleClientId] = useState<string>("");
  const [clientIdLoaded, setClientIdLoaded] = useState(false);
  const [showClientIdInput, setShowClientIdInput] = useState(false);
  const [clientIdInputValue, setClientIdInputValue] = useState("");

  const googleBtnRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setCustomRole(role);
  }, [role]);

  // Resolve Google Client ID from build env, backend public config, or localStorage override
  const resolveClientId = useCallback(async (): Promise<string> => {
    const envClientId = (process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || "").trim();
    if (envClientId) {
      return envClientId;
    }

    try {
      const cfg = await AuthService.getGoogleConfig();
      if (cfg?.enabled && cfg.client_id?.trim()) {
        return cfg.client_id.trim();
      }
    } catch {
      // Fallback to localStorage override if backend config is unreachable
    }

    if (typeof window !== "undefined") {
      return (localStorage.getItem("renthub_google_client_id") || "").trim();
    }
    return "";
  }, []);

  useEffect(() => {
    let active = true;
    resolveClientId().then((resolved) => {
      if (!active) return;
      setGoogleClientId(resolved);
      setClientIdInputValue(resolved);
      setClientIdLoaded(true);
    });
    return () => {
      active = false;
    };
  }, [resolveClientId]);

  const handleRedirect = useCallback(() => {
    if (onSuccess) {
      onSuccess();
      return;
    }
    const currentUser = useAuthStore.getState().user;
    const isAdmin = currentUser?.primary_role === "admin";

    const isPublicActionFlow =
      returnUrl &&
      returnUrl !== "/dashboard" &&
      returnUrl !== "/" &&
      (returnUrl.startsWith("/products/") ||
        returnUrl.startsWith("/cart") ||
        returnUrl.startsWith("/categories") ||
        returnUrl.startsWith("/offers") ||
        returnUrl.startsWith("/verify-identity"));

    let destination = "/dashboard";
    if (isAdmin && returnUrl?.startsWith("/admin")) {
      destination = returnUrl;
    } else if (isPublicActionFlow) {
      destination = returnUrl;
    }

    if (onShowLoader) {
      onShowLoader(destination);
    } else {
      router.push(destination);
    }
  }, [onSuccess, onShowLoader, returnUrl, router]);

  // Render Google's native GSI button whenever fallback modal is open and Client ID exists
  useEffect(() => {
    if (!modalOpen || !googleClientId || typeof window === "undefined") return;

    let cancelled = false;
    const renderNativeButton = (g: any) => {
      if (cancelled || !g?.accounts?.id || !googleBtnRef.current) return;
      try {
        g.accounts.id.initialize({
          client_id: googleClientId,
          callback: async (response: any) => {
            if (!response?.credential) return;
            setSubmitting(true);
            setAuthError(null);
            try {
              await loginWithGoogle({
                credential: response.credential,
                role: customRole,
              });
              setModalOpen(false);
              handleRedirect();
            } catch (err: any) {
              const errMsg =
                err?.response?.data?.error?.message ||
                err?.response?.data?.detail ||
                err?.message ||
                "Google authentication failed. Please try again.";
              setAuthError(errMsg);
            } finally {
              setSubmitting(false);
            }
          },
        });

        googleBtnRef.current.innerHTML = "";
        g.accounts.id.renderButton(googleBtnRef.current, {
          theme: "outline",
          size: "large",
          type: "standard",
          shape: "pill",
          text: "continue_with",
          width: 340,
        });
      } catch (err) {
        console.warn("Error initializing Google Identity Services:", err);
      }
    };

    ensureGsiScriptLoaded().then(renderNativeButton);
    return () => {
      cancelled = true;
    };
  }, [modalOpen, googleClientId, customRole, loginWithGoogle, handleRedirect]);

  const handleButtonClick = async () => {
    setAuthError(null);
    let activeClientId = googleClientId;
    if (!activeClientId && !clientIdLoaded) {
      setSubmitting(true);
      activeClientId = await resolveClientId();
      setGoogleClientId(activeClientId);
      setClientIdInputValue(activeClientId);
      setClientIdLoaded(true);
      setSubmitting(false);
    }

    if (!activeClientId) {
      setShowClientIdInput(true);
      setModalOpen(true);
      return;
    }

    setSubmitting(true);
    const g = await ensureGsiScriptLoaded();

    if (g?.accounts?.oauth2) {
      try {
        const tokenClient = g.accounts.oauth2.initTokenClient({
          client_id: activeClientId,
          scope: "openid email profile",
          prompt: "select_account",
          callback: async (tokenResponse: any) => {
            if (tokenResponse?.error || !tokenResponse?.access_token) {
              setSubmitting(false);
              if (tokenResponse?.error && tokenResponse.error !== "popup_closed_by_user") {
                setAuthError(
                  tokenResponse.error_description ||
                    "Google authorization was not completed."
                );
                setModalOpen(true);
              }
              return;
            }

            try {
              await loginWithGoogle({
                access_token: tokenResponse.access_token,
                role: customRole,
              });
              setModalOpen(false);
              handleRedirect();
            } catch (err: any) {
              const errMsg =
                err?.response?.data?.error?.message ||
                err?.response?.data?.detail ||
                err?.message ||
                "Failed to verify your Google account. Please try again.";
              setAuthError(errMsg);
              setModalOpen(true);
            } finally {
              setSubmitting(false);
            }
          },
          error_callback: (err: any) => {
            setSubmitting(false);
            const errType = err?.type;
            if (errType === "popup_closed") {
              return;
            }
            setAuthError(
              errType === "popup_failed_to_open"
                ? "Google popup was blocked by your browser. Use the Google button below to continue."
                : "Could not open Google sign-in popup. Use the Google button below to continue."
            );
            setModalOpen(true);
          },
        });

        tokenClient.requestAccessToken();
        return;
      } catch (err) {
        console.warn("OAuth2 tokenClient error, falling back to GSI modal:", err);
      }
    }

    setSubmitting(false);
    if (!g?.accounts?.id) {
      setAuthError(
        "Google Sign-In script could not load. Please check your network or disable ad/tracker blockers and retry."
      );
    }
    setModalOpen(true);
  };

  const handleSaveClientId = () => {
    const trimmed = clientIdInputValue.trim();
    if (!trimmed) return;
    setGoogleClientId(trimmed);
    if (typeof window !== "undefined") {
      localStorage.setItem("renthub_google_client_id", trimmed);
    }
    setAuthError(null);
    setShowClientIdInput(false);
  };

  return (
    <>
      <button
        type="button"
        id="login-google"
        onClick={handleButtonClick}
        disabled={submitting}
        className={
          className ||
          "flex items-center justify-center gap-2.5 py-2.5 px-4 rounded-xl border border-white/[0.08] bg-white/[0.03] hover:bg-white/[0.08] text-slate-200 font-medium text-xs transition-all hover:scale-[1.01] active:scale-98 disabled:opacity-50"
        }
      >
        {submitting ? (
          <Loader2 className="w-4 h-4 animate-spin text-blue-400" />
        ) : (
          <svg className="w-4 h-4" viewBox="0 0 24 24">
            <path
              fill="#4285F4"
              d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
            />
            <path
              fill="#34A853"
              d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
            />
            <path
              fill="#FBBC05"
              d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
            />
            <path
              fill="#EA4335"
              d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
            />
          </svg>
        )}
        <span>{label}</span>
      </button>

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fade-in">
          <div className="relative w-full max-w-md bg-[#0F111A] border border-white/10 rounded-3xl p-6 shadow-2xl overflow-hidden">
            <div className="absolute -top-16 left-1/2 -translate-x-1/2 w-48 h-24 bg-blue-500/20 rounded-full blur-2xl pointer-events-none" />

            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="absolute top-4 right-4 p-2 text-slate-400 hover:text-white rounded-full hover:bg-white/10 transition-colors"
              aria-label="Close modal"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-3 mb-5">
              <div className="w-10 h-10 rounded-2xl bg-white/10 border border-white/10 flex items-center justify-center shadow-inner">
                <svg className="w-6 h-6" viewBox="0 0 24 24">
                  <path
                    fill="#4285F4"
                    d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                  />
                  <path
                    fill="#34A853"
                    d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                  />
                  <path
                    fill="#EA4335"
                    d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                  />
                </svg>
              </div>
              <div>
                <h3 className="text-lg font-bold text-white leading-snug">
                  Continue with Google
                </h3>
                <p className="text-xs text-slate-400">
                  Sign in or create your RentHub account with your Gmail
                </p>
              </div>
            </div>

            {authError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs flex items-start gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-rose-400" />
                <span>{authError}</span>
              </div>
            )}

            {/* Account Role Switcher */}
            <div className="mb-4 p-1 rounded-xl bg-slate-950 border border-white/10 flex text-xs">
              <button
                type="button"
                onClick={() => setCustomRole("customer")}
                className={`flex-1 py-1.5 rounded-lg font-semibold transition-all ${
                  customRole === "customer"
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Renter (Customer)
              </button>
              <button
                type="button"
                onClick={() => setCustomRole("owner")}
                className={`flex-1 py-1.5 rounded-lg font-semibold transition-all ${
                  customRole === "owner"
                    ? "bg-purple-600 text-white shadow-sm"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Asset Owner (Lister)
              </button>
            </div>

            {googleClientId ? (
              <div className="mb-3">
                <div
                  ref={googleBtnRef}
                  className="w-full flex justify-center py-2 min-h-[48px]"
                />
                <p className="text-[11px] text-slate-400 text-center mt-2">
                  Pick your Gmail account in Google&apos;s official sign-in prompt to continue.
                </p>
              </div>
            ) : (
              <div className="mb-3 p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-amber-200 text-xs space-y-1.5">
                <p className="font-semibold text-amber-300">
                  Google OAuth Client ID is not configured on this server.
                </p>
                <p className="text-[11px] text-amber-100/80 leading-relaxed">
                  Set <code className="font-mono">GOOGLE_CLIENT_ID</code> in your backend environment
                  or <code className="font-mono">NEXT_PUBLIC_GOOGLE_CLIENT_ID</code> in your frontend
                  deployment, or paste your Google Client ID below to activate native Google Sign-In.
                </p>
              </div>
            )}

            <div className="mt-4 pt-3 border-t border-white/[0.08]">
              {!showClientIdInput ? (
                <button
                  type="button"
                  onClick={() => setShowClientIdInput(true)}
                  className="w-full text-center text-[11px] text-slate-400 hover:text-blue-400 transition-colors flex items-center justify-center gap-1.5"
                >
                  <KeyRound className="w-3.5 h-3.5" />
                  <span>
                    {googleClientId
                      ? "Update Google OAuth Client ID"
                      : "Connect Google OAuth Client ID"}
                  </span>
                </button>
              ) : (
                <div className="p-3 rounded-2xl bg-white/[0.03] border border-white/10 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-200">
                      Google OAuth Client ID
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowClientIdInput(false)}
                      className="text-slate-400 hover:text-white"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  <input
                    type="text"
                    placeholder="xxxxxxxx.apps.googleusercontent.com"
                    value={clientIdInputValue}
                    onChange={(e) => setClientIdInputValue(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-white/10 bg-slate-950 text-white text-[11px] outline-none"
                  />
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={handleSaveClientId}
                      className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
                    >
                      Save &amp; Activate
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
