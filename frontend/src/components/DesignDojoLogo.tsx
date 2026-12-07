"use client";

import React from "react";

interface DesignDojoLogoProps {
  size?: "md" | "lg";
}

export function DesignDojoLogo({ size = "md" }: DesignDojoLogoProps) {
  const iconBoxClass = size === "lg" ? "w-12 h-12" : "w-10 h-10 sm:w-11 sm:h-11";
  const titleClass = size === "lg" ? "text-[22px]" : "text-[18px] sm:text-[20px]";

  return (
    <div className="group inline-flex items-center gap-3.5 select-none">
      {/* Double-D Monogram & Lapel Strike Mark */}
      <div
        className={`${iconBoxClass} shrink-0 rounded-[11px] bg-tatami border border-white/[0.12] group-hover:border-torii/45 flex items-center justify-center transition-colors duration-200`}
      >
        <svg
          viewBox="0 0 48 48"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
          className="w-full h-full"
        >
          {/* Outer D with true negative space and 45° lapel bevel */}
          <path
            d="M11.5 10H25.2C33.4 10 38.5 15.2 38.5 24C38.5 32.8 33.4 38 25.2 38H17.8V32.2H24.8C29.6 32.2 32.2 29.1 32.2 24C32.2 18.9 29.6 15.8 24.8 15.8H17.8V24.2L11.5 30.5V10Z"
            fill="#F8FAFC"
          />
          {/* Bottom-left lapel tail (Torii Vermilion) */}
          <path d="M11.5 34.4L15.4 30.5V38H11.5V34.4Z" fill="#EA580C" />
          {/* Nested inner D core (Torii Vermilion) */}
          <path
            d="M20.2 19.4H24.6C27.4 19.4 29 21.2 29 24C29 26.8 27.4 28.6 24.6 28.6H20.2V19.4Z"
            fill="#EA580C"
          />
        </svg>
      </div>

      {/* Editorial Wordmark Lockup */}
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-2">
          <span
            className={`${titleClass} font-extrabold tracking-[-0.035em] leading-none text-slate-50`}
          >
            Design<span className="text-torii">Dojo</span>
          </span>
          <span aria-hidden="true" className="hidden sm:inline-block h-3 w-px bg-white/15" />
          <span
            aria-hidden="true"
            className="hidden sm:inline font-kanji text-[11px] font-bold tracking-[0.08em] text-slate-500"
          >
            道場
          </span>
        </div>
        <span className="hidden sm:block text-[10px] font-mono tracking-[0.04em] text-slate-500 leading-none">
          System Design Sparring
        </span>
      </div>
    </div>
  );
}
