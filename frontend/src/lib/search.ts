/**
 * RentHub — Shared Prefix Search Helpers & Live Autocomplete Hook
 *
 * Ensures consistent prefix matching across all search boxes:
 * - Typing 1 letter matches items starting with that first letter (e.g., "c" -> "Canon...")
 * - Typing 2 letters matches items starting with those 2 letters (e.g., "ca" -> "Canon...")
 * - Typing N letters narrows down by prefix in real time.
 */

import { useEffect, useState } from "react";
import apiClient from "@/lib/axios";

/**
 * Checks whether at least one candidate field begins with the typed query prefix (case-insensitive).
 */
export function matchesPrefix(
  query: string,
  ...fields: Array<string | number | null | undefined>
): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;

  return fields.some((field) => {
    if (field === null || field === undefined) return false;
    const text = String(field).trim().toLowerCase();
    return text.startsWith(q);
  });
}

export interface LiveProductMatch {
  id: string;
  slug: string;
  title: string;
  price_per_day: number;
  category_name?: string;
  city?: string;
  area?: string;
  image_url?: string | null;
}

/**
 * Debounced hook for live prefix-based product suggestions (activates from the very first letter).
 */
export function useLiveProductSearch(query: string, enabled = true) {
  const [results, setResults] = useState<LiveProductMatch[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const trimmed = query.trim();
    if (!enabled || trimmed.length < 1) {
      setResults([]);
      setLoading(false);
      return;
    }

    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        setLoading(true);
        const res = await apiClient.get("/products", {
          params: { search: trimmed, limit: 10 },
        });
        if (cancelled) return;
        const raw = Array.isArray(res.data) ? res.data : [];
        const filtered = raw.filter((p: any) => matchesPrefix(trimmed, p.title));
        setResults(filtered);
      } catch {
        if (!cancelled) setResults([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 180);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, enabled]);

  return { results, loading };
}
