import { useCallback, useEffect, useRef, useState } from "react"
import { Coffee, Menu } from "lucide-react"
import { useLocation, useNavigate, useParams } from "react-router-dom"

import { ChatComposer } from "@/components/chat-composer"
import { ChatSearchDialog } from "@/components/chat-search-dialog"
import { ChatSidebar } from "@/components/chat-sidebar"
import { ChatThreadView } from "@/components/chat-thread"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Sheet,
  SheetContent,
  SheetTrigger,
} from "@/components/ui/sheet"
import { DiscoverPanel } from "@/components/discover-panel"
import type { ChatThread } from "@/lib/chat-types"
import { ApiError, api } from "@/lib/api"
import { useAuth } from "@/lib/auth-context"
import { supabase } from "@/lib/supabase"

function errorText(error: unknown): string {
  if (error instanceof ApiError && error.isNetworkError) {
    return `Could not connect to the API: ${error.message}`
  }
  return error instanceof Error ? error.message : "Could not load conversations"
}

function initialPromptFromState(state: unknown): string | undefined {
  if (
    typeof state !== "object" ||
    state === null ||
    !("initialPrompt" in state)
  ) {
    return undefined
  }
  return typeof state.initialPrompt === "string" ? state.initialPrompt : undefined
}

function focusMessageFromState(state: unknown): string | undefined {
  if (
    typeof state !== "object" ||
    state === null ||
    !("focusMessageId" in state)
  ) {
    return undefined
  }
  return typeof state.focusMessageId === "string"
    ? state.focusMessageId
    : undefined
}

export function ChatPage() {
  const { session } = useAuth()
  const { threadId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)
  const [threads, setThreads] = useState<ChatThread[]>([])
  const [isLoadingThreads, setIsLoadingThreads] = useState(true)
  const [threadError, setThreadError] = useState<string | null>(null)
  const [isCreatingThread, setIsCreatingThread] = useState(false)
  const [signOutError, setSignOutError] = useState<string | null>(null)
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false)
  const [isSearchOpen, setIsSearchOpen] = useState(false)
  const [isSettingsOpen, setIsSettingsOpen] = useState(false)
  const [isHelpOpen, setIsHelpOpen] = useState(false)
  const isCreatingThreadRef = useRef(false)
  const initialPrompt = initialPromptFromState(location.state)
  const focusMessageId = focusMessageFromState(location.state)
  const isDiscover = location.pathname === "/discover"

  const loadThreads = useCallback(async () => {
    setThreadError(null)
    setIsLoadingThreads(true)
    try {
      setThreads(await api.get<ChatThread[]>("/chat/threads"))
      setThreadError(null)
    } catch (error) {
      setThreadError(errorText(error))
    } finally {
      setIsLoadingThreads(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    api
      .get<ChatThread[]>("/chat/threads")
      .then((loadedThreads) => {
        if (active) {
          setThreads(loadedThreads)
          setThreadError(null)
        }
      })
      .catch((error: unknown) => {
        if (active) setThreadError(errorText(error))
      })
      .finally(() => {
        if (active) setIsLoadingThreads(false)
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    function handleSearchShortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        setIsSearchOpen(true)
      }
    }

    window.addEventListener("keydown", handleSearchShortcut)
    return () => window.removeEventListener("keydown", handleSearchShortcut)
  }, [])

  async function createThread(prompt?: string): Promise<boolean> {
    if (isCreatingThreadRef.current) return false
    isCreatingThreadRef.current = true
    setIsCreatingThread(true)
    setThreadError(null)
    try {
      const thread = await api.post<ChatThread>("/chat/threads", {})
      setThreads((current) => [thread, ...current])
      setIsMobileSidebarOpen(false)
      navigate(`/chat/${thread.id}`, {
        state: prompt ? { initialPrompt: prompt } : null,
      })
      return true
    } catch (error) {
      setThreadError(errorText(error))
      return false
    } finally {
      isCreatingThreadRef.current = false
      setIsCreatingThread(false)
    }
  }

  async function signOut() {
    setSignOutError(null)
    try {
      const { error } = await supabase.auth.signOut()
      if (error) setSignOutError(error.message)
    } catch (error) {
      setSignOutError(
        error instanceof Error ? error.message : "Sign-out could not be completed",
      )
    }
  }

  function renderSidebar(isCollapsed: boolean, showCollapseToggle: boolean) {
    return (
      <ChatSidebar
        error={threadError}
        isCollapsed={isCollapsed}
        isCreating={isCreatingThread}
        isLoading={isLoadingThreads}
        onHelp={() => setIsHelpOpen(true)}
        onNavigate={() => setIsMobileSidebarOpen(false)}
        onNewChat={() => void createThread()}
        onSearch={() => setIsSearchOpen(true)}
        onSettings={() => setIsSettingsOpen(true)}
        onSignOut={() => void signOut()}
        onToggleCollapse={() => setIsSidebarCollapsed((collapsed) => !collapsed)}
        showCollapseToggle={showCollapseToggle}
        signOutError={signOutError}
        threads={threads}
        userEmail={session?.user.email}
      />
    )
  }

  return (
    <div className="h-dvh overflow-hidden bg-slate-100 p-0 sm:p-3 lg:p-5">
      <div className="mx-auto flex h-full max-w-[1500px] overflow-hidden border bg-white shadow-sm sm:rounded-xl">
      <aside
        className={`hidden shrink-0 border-r transition-[width] md:block ${
          isSidebarCollapsed ? "w-[72px]" : "w-64"
        }`}
      >
        {renderSidebar(isSidebarCollapsed, true)}
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b px-3 md:hidden">
          <Sheet
            onOpenChange={setIsMobileSidebarOpen}
            open={isMobileSidebarOpen}
          >
            <SheetTrigger asChild>
              <Button aria-label="Open conversations" size="icon" variant="ghost">
                <Menu aria-hidden="true" />
              </Button>
            </SheetTrigger>
            <SheetContent className="w-72 p-0" side="left">
              {renderSidebar(false, false)}
            </SheetContent>
          </Sheet>
          <span className="font-heading text-sm font-semibold">
            SudoMakeMeCoffee
          </span>
        </header>

        {!threadId && (
          <div className="hidden h-10 shrink-0 items-center justify-between px-5 pt-3 md:flex">
            <span className="text-[11px] text-muted-foreground">
              Workspace assistant
            </span>
            <span className="rounded-full bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-blue-700">
              Preview
            </span>
          </div>
        )}

        {isDiscover ? (
          <DiscoverPanel onStart={(prompt) => void createThread(prompt)} />
        ) : threadId ? (
          <ChatThreadView
            focusMessageId={focusMessageId}
            key={threadId}
            initialPrompt={initialPrompt}
            onOpenSearch={() => setIsSearchOpen(true)}
            onThreadChanged={() => void loadThreads()}
            threadId={threadId}
          />
        ) : (
          <main className="flex min-h-0 flex-1 flex-col items-center px-5">
            <div className="my-auto w-full max-w-3xl py-10 text-center">
              <span className="mx-auto flex size-14 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">
                <Coffee aria-hidden="true" className="size-7" />
              </span>
              <p className="mt-4 text-xs font-medium text-muted-foreground">
                SudoMakeMeCoffee · Workspace assistant
              </p>
              <h1 className="mt-4 font-heading text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
                Ask. Explore.
                <span className="block text-slate-400">Understand more.</span>
              </h1>
              <p className="mx-auto mt-4 max-w-lg text-sm leading-6 text-muted-foreground">
                Start a conversation about your organization’s records. Replies
                are currently demos until source search is connected.
              </p>
              <div className="mt-6 flex flex-wrap justify-center gap-2">
                {[
                  "Summarize an incident",
                  "Explain a policy",
                  "Compare two records",
                ].map((prompt) => (
                  <Button
                    key={prompt}
                    onClick={() => void createThread(prompt)}
                    size="sm"
                    variant="outline"
                  >
                    {prompt}
                  </Button>
                ))}
              </div>
            </div>
            <div className="w-full max-w-2xl pb-5">
              <ChatComposer
                isBusy={isCreatingThread}
                onOpenSearch={() => setIsSearchOpen(true)}
                onSubmit={createThread}
                placeholder="Ask anything about your workspace…"
              />
            </div>
          </main>
        )}
      </div>
      <ChatSearchDialog onOpenChange={setIsSearchOpen} open={isSearchOpen} />
      <Dialog onOpenChange={setIsSettingsOpen} open={isSettingsOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Workspace settings</DialogTitle>
            <DialogDescription>
              Your account is connected through Supabase authentication.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2 text-sm">
            <p className="text-muted-foreground">Signed in as</p>
            <p className="break-all font-medium">{session?.user.email}</p>
            <p className="pt-2 text-muted-foreground">
              Contact your workspace administrator to manage account access.
            </p>
          </div>
        </DialogContent>
      </Dialog>
      <Dialog onOpenChange={setIsHelpOpen} open={isHelpOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Help center</DialogTitle>
            <DialogDescription>
              Chat, search, and account support for your workspace.
            </DialogDescription>
          </DialogHeader>
          <p className="text-sm leading-6 text-muted-foreground">
            Conversation search covers your saved chats. Document search and
            grounded answers will be enabled after the workspace sources are
            indexed. For access help, contact your workspace administrator.
          </p>
        </DialogContent>
      </Dialog>
      </div>
    </div>
  )
}
