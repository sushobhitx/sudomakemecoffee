import { useEffect, useMemo, useRef, useState } from "react"
import { DefaultChatTransport } from "ai"
import { Check, Coffee, Copy, LoaderCircle, ThumbsDown, ThumbsUp } from "lucide-react"
import { useChat } from "@ai-sdk/react"

import { Button } from "@/components/ui/button"
import { ChatComposer } from "@/components/chat-composer"
import type { ChatMessage } from "@/lib/chat-types"
import { api } from "@/lib/api"
import { ApiError, getBearerAuthorizationHeaders } from "@/lib/http"
import { env } from "@/lib/env"

type ChatThreadViewProps = {
  threadId: string
  initialPrompt?: string
  focusMessageId?: string
  onOpenSearch: () => void
  onThreadChanged: () => void
}

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.isNetworkError) {
    return `Could not connect to the API: ${error.message}`
  }
  return error instanceof Error ? error.message : "Could not load this conversation"
}

export function ChatThreadView({
  threadId,
  initialPrompt,
  focusMessageId,
  onOpenSearch,
  onThreadChanged,
}: ChatThreadViewProps) {
  const [isHistoryLoading, setIsHistoryLoading] = useState(true)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [reloadCount, setReloadCount] = useState(0)
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<Record<string, "up" | "down">>({})
  const initialPromptSent = useRef(false)
  const transport = useMemo(
    () =>
      new DefaultChatTransport({
        api: new URL("chat/stream", `${env.VITE_API_BASE_URL}/`).toString(),
        body: { thread_id: threadId },
        headers: getBearerAuthorizationHeaders,
      }),
    [threadId],
  )
  const {
    messages,
    setMessages,
    sendMessage,
    status,
    error,
    clearError,
    regenerate,
  } = useChat({
    id: threadId,
    transport,
    onFinish: onThreadChanged,
  })

  useEffect(() => {
    let active = true
    api
      .get<ChatMessage[]>(`/chat/threads/${threadId}/messages`)
      .then((history) => {
        if (active) {
          setMessages(history)
          setIsHistoryLoading(false)
        }
      })
      .catch((loadError: unknown) => {
        if (active) {
          setHistoryError(errorText(loadError))
          setIsHistoryLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [reloadCount, setMessages, threadId])

  useEffect(() => {
    if (
      initialPrompt &&
      !initialPromptSent.current &&
      !isHistoryLoading &&
      !historyError &&
      status === "ready"
    ) {
      initialPromptSent.current = true
      sendMessage({ text: initialPrompt })
    }
  }, [historyError, initialPrompt, isHistoryLoading, sendMessage, status])

  useEffect(() => {
    if (!focusMessageId || isHistoryLoading || historyError) return
    document
      .getElementById(`chat-message-${focusMessageId}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" })
  }, [focusMessageId, historyError, isHistoryLoading, messages.length])

  function retryHistory() {
    setHistoryError(null)
    setIsHistoryLoading(true)
    setReloadCount((count) => count + 1)
  }

  function submitMessage(text: string) {
    if (status !== "ready" || isHistoryLoading || historyError) return
    clearError()
    sendMessage({ text })
  }

  async function copyMessage(messageId: string, text: string) {
    setActionError(null)
    try {
      await navigator.clipboard.writeText(text)
      setCopiedMessageId(messageId)
    } catch (copyError) {
      setActionError(
        copyError instanceof Error
          ? `Could not copy message: ${copyError.message}`
          : "Could not copy message",
      )
    }
  }

  const isSending = status === "submitted" || status === "streaming"

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <header className="flex h-12 shrink-0 items-center justify-between border-b px-5">
        <span className="text-xs text-muted-foreground">Workspace assistant</span>
        <span className="rounded-full bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-blue-700">
          Demo mode
        </span>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-8">
        {isHistoryLoading ? (
          <p className="mx-auto max-w-3xl text-sm text-muted-foreground" role="status">
            Loading conversation…
          </p>
        ) : historyError ? (
          <div className="mx-auto max-w-3xl space-y-3">
            <p className="text-sm text-destructive" role="alert">
              {historyError}
            </p>
            <Button
              onClick={retryHistory}
              variant="outline"
            >
              Try again
            </Button>
          </div>
        ) : messages.length === 0 ? (
          <div className="mx-auto flex h-full max-w-3xl flex-col items-center justify-center text-center">
            <span className="flex size-14 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">
              <Coffee aria-hidden="true" className="size-7" />
            </span>
            <h1 className="mt-5 font-heading text-3xl font-semibold tracking-tight sm:text-4xl">
              What would you like to explore?
            </h1>
            <p className="mt-4 max-w-md text-sm leading-6 text-muted-foreground">
              Ask a question about your organization’s documents. Replies are
              currently demo responses and are not yet grounded in source records.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-2">
              {[
                "Summarize a document",
                "Trace an incident",
                "Compare two records",
              ].map((prompt) => (
                <Button
                  key={prompt}
                  onClick={() => submitMessage(prompt)}
                  size="sm"
                  variant="outline"
                >
                  {prompt}
                </Button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-8">
            {messages.map((message) => (
              <article
                className={
                  message.role === "user"
                    ? "ml-auto max-w-[85%] rounded-2xl bg-muted px-4 py-3"
                    : "max-w-[85%] px-1 py-2"
                }
                id={`chat-message-${message.id}`}
                key={message.id}
              >
                <p className="mb-1 text-xs font-semibold text-muted-foreground">
                  {message.role === "user" ? "You" : "Assistant"}
                </p>
                <div className="space-y-2 whitespace-pre-wrap text-sm leading-6">
                  {message.parts.map((part, index) =>
                    part.type === "text" ? (
                      <p key={`${message.id}-${index}`}>{part.text}</p>
                    ) : null,
                  )}
                  {message.role === "assistant" &&
                    isSending &&
                    message.id === messages.at(-1)?.id &&
                    !message.parts.some(
                      (part) => part.type === "text" && part.text.length > 0,
                    ) && (
                      <LoaderCircle
                        aria-label="Assistant is responding"
                        className="size-4 animate-spin text-muted-foreground"
                      />
                    )}
                </div>
                {message.role === "assistant" &&
                  !isSending &&
                  message.parts.some((part) => part.type === "text") && (
                    <div className="mt-3 flex items-center gap-1">
                      <Button
                        aria-label={
                          copiedMessageId === message.id
                            ? "Message copied"
                            : "Copy message"
                        }
                        onClick={() =>
                          void copyMessage(
                            message.id,
                            message.parts
                              .filter((part) => part.type === "text")
                              .map((part) => part.text)
                              .join("\n"),
                          )
                        }
                        size="icon-sm"
                        title="Copy message"
                        variant="ghost"
                      >
                        {copiedMessageId === message.id ? (
                          <Check aria-hidden="true" />
                        ) : (
                          <Copy aria-hidden="true" />
                        )}
                      </Button>
                      <Button
                        aria-label="Mark response helpful"
                        aria-pressed={feedback[message.id] === "up"}
                        onClick={() =>
                          setFeedback((current) => ({
                            ...current,
                            [message.id]: "up",
                          }))
                        }
                        size="icon-sm"
                        title="Helpful"
                        variant="ghost"
                      >
                        <ThumbsUp aria-hidden="true" />
                      </Button>
                      <Button
                        aria-label="Mark response not helpful"
                        aria-pressed={feedback[message.id] === "down"}
                        onClick={() =>
                          setFeedback((current) => ({
                            ...current,
                            [message.id]: "down",
                          }))
                        }
                        size="icon-sm"
                        title="Not helpful"
                        variant="ghost"
                      >
                        <ThumbsDown aria-hidden="true" />
                      </Button>
                      {message.id === messages.at(-1)?.id && (
                        <Button
                          onClick={() => regenerate({ messageId: message.id })}
                          size="sm"
                          variant="ghost"
                        >
                          Regenerate
                        </Button>
                      )}
                    </div>
                  )}
              </article>
            ))}
            {(error || actionError) && (
              <p className="text-sm text-destructive" role="alert">
                {error
                  ? `The reply could not be completed: ${error.message}`
                  : actionError}
              </p>
            )}
          </div>
        )}
      </div>

      <div className="border-t bg-background px-4 py-4">
        <div className="mx-auto max-w-3xl">
          {isSending && (
            <p className="mb-2 flex items-center gap-2 text-xs text-muted-foreground" role="status">
              <LoaderCircle aria-hidden="true" className="size-3 animate-spin" />
              Assistant is responding…
            </p>
          )}
          <ChatComposer
            disabled={isHistoryLoading || Boolean(historyError)}
            isBusy={isSending}
            onOpenSearch={onOpenSearch}
            onSubmit={submitMessage}
          />
        </div>
      </div>
    </section>
  )
}
