# circuit-frontend

Vite + React + TypeScript + Tailwind SPA, served by the FastAPI backend in production.

```bash
npm install
cp .env.example .env   # fill in VITE_SUPABASE_URL / VITE_SUPABASE_PUBLISHABLE_KEY
npm run dev             # local dev server
npm run build            # tsc typecheck + production build to dist/
```

Without a `.env`, the app still builds and runs — auth screens show an inline "not configured" notice instead of crashing.
