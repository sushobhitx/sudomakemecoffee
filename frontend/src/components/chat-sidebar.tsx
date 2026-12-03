import {
  ChevronDown,
  CircleHelp,
  Coffee,
  Compass,
  LogOut,
  MessageSquarePlus,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
} from "lucide-react"
import { NavLink } from "react-router-dom"

import { Button } from "@/components/ui/button"
import type { ChatThread } from "@/lib/chat-types"
import { cn } from "cn"

type ChatSidebarProps = {
  threads: ChatThread[]
  userEmail?: string
  isLoading: boolean
  isCreating: boolean
  isCollapsed: boolean
  showCollapseToggle: boolean
  error: string | null
  signOutError: string | null
  onNewChat: () => void
  onSearch: () => void
  onSettings: () => void
  onHelp: () => void
  onSignOut: () => void
  onToggleCollapse: () => void
  onNavigate?: () => void
}

const groupNames = ["Today", "Yesterday", "Earlier"] as const
type GroupName = (typeof groupNames)[number]

function threadGroup(dateValue: string): GroupName {
  const date = new Date(dateValue)
  const today = new Date()
  if (date.toDateString() === today.toDateString()) return "Today"

  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)
  return date.toDateString() === yesterday.toDateString() ? "Yesterday" : "Earlier"
}

export function ChatSidebar({
  threads,
  userEmail,
  isLoading,
  isCreating,
  isCollapsed,
  showCollapseToggle,
  error,
  signOutError,
  onNewChat,
  onSearch,
  onSettings,
  onHelp,
  onSignOut,
  onToggleCollapse,
  onNavigate,
}: ChatSidebarProps) {
  const groupedThreads = groupNames.map((name) => ({
    name,
    threads: threads.filter((thread) => threadGroup(thread.updated_at) === name),
  }))

  return (
    <div className="flex h-full flex-col bg-[#fafbfc] text-slate-900">
      <header className={cn("border-b px-3 py-4", isCollapsed && "px-2")}>
        <div className="flex items-center justify-between gap-2">
          {!isCollapsed && (
            <div className="flex min-w-0 items-center gap-2">
              <span className="flex size-7 items-center justify-center rounded-lg bg-blue-600 text-white">
                <Coffee aria-hidden="true" className="size-4" />
              </span>
              <span className="truncate font-heading text-sm font-semibold">
                SudoMakeMeCoffee
              </span>
            </div>
          )}
          {isCollapsed && (
            <span className="mx-auto flex size-8 items-center justify-center rounded-lg bg-blue-600 text-white">
              <Coffee aria-hidden="true" className="size-4" />
            </span>
          )}
          {showCollapseToggle && (
            <Button
              aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              className={isCollapsed ? "mx-auto mt-2" : ""}
              onClick={onToggleCollapse}
              size="icon-sm"
              title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              variant="ghost"
            >
              {isCollapsed ? (
                <PanelLeftOpen aria-hidden="true" />
              ) : (
                <PanelLeftClose aria-hidden="true" />
              )}
            </Button>
          )}
        </div>
      </header>

      <div className={cn("space-y-2 px-3 py-4", isCollapsed && "px-2")}>
        <div className="flex items-center justify-between px-1">
          {!isCollapsed && (
            <span className="text-sm font-semibold">
              Chats{" "}
              <span className="ml-1 text-xs font-normal text-blue-600">
                {threads.length}
              </span>
            </span>
          )}
        </div>
        <Button
          aria-label="New chat"
          className={cn(
            "w-full justify-start gap-2 bg-blue-600 text-white hover:bg-blue-700",
            isCollapsed && "justify-center px-0",
          )}
          disabled={isCreating}
          onClick={onNewChat}
          title="New chat"
        >
          <MessageSquarePlus aria-hidden="true" />
          {!isCollapsed && (isCreating ? "Creating chat…" : "New chat")}
        </Button>
        <Button
          className={cn(
            "w-full justify-start gap-2 text-slate-700",
            isCollapsed && "justify-center px-0",
          )}
          onClick={onSearch}
          title="Search in chats"
          variant="ghost"
        >
          <Search aria-hidden="true" />
          {!isCollapsed && "Search in chats"}
        </Button>
        <NavLink
          className={({ isActive }) =>
            cn(
              "flex h-8 items-center gap-2 rounded-lg px-2.5 text-sm text-slate-700 hover:bg-slate-100",
              isActive && "bg-blue-50 text-blue-700",
              isCollapsed && "justify-center px-0",
            )
          }
          onClick={onNavigate}
          title="Discover"
          to="/discover"
        >
          <Compass aria-hidden="true" className="size-4" />
          {!isCollapsed && "Discover"}
        </NavLink>
      </div>

      <section
        aria-label="Conversation history"
        className="min-h-0 flex-1 overflow-y-auto px-3"
      >
        {error && !isCollapsed && (
          <p className="px-2 py-2 text-xs text-destructive" role="alert">
            {error}
          </p>
        )}
        {isLoading && !isCollapsed ? (
          <p className="px-2 py-3 text-xs text-muted-foreground" role="status">
            Loading conversations…
          </p>
        ) : threads.length === 0 && !error && !isCollapsed ? (
          <p className="px-2 py-3 text-xs text-muted-foreground">
            No conversations yet.
          </p>
        ) : (
          <div className="space-y-4 pb-4">
            {groupedThreads.map(
              ({ name, threads: grouped }) =>
                grouped.length > 0 && (
                  <section key={name}>
                    {!isCollapsed && (
                      <h2 className="mb-1 flex items-center gap-1 px-1.5 text-xs font-medium text-slate-500">
                        <ChevronDown aria-hidden="true" className="size-3" />
                        {name}
                      </h2>
                    )}
                    <nav className="space-y-0.5">
                      {grouped.map((thread) => (
                        <NavLink
                          key={thread.id}
                          className={({ isActive }) =>
                            cn(
                              "block truncate rounded-md px-2 py-1.5 text-[13px] text-slate-700 hover:bg-slate-100",
                              isActive && "bg-blue-50 font-medium text-blue-700",
                              isCollapsed && "text-center",
                            )
                          }
                          onClick={onNavigate}
                          title={thread.title || "New conversation"}
                          to={`/chat/${thread.id}`}
                        >
                          {isCollapsed
                            ? (thread.title || "N").slice(0, 1).toUpperCase()
                            : thread.title || "New conversation"}
                        </NavLink>
                      ))}
                    </nav>
                  </section>
                ),
            )}
          </div>
        )}
      </section>

      <footer className="space-y-1 border-t p-3">
        <Button
          className={cn("w-full justify-start gap-2", isCollapsed && "justify-center px-0")}
          onClick={onSettings}
          title="Settings"
          variant="ghost"
        >
          <Settings aria-hidden="true" />
          {!isCollapsed && "Settings"}
        </Button>
        <Button
          className={cn("w-full justify-start gap-2", isCollapsed && "justify-center px-0")}
          onClick={onHelp}
          title="Help center"
          variant="ghost"
        >
          <CircleHelp aria-hidden="true" />
          {!isCollapsed && "Help center"}
        </Button>
        {signOutError && !isCollapsed && (
          <p className="px-2 text-xs text-destructive" role="alert">
            {signOutError}
          </p>
        )}
        <div
          className={cn(
            "flex min-w-0 items-center gap-2 border-t pt-3",
            isCollapsed && "justify-center",
          )}
        >
          <span
            aria-hidden="true"
            className="flex size-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-xs font-semibold"
          >
            {userEmail?.slice(0, 1).toUpperCase() || "U"}
          </span>
          {!isCollapsed && (
            <span className="min-w-0 flex-1 truncate text-xs text-slate-600">
              {userEmail || "Signed in"}
            </span>
          )}
          <Button
            aria-label="Sign out"
            onClick={onSignOut}
            size="icon-sm"
            title="Sign out"
            variant="ghost"
          >
            <LogOut aria-hidden="true" />
          </Button>
        </div>
      </footer>
    </div>
  )
}
