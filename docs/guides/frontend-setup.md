# Frontend setup

This project uses a Vite + React SPA because the frontend is an internal tool that mainly needs fast iteration, authenticated app flows, and a clean connection to the FastAPI backend. We do not need the extra server-rendering, SEO, or full-stack routing features that Next.js is optimized for.

## Init (from empty `frontend/`)

The Vite scaffold is already present in this repository. For an existing checkout, skip this section; `create vite` cancels when the target directory contains existing files.

```bash
cd frontend
pnpm create vite . --template react-ts
pnpm install
pnpm add react-router-dom @supabase/supabase-js
pnpm add -D tailwindcss @tailwindcss/vite
pnpm dlx shadcn@latest init
pnpm dlx shadcn@latest add --all --yes
```

## Environment

Copy `.env.example` to `.env` and set the API URL and Supabase project URL and
anon key. These values are validated at app startup in `src/lib/env.ts`. Never
put the Supabase service-role key in the frontend.

In Supabase Auth, enable the Email provider and add these local callback URLs to
the allowed redirect URLs:

- `http://localhost:5173/sign-in`
- `http://127.0.0.1:5173/sign-in`

The sign-up flow redirects to `/sign-in` on the same host used to open the
frontend. Add the deployed frontend callback URL there before using email
confirmation in production.

For backend requests from `http://127.0.0.1:5173`, ensure `ALLOWED_ORIGINS` in
`backend/.env` includes that origin as well as `http://localhost:5173`.

## Run

```bash
cd frontend
pnpm install
pnpm dev
```

Run the backend separately from `backend/`:

```bash
uv run fastapi dev app/main.py
```

## Authentication check

Create an account with an email and password, confirm the email if confirmation
is enabled, and sign in. The protected workspace has a **Verify backend
authentication** button that calls `GET /auth/me` with the current Supabase
access token. A successful response displays the verified user ID, email, and
department; missing or invalid tokens receive `401`.

## Check

```bash
pnpm tsc --noEmit
pnpm lint
```
