/**
 * RentHub — Zustand Auth Store
 *
 * Global auth state: current user, access token, loading/error states.
 *
 * Features:
 * - Persisted to localStorage (access token only)
 * - Actions: login, logout, register, setUser, hydrate
 * - No sensitive data (password, refresh token) stored in-memory
 */

"use client";

import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import AuthService, { type GoogleAuthPayload, type FacebookAuthPayload } from "./authService";
import type { LoginCredentials, RegisterData, User } from "@/types";
import { useWishlistStore } from "@/store/wishlistStore";

interface AuthState {
  user: User | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  errorCode: string | null;
  activeRole: "customer" | "owner" | "admin";
}

interface AuthActions {
  login: (credentials: LoginCredentials) => Promise<void>;
  loginWithGoogle: (payload: GoogleAuthPayload) => Promise<User>;
  loginWithFacebook: (payload: FacebookAuthPayload) => Promise<User>;
  register: (data: RegisterData) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  setUser: (user: User) => void;
  setActiveRole: (role: "customer" | "owner" | "admin") => void;
  toggleActiveRole: () => void;
  clearError: () => void;
  hydrate: () => Promise<void>;
}

type AuthStore = AuthState & AuthActions;

export const useAuthStore = create<AuthStore>()(
  persist(
    (set, get) => ({
      // ─── State ────────────────────────────────────────────────────────────
      user: null,
      accessToken: null,
      isAuthenticated: false,
      isLoading: false,
      error: null,
      errorCode: null,
      activeRole: "customer",

      // ─── Actions ──────────────────────────────────────────────────────────

      loginWithGoogle: async (payload) => {
        set({ isLoading: true, error: null });
        try {
          const { token, user } = await AuthService.googleAuth(payload);
          localStorage.setItem("access_token", token.access_token);

          const isOwnerUser = user.is_owner || user.primary_role === "owner" || user.role_names?.includes("owner");
          const defaultRole = isOwnerUser ? "owner" : "customer";

          set({
            user,
            accessToken: token.access_token,
            isAuthenticated: true,
            isLoading: false,
            activeRole: defaultRole,
          });
          useWishlistStore.getState().syncFromServer();
          return user;
        } catch (err: any) {
          const message = err?.response?.data?.error?.message ?? "Google authentication failed. Please try again.";
          set({ isLoading: false, error: message });
          throw err;
        }
      },

      loginWithFacebook: async (payload) => {
        set({ isLoading: true, error: null });
        try {
          const { token, user } = await AuthService.facebookAuth(payload);
          localStorage.setItem("access_token", token.access_token);

          const isOwnerUser = user.is_owner || user.primary_role === "owner" || user.role_names?.includes("owner");
          const defaultRole = isOwnerUser ? "owner" : "customer";

          set({
            user,
            accessToken: token.access_token,
            isAuthenticated: true,
            isLoading: false,
            activeRole: defaultRole,
          });
          useWishlistStore.getState().syncFromServer();
          return user;
        } catch (err: any) {
          const message = err?.response?.data?.error?.message ?? "Facebook authentication failed. Please try again.";
          set({ isLoading: false, error: message });
          throw err;
        }
      },

      login: async (credentials) => {

        set({ isLoading: true, error: null, errorCode: null });
        try {
          const { token, user } = await AuthService.login(credentials);
          localStorage.setItem("access_token", token.access_token);
          
          const isAdminUser = user.primary_role === "admin" || user.role_names?.includes("admin");
          const isOwnerUser = user.is_owner || user.primary_role === "owner" || user.role_names?.includes("owner");
          const defaultRole: "customer" | "owner" | "admin" = isAdminUser ? "admin" : (isOwnerUser ? "owner" : "customer");

          set({
            user,
            accessToken: token.access_token,
            isAuthenticated: true,
            isLoading: false,
            error: null,
            errorCode: null,
            activeRole: defaultRole,
          });
          useWishlistStore.getState().syncFromServer();
        } catch (err: any) {
          const message = err?.response?.data?.error?.message ?? "Login failed. Please try again.";
          const code = err?.response?.data?.error?.code ?? null;
          set({ isLoading: false, error: message, errorCode: code });
          throw err;
        }
      },

      register: async (data) => {
        set({ isLoading: true, error: null });
        try {
          await AuthService.register(data);
          set({ isLoading: false });
        } catch (err: any) {
          const message = err?.response?.data?.error?.message ?? "Registration failed.";
          set({ isLoading: false, error: message });
          throw err;
        }
      },

      logout: async () => {
        // 1. Capture token and fire best-effort keepalive revoke without blocking UI/redirect
        if (typeof window !== "undefined") {
          const token = get().accessToken || localStorage.getItem("access_token");
          const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
          try {
            fetch(`${apiBase}/api/v1/auth/logout`, {
              method: "POST",
              credentials: "include",
              keepalive: true,
              headers: {
                "Content-Type": "application/json",
                ...(token ? { Authorization: `Bearer ${token}` } : {}),
              },
            }).catch(() => {});
          } catch {
            // Ignore network errors — local sign-out always succeeds immediately
          }
        }

        // 2. Immediately clear Zustand auth state and storage
        set({
          user: null,
          accessToken: null,
          isAuthenticated: false,
          isLoading: false,
          error: null,
          errorCode: null,
          activeRole: "customer",
        });
        useWishlistStore.getState().clearLocal();

        if (typeof window !== "undefined") {
          try {
            localStorage.removeItem("access_token");
            localStorage.removeItem("renthub-auth");
            localStorage.clear();
            sessionStorage.clear();
          } catch (e) {
            console.error("Failed to clear browser storage on logout", e);
          }
        }
      },

      refreshUser: async () => {
        try {
          const freshUser = await AuthService.getMe();
          if (freshUser && freshUser.id) {
            set({ user: freshUser, isAuthenticated: true });
          }
        } catch (err: any) {
          if (err?.response?.status === 401) {
            localStorage.removeItem("access_token");
            set({ user: null, accessToken: null, isAuthenticated: false });
          }
        }
      },

      setUser: (user) => set({ user }),

      setActiveRole: (role) => set({ activeRole: role }),

      toggleActiveRole: () => {
        const current = get().activeRole;
        const next = current === "owner" ? "customer" : "owner";
        set({ activeRole: next });
      },

      clearError: () => set({ error: null, errorCode: null }),

      /**
       * Called on app initialization to rehydrate auth state from stored token.
       */
      hydrate: async () => {
        const token = localStorage.getItem("access_token");
        if (!token) return;

        set({ accessToken: token, isLoading: true });
        try {
          const user = await AuthService.getMe();
          const isAdminUser = user.primary_role === "admin" || user.role_names?.includes("admin");
          const currentRole = get().activeRole;
          const resolvedRole: "customer" | "owner" | "admin" = (isAdminUser && (!currentRole || currentRole === "customer")) ? "admin" : (currentRole || "customer");
          set({ user, isAuthenticated: true, isLoading: false, activeRole: resolvedRole });
          useWishlistStore.getState().syncFromServer();
        } catch {
          localStorage.removeItem("access_token");
          set({ user: null, accessToken: null, isAuthenticated: false, isLoading: false });
        }
      },
    }),
    {
      name: "renthub-auth",
      storage: createJSONStorage(() =>
        typeof window !== "undefined" ? localStorage : { getItem: () => null, setItem: () => {}, removeItem: () => {} }
      ),
      partialize: (state) => ({
        // Persist non-sensitive state and active role preference
        user: state.user,
        accessToken: state.accessToken,
        isAuthenticated: state.isAuthenticated,
        activeRole: state.activeRole,
      }),
    }
  )
);
