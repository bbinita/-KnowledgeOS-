import { FileSearch, Quote, Sparkles } from "lucide-react";
import type { ReactNode } from "react";

import { Logo } from "@/components/ui/Logo";

const features = [
  {
    icon: FileSearch,
    title: "Bring your own sources",
    description: "Research papers, notes and documentation in one workspace.",
  },
  {
    icon: Sparkles,
    title: "Retrieve the right passages",
    description: "Semantic search grounded in your documents, not the open web.",
  },
  {
    icon: Quote,
    title: "Cite every claim",
    description: "Answers point back to the exact source passage.",
  },
];

export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-[#0b0f19] px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute -left-24 top-1/3 h-96 w-96 rounded-full bg-indigo-600/30 blur-3xl" />
        <div className="absolute -right-20 bottom-0 h-80 w-80 rounded-full bg-violet-500/20 blur-3xl" />
        <div className="absolute inset-0 bg-grid opacity-[0.07]" />

        <div className="relative">
          <Logo className="text-white" />
        </div>

        <div className="relative max-w-md">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-indigo-200">
            <Sparkles className="h-3.5 w-3.5" />
            AI knowledge workspace
          </span>
          <h2 className="mt-5 text-[34px] font-semibold leading-[1.15] tracking-tight">
            Your documents, turned into answers you can verify.
          </h2>
          <p className="mt-4 text-[15px] leading-relaxed text-slate-300">
            KnowledgeOS keeps your sources, retrieval and citations in one place — so research
            stays inspectable instead of turning into a black box.
          </p>

          <ul className="mt-8 space-y-4">
            {features.map((feature) => (
              <li key={feature.title} className="flex gap-3">
                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/10 bg-white/5">
                  <feature.icon className="h-4 w-4 text-indigo-300" />
                </div>
                <div>
                  <p className="text-sm font-medium">{feature.title}</p>
                  <p className="text-sm text-slate-400">{feature.description}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-xs text-slate-500">
          Django · PostgreSQL + pgvector · React — built as a real RAG system, phase by phase.
        </p>
      </aside>

      <main className="flex min-h-screen items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <Logo />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <p className="mt-1.5 text-sm text-muted">{subtitle}</p>
          <div className="mt-7">{children}</div>
          <div className="mt-6 text-sm text-muted">{footer}</div>
        </div>
      </main>
    </div>
  );
}
