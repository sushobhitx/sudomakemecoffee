import { Navigate, Route, Routes } from "react-router-dom"

import { ProtectedRoute } from "@/components/protected-route"
import { ChatPage } from "@/pages/chat"
import { SignInPage } from "@/pages/sign-in"
import { SignUpPage } from "@/pages/sign-up"

function App() {
  return (
    <Routes>
      <Route path="/sign-in" element={<SignInPage />} />
      <Route path="/sign-up" element={<SignUpPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/" element={<Navigate replace to="/chat" />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/chat/:threadId" element={<ChatPage />} />
        <Route path="/discover" element={<ChatPage />} />
      </Route>
      <Route path="*" element={<Navigate replace to="/chat" />} />
    </Routes>
  )
}

export default App
