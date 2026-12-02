import type { Metadata } from "next";
import Link from "next/link";
import { ShieldCheck, ArrowLeft, Lock } from "lucide-react";

export const metadata: Metadata = {
  title: "Identity Verification | RentHub",
  robots: {
    index: false,
    follow: false,
    nocache: true,
  },
};

export default function VerifyIdentityLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div
      data-private-verification="true"
      data-clarity-mask="true"
      className="min-h-screen bg-slate-50 flex flex-col ph-no-capture fs-exclude sentry-block"
    >
      <header className="bg-white border-b border-slate-200 px-4 sm:px-8 py-4">
        <div className="max-w-3xl mx-auto flex items-center justify-between gap-4">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-800 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Back</span>
          </Link>

          <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
            <ShieldCheck className="w-5 h-5 text-indigo-600" />
            <span>Self-Hosted Identity Verification</span>
          </div>

          <span className="inline-flex items-center gap-1 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-1 rounded-full">
            <Lock className="w-3 h-3" />
            <span>RentHub Private</span>
          </span>
        </div>
      </header>

      <main className="flex-1 w-full max-w-2xl mx-auto px-4 py-8">
        {children}
      </main>
    </div>
  );
}
