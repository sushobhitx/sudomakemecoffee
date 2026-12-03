import { useEffect, useState } from "react"
import { FileText, Image, Search, Code2 } from "lucide-react"
import { useNavigate } from "react-router-dom"

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import type { ChatSearchResult } from "@/lib/chat-types"
import { ApiError, api } from "@/lib/api"
import { cn } from "cn"

type ChatSearchDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
}

const categories = ["All", "Chats", "Files", "Images", "Code"] as const

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.isNetworkError) {
    return `Could not connect to the API: ${error.message}`
  }
  return error instanceof Error ? error.message : "Conversation search failed"
}

export function ChatSearchDialog({
  open,
  onOpenChange,
}: ChatSearchDialogProps) {
  const navigate = useNavigate()
  const [query, setQuery] = useState("")
  const [category, setCategory] = useState<(typeof categories)[number]>("All")
  const [results, setResults] = useState<ChatSearchResult[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open || query.trim().length < 2) return

    let active = true
    const timeout = window.setTimeout(async () => {
      setIsLoading(true)
      setError(null)
      try {
        const params = new URLSearchParams({ query: query.trim() })
        const response = await api.get<ChatSearchResult[]>(
          `/chat/search?${params.toString()}`,
        )
        if (active) setResults(response)
      } catch (searchError) {
        if (active) setError(errorText(searchError))
      } finally {
        if (active) setIsLoading(false)
      }
    }, 250)

    return () => {
      active = false
      window.clearTimeout(timeout)
    }
  }, [open, query])

  function changeOpen(nextOpen: boolean) {
    if (!nextOpen) {
      setQuery("")
      setResults([])
      setError(null)
      setIsLoading(false)
    }
    onOpenChange(nextOpen)
  }

  function changeQuery(value: string) {
    setQuery(value)
    setResults([])
    setError(null)
    setIsLoading(value.trim().length >= 2)
  }

  function selectResult(threadId: string, messageId: string) {
    changeOpen(false)
    navigate(`/chat/${threadId}`, {
      state: { focusMessageId: messageId },
    })
  }

  return (
    <Dialog onOpenChange={changeOpen} open={open}>
      <DialogContent className="max-h-[80vh] overflow-hidden p-0 sm:!max-w-2xl">
        <DialogHeader className="p-5 pb-0">
          <DialogTitle>Search your workspace</DialogTitle>
          <DialogDescription>
            Find messages across your conversations. File and source search will
            appear when those records are indexed.
          </DialogDescription>
        </DialogHeader>
        <div className="px-5">
          <div className="relative">
            <Search
              aria-hidden="true"
              className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              autoFocus
              className="h-11 pl-9"
              onChange={(event) => changeQuery(event.currentTarget.value)}
              placeholder="Search conversations…"
              value={query}
            />
          </div>
          <div aria-label="Search categories" className="mt-3 flex gap-2" role="tablist">
            {categories.map((item) => {
              const isAvailable = item === "All" || item === "Chats"
              return (
                <button
                  aria-selected={category === item}
                  className={cn(
                    "inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-sm transition-colors",
                    category === item
                      ? "border-primary bg-primary text-primary-foreground"
                      : "bg-background hover:bg-muted",
                    !isAvailable && "cursor-not-allowed opacity-45",
                  )}
                  disabled={!isAvailable}
                  key={item}
                  onClick={() => setCategory(item)}
                  role="tab"
                  type="button"
                >
                  {item === "Files" && <FileText aria-hidden="true" className="size-4" />}
                  {item === "Images" && <Image aria-hidden="true" className="size-4" />}
                  {item === "Code" && <Code2 aria-hidden="true" className="size-4" />}
                  {item}
                </button>
              )
            })}
          </div>
        </div>
        <div className="min-h-48 flex-1 overflow-y-auto border-t px-5 py-4">
          <h2 className="mb-3 text-sm font-semibold">Matching conversations</h2>
          {query.trim().length < 2 ? (
            <p className="text-sm text-muted-foreground">
              Enter at least two characters to search.
            </p>
          ) : isLoading ? (
            <p className="text-sm text-muted-foreground" role="status">
              Searching…
            </p>
          ) : error ? (
            <p className="text-sm text-destructive" role="alert">
              {error}
            </p>
          ) : results.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No matching messages found.
            </p>
          ) : (
            <div className="space-y-1">
              {results.map((result) => (
                <button
                  className="w-full rounded-lg px-3 py-3 text-left hover:bg-muted"
                  key={result.message_id}
                  onClick={() =>
                    selectResult(result.thread_id, result.message_id)
                  }
                  type="button"
                >
                  <span className="block truncate text-sm font-medium">
                    {result.title || "New conversation"}
                  </span>
                  <span className="mt-1 block line-clamp-2 text-sm text-muted-foreground">
                    {result.excerpt}
                  </span>
                  <span className="mt-1 block text-xs text-muted-foreground">
                    {new Intl.DateTimeFormat(undefined, {
                      dateStyle: "medium",
                      timeStyle: "short",
                    }).format(new Date(result.created_at))}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
