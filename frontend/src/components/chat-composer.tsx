import { useState, type FormEvent, type KeyboardEvent } from "react"
import {
  ArrowUp,
  Paperclip,
  Search,
  SlidersHorizontal,
} from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Textarea } from "@/components/ui/textarea"

type ChatComposerProps = {
  disabled?: boolean
  isBusy?: boolean
  onOpenSearch: () => void
  onSubmit: (text: string) => boolean | void | Promise<boolean | void>
  placeholder?: string
}

export function ChatComposer({
  disabled = false,
  isBusy = false,
  onOpenSearch,
  onSubmit,
  placeholder = "Ask a question…",
}: ChatComposerProps) {
  const [input, setInput] = useState("")

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = input.trim()
    if (!text || disabled || isBusy) return

    const submitted = await onSubmit(text)
    if (submitted !== false) setInput("")
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <form className="w-full" onSubmit={(event) => void submit(event)}>
      <div className="rounded-2xl border bg-background p-3 shadow-sm focus-within:ring-2 focus-within:ring-ring/40">
        <Textarea
          aria-label="Your message"
          className="min-h-12 resize-none border-0 px-1 shadow-none focus-visible:border-0 focus-visible:ring-0"
          disabled={disabled || isBusy}
          onChange={(event) => setInput(event.currentTarget.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          rows={1}
          value={input}
        />
        <div className="mt-2 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            <Button
              aria-label="Attachments are not available yet"
              disabled
              size="icon-sm"
              title="Attachments are not available yet"
              variant="ghost"
            >
              <Paperclip aria-hidden="true" />
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button size="sm" type="button" variant="ghost">
                  <SlidersHorizontal aria-hidden="true" />
                  Tools
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start">
                <DropdownMenuItem onSelect={onOpenSearch}>
                  <Search aria-hidden="true" />
                  Search conversations
                </DropdownMenuItem>
                <DropdownMenuItem disabled>
                  Search organization documents
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <Button
              onClick={onOpenSearch}
              size="sm"
              type="button"
              variant="ghost"
            >
              <Search aria-hidden="true" />
              Search
            </Button>
          </div>
          <Button
            aria-label="Send message"
            disabled={!input.trim() || disabled || isBusy}
            size="icon"
            type="submit"
          >
            <ArrowUp aria-hidden="true" />
          </Button>
        </div>
      </div>
      <p className="mt-2 text-center text-xs text-muted-foreground">
        Demo replies are not grounded in source documents.
      </p>
    </form>
  )
}
