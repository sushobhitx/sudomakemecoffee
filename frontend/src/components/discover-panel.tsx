import { ArrowUpRight, FileSearch, Lightbulb, MessagesSquare } from "lucide-react"

import { Button } from "@/components/ui/button"

const suggestions = [
  {
    icon: FileSearch,
    title: "Explore a document",
    description: "Ask for a clear summary of a policy or report.",
    prompt: "Summarize the key points in a document and list any open questions.",
  },
  {
    icon: MessagesSquare,
    title: "Trace an incident",
    description: "Organize related events into a simple timeline.",
    prompt: "Help me build a timeline from the records related to an incident.",
  },
  {
    icon: Lightbulb,
    title: "Compare evidence",
    description: "Identify similarities and differences between records.",
    prompt: "Compare two records and explain where their details differ.",
  },
]

type DiscoverPanelProps = {
  onStart: (prompt: string) => void
}

export function DiscoverPanel({ onStart }: DiscoverPanelProps) {
  return (
    <main className="flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-6 py-10">
      <div className="my-auto w-full max-w-3xl py-10">
        <div className="mx-auto flex size-14 items-center justify-center rounded-2xl bg-primary/10 text-primary">
          <Lightbulb aria-hidden="true" className="size-7" />
        </div>
        <h1 className="mt-6 text-center font-heading text-3xl font-semibold tracking-tight sm:text-4xl">
          Explore what your workspace can do
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-center text-sm leading-6 text-muted-foreground">
          Start with a prompt below. Replies are currently demos and are not yet
          connected to indexed source material.
        </p>
        <div className="mt-8 grid gap-3 md:grid-cols-3">
          {suggestions.map(({ icon: Icon, title, description, prompt }) => (
            <button
              className="group rounded-xl border bg-background p-4 text-left transition-colors hover:border-primary/40 hover:bg-muted/40"
              key={title}
              onClick={() => onStart(prompt)}
              type="button"
            >
              <span className="flex size-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <Icon aria-hidden="true" className="size-4" />
              </span>
              <span className="mt-4 flex items-center justify-between font-medium">
                {title}
                <ArrowUpRight
                  aria-hidden="true"
                  className="size-4 text-muted-foreground transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                />
              </span>
              <span className="mt-1 block text-sm leading-5 text-muted-foreground">
                {description}
              </span>
            </button>
          ))}
        </div>
        <p className="mt-6 text-center text-xs text-muted-foreground">
          Source search will be available after the document corpus is indexed.
        </p>
        <div className="mt-6 flex justify-center">
          <Button onClick={() => onStart(suggestions[0].prompt)} variant="outline">
            Try a prompt
          </Button>
        </div>
      </div>
    </main>
  )
}
