"use client";

import React from "react";

interface DesignDojoLogoProps {
  size?: "md" | "lg";
}

export function DesignDojoLogo({ size = "md" }: DesignDojoLogoProps) {
  const iconBoxClass = size === "lg" ? "w-12 h-12" : "w-10 h-10 sm:w-11 sm:h-11";
  const titleClass =
    size === "lg" ? "text-[21px]" : "text-[17px] sm:text-[19px] lg:text-[20px]";

  return (
    <div className="group inline-flex items-center gap-3.5 select-none">
      {/* Minimalist Dojo Uniform (Gi + Obi Belt) Mark */}
      <div
        className={`${iconBoxClass} shrink-0 rounded-xl bg-[#121622] border border-white/[0.1] group-hover:border-torii/40 flex items-center justify-center transition-colors duration-200`}
      >
        <svg
          viewBox="0 0 48 48"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
          className="w-8 h-8 sm:w-9 sm:h-9"
        >
          {/* Gi Jacket Silhouette */}
          <path
            d="M19.5 11.5L10.5 16L12.8 22.8L16.8 21.2L16.2 35.5H31.8L31.2 21.2L35.2 22.8L37.5 16L28.5 11.5"
            stroke="#E2E8F0"
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Collar & Overlapping Dojo V-Lapel */}
          <path
            d="M19.5 11.5Q24 13.5 28.5 11.5M19.5 11.5L25.5 26.5M28.5 11.5L23.1 20.5"
            stroke="#E2E8F0"
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Obi Belt & Knot Tails (Torii Orange) */}
          <path
            d="M16.4 26.8H31.6M24 26.8L21.4 32.4M24 26.8L26.6 32.4"
            stroke="#EA580C"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>

      {/* Balanced Editorial Wordmark with Clear Vertical Breathing Room */}
      <div className="flex flex-col gap-1.5">
        <div className={`${titleClass} font-bold tracking-tight leading-tight text-slate-100`}>
          Design<span className="text-orange-400">Dojo</span>
        </div>
        <span className="hidden sm:block text-[10px] font-mono tracking-[0.16em] uppercase text-slate-500 leading-none">
          Architecture Sparring
        </span>
      </div>
    </div>
  );
}
