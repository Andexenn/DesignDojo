"use client";

import { Braces, Database, ListTree, Server, Waypoints } from "lucide-react";
import type { ReactNode } from "react";

import type { DesignDoc } from "@/lib/types";

const EMPTY_TEXT = "Not established yet — the panel stays empty rather than guessing.";

function Section({
  title,
  icon,
  count,
  children,
}: {
  title: string;
  icon: ReactNode;
  count: number;
  children: ReactNode;
}) {
  return (
    <section className="rounded-xl border border-white/[0.07] bg-tatami/50 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
          <span className="text-slate-400">{icon}</span>
          {title}
        </h3>
        {count > 0 && (
          <span className="rounded-full bg-white/[0.05] px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
            {count}
          </span>
        )}
      </div>
      {count === 0 ? (
        <p className="text-[11px] leading-relaxed text-slate-600">{EMPTY_TEXT}</p>
      ) : (
        children
      )}
    </section>
  );
}

function ItemList({ items }: { items: { text: string; turn: number }[] }) {
  return (
    <ul className="space-y-1.5">
      {items.map((item, index) => (
        <li
          key={`${index}-${item.text}`}
          className="flex items-start justify-between gap-2 text-[11px] leading-relaxed text-slate-300"
        >
          <span className="min-w-0 break-words">{item.text}</span>
          <span className="shrink-0 font-mono text-[9px] text-slate-600">T{item.turn}</span>
        </li>
      ))}
    </ul>
  );
}

export function DesignDocPanel({ designDoc }: { designDoc: DesignDoc }) {
  const totalEstablished =
    designDoc.functional.length +
    designDoc.non_functional.length +
    designDoc.capacity.length +
    designDoc.apis.length +
    designDoc.data_model.length +
    designDoc.tradeoffs.length;

  if (totalEstablished === 0) {
    const sections = [
      { title: "Functional", icon: <ListTree className="h-3.5 w-3.5" /> },
      { title: "Non-functional", icon: <Server className="h-3.5 w-3.5" /> },
      { title: "Capacity", icon: <Braces className="h-3.5 w-3.5" /> },
      { title: "Core APIs", icon: <Waypoints className="h-3.5 w-3.5" /> },
      { title: "Data model", icon: <Database className="h-3.5 w-3.5" /> },
      { title: "Settled trade-offs", icon: <ListTree className="h-3.5 w-3.5" /> },
    ];

    return (
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        <div className="rounded-xl border border-white/[0.08] bg-tatami/70 p-4">
          <h3 className="text-xs font-semibold text-slate-100">
            Your Design Doc fills in automatically
          </h3>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
            Nothing is guessed up front. Ask the Analyst about scale, traffic, or constraints in
            the chat — confirmed facts, APIs, entities, and trade-offs will appear here turn by
            turn.
          </p>
        </div>

        <ul className="divide-y divide-white/[0.06] rounded-xl border border-white/[0.07] bg-tatami/35">
          {sections.map((section) => (
            <li
              key={section.title}
              className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
            >
              <span className="flex items-center gap-2 text-slate-300">
                <span className="text-slate-500">{section.icon}</span>
                {section.title}
              </span>
              <span className="text-[11px] text-slate-600">Not established yet</span>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  return (
    <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
      <p className="text-xs leading-relaxed text-slate-500">
        Updated live from the interview — sections stay blank until established.
      </p>

      <Section
        title="Functional"
        icon={<ListTree className="h-3 w-3" />}
        count={designDoc.functional.length}
      >
        <ItemList items={designDoc.functional} />
      </Section>

      <Section
        title="Non-functional"
        icon={<Server className="h-3 w-3" />}
        count={designDoc.non_functional.length}
      >
        <ItemList items={designDoc.non_functional} />
      </Section>

      <Section
        title="Capacity"
        icon={<Braces className="h-3 w-3" />}
        count={designDoc.capacity.length}
      >
        <ItemList items={designDoc.capacity} />
      </Section>

      <Section
        title="Core APIs"
        icon={<Waypoints className="h-3 w-3" />}
        count={designDoc.apis.length}
      >
        <ul className="space-y-1.5">
          {designDoc.apis.map((api, index) => (
            <li key={`${api.method}-${api.path}-${index}`} className="text-[11px]">
              <div className="flex items-center gap-1.5">
                <span className="rounded bg-katana/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-katana">
                  {api.method}
                </span>
                <span className="min-w-0 break-all font-mono text-slate-300">{api.path}</span>
              </div>
              {api.purpose && (
                <p className="mt-0.5 text-[10px] leading-relaxed text-slate-500">
                  {api.purpose}
                </p>
              )}
            </li>
          ))}
        </ul>
      </Section>

      <Section
        title="Data model"
        icon={<Database className="h-3 w-3" />}
        count={designDoc.data_model.length}
      >
        <ul className="space-y-2">
          {designDoc.data_model.map((entity) => (
            <li key={entity.name} className="text-[11px]">
              <div className="font-medium text-slate-200">{entity.name}</div>
              {entity.fields.length > 0 ? (
                <p className="mt-0.5 font-mono text-[10px] text-slate-500">
                  {entity.fields.join(", ")}
                </p>
              ) : (
                <p className="mt-0.5 text-[10px] text-slate-600">Fields not specified yet.</p>
              )}
              {entity.relationships.length > 0 && (
                <ul className="mt-1 space-y-0.5 text-[10px] text-slate-500">
                  {entity.relationships.map((relationship, index) => (
                    <li key={`${relationship}-${index}`}>{relationship}</li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      </Section>

      <Section
        title="Settled trade-offs"
        icon={<ListTree className="h-3 w-3" />}
        count={designDoc.tradeoffs.length}
      >
        <ul className="space-y-2">
          {designDoc.tradeoffs.map((tradeoff) => (
            <li key={tradeoff.topic} className="text-[11px]">
              <div className="font-mono text-[10px] uppercase tracking-wide text-slate-400">
                {tradeoff.topic}
              </div>
              {tradeoff.decision && (
                <p className="mt-0.5 leading-relaxed text-slate-300">{tradeoff.decision}</p>
              )}
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
}
